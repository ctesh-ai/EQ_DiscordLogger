"""Rate-limited message queue for Discord."""

import asyncio
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Union
import discord

logger = logging.getLogger(__name__)


@dataclass
class QueuedMessage:
    """A message waiting to be sent to Discord."""
    channel_id: int
    content: Optional[str] = None
    embed: Optional[discord.Embed] = None
    priority: int = 0  # Lower = higher priority
    queued_at: datetime = field(default_factory=datetime.now)
    event_id: Optional[int] = None  # For marking as posted


class RateLimitedMessageQueue:
    """
    Per-channel message queue with rate limiting.

    Implements Discord's rate limits:
    - 5 messages per 5 seconds per channel
    - Exponential backoff on 429 errors
    """

    def __init__(
        self,
        bot: discord.Client,
        messages_per_window: int = 5,
        window_seconds: int = 5,
        max_backoff_seconds: int = 60
    ):
        """
        Initialize the message queue.

        Args:
            bot: Discord client instance
            messages_per_window: Max messages per time window
            window_seconds: Time window in seconds
            max_backoff_seconds: Maximum backoff time on rate limit
        """
        self.bot = bot
        self.messages_per_window = messages_per_window
        self.window_seconds = window_seconds
        self.max_backoff = max_backoff_seconds

        # Per-channel state
        self._queues: dict[int, deque[QueuedMessage]] = {}
        self._send_times: dict[int, list[datetime]] = {}
        self._backoff: dict[int, float] = {}

        self._running = False
        self._processor_task: Optional[asyncio.Task] = None

        # Statistics
        self._messages_sent = 0
        self._rate_limits_hit = 0

        # Callback for marking events as posted
        self._on_sent_callback = None

    def set_on_sent_callback(self, callback) -> None:
        """Set callback to be called when a message is sent (for marking events posted)."""
        self._on_sent_callback = callback

    async def enqueue(
        self,
        channel_id: int,
        content: Optional[str] = None,
        embed: Optional[discord.Embed] = None,
        priority: int = 0,
        event_id: Optional[int] = None
    ) -> None:
        """
        Add a message to the queue.

        Args:
            channel_id: Discord channel ID to send to
            content: Text content (optional)
            embed: Discord embed (optional)
            priority: Message priority (lower = higher)
            event_id: Associated event ID for callback
        """
        if channel_id not in self._queues:
            self._queues[channel_id] = deque()
            self._send_times[channel_id] = []
            self._backoff[channel_id] = 0

        message = QueuedMessage(
            channel_id=channel_id,
            content=content,
            embed=embed,
            priority=priority,
            event_id=event_id,
        )

        self._queues[channel_id].append(message)
        logger.debug(f"Queued message for channel {channel_id}, queue size: {len(self._queues[channel_id])}")

    async def start(self) -> None:
        """Start the queue processor."""
        if self._running:
            return

        self._running = True
        self._processor_task = asyncio.create_task(self._process_loop())
        logger.info("Message queue processor started")

    async def stop(self) -> None:
        """Stop the queue processor gracefully."""
        self._running = False
        if self._processor_task:
            self._processor_task.cancel()
            try:
                await self._processor_task
            except asyncio.CancelledError:
                pass

        # Log remaining queue sizes
        for channel_id, queue in self._queues.items():
            if queue:
                logger.warning(f"Queue for channel {channel_id} has {len(queue)} unsent messages")

        logger.info(f"Message queue stopped. Sent {self._messages_sent} messages, hit {self._rate_limits_hit} rate limits")

    async def _process_loop(self) -> None:
        """Main processing loop for all channels."""
        while self._running:
            try:
                for channel_id in list(self._queues.keys()):
                    await self._process_channel(channel_id)
                await asyncio.sleep(0.1)  # Small sleep to prevent busy-waiting
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.exception(f"Error in queue processor: {e}")
                await asyncio.sleep(1)

    async def _process_channel(self, channel_id: int) -> None:
        """Process messages for a single channel with rate limiting."""
        queue = self._queues.get(channel_id)
        if not queue:
            return

        now = datetime.now()

        # Clean old send times outside window
        cutoff = now - timedelta(seconds=self.window_seconds)
        self._send_times[channel_id] = [
            t for t in self._send_times[channel_id] if t > cutoff
        ]

        # Check if we can send (rate limit)
        if len(self._send_times[channel_id]) >= self.messages_per_window:
            return  # At rate limit

        # Check backoff
        backoff = self._backoff.get(channel_id, 0)
        if backoff > 0:
            self._backoff[channel_id] = max(0, backoff - 0.1)
            return

        # Get next message
        message = queue.popleft()

        try:
            channel = self.bot.get_channel(channel_id)
            if not channel:
                # Try to fetch it
                try:
                    channel = await self.bot.fetch_channel(channel_id)
                except discord.NotFound:
                    logger.error(f"Channel {channel_id} not found")
                    return
                except discord.Forbidden:
                    logger.error(f"No permission to access channel {channel_id}")
                    return

            # Send the message
            if message.embed:
                await channel.send(embed=message.embed)
            elif message.content:
                await channel.send(message.content)
            else:
                logger.warning("Message has no content or embed, skipping")
                return

            # Track send time
            self._send_times[channel_id].append(now)
            self._messages_sent += 1
            self._backoff[channel_id] = 0  # Reset backoff on success

            logger.debug(f"Sent message to channel {channel_id}")

            # Call callback if set
            if self._on_sent_callback and message.event_id:
                try:
                    await self._on_sent_callback(message.event_id)
                except Exception as e:
                    logger.error(f"Error in on_sent callback: {e}")

        except discord.HTTPException as e:
            if e.status == 429:  # Rate limited
                self._rate_limits_hit += 1
                retry_after = getattr(e, 'retry_after', 5.0)
                logger.warning(f"Rate limited on channel {channel_id}, retry after {retry_after}s")

                # Exponential backoff
                current_backoff = self._backoff.get(channel_id, 1)
                self._backoff[channel_id] = min(
                    max(current_backoff * 2, retry_after),
                    self.max_backoff
                )

                # Re-queue message at front
                queue.appendleft(message)
            else:
                logger.error(f"Discord HTTP error sending to {channel_id}: {e}")
                # Don't re-queue - message is lost

        except Exception as e:
            logger.exception(f"Error sending message to {channel_id}: {e}")

    @property
    def stats(self) -> dict:
        """Get queue statistics."""
        total_queued = sum(len(q) for q in self._queues.values())
        return {
            "running": self._running,
            "messages_sent": self._messages_sent,
            "rate_limits_hit": self._rate_limits_hit,
            "total_queued": total_queued,
            "channels": len(self._queues),
        }

    def get_queue_size(self, channel_id: int) -> int:
        """Get queue size for a specific channel."""
        return len(self._queues.get(channel_id, []))
