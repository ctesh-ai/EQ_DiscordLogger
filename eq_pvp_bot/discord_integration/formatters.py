"""Event formatting and routing for Discord channels."""

import logging
from typing import Optional

import discord

from ..parsers.pvp_events import PVPEvent, EventType
from .embeds import create_npc_kill_embed, create_gaydar_embed

logger = logging.getLogger(__name__)


class EventFormatter:
    """
    Formats PVP events for Discord and routes to appropriate channels.
    """

    def __init__(
        self,
        npc_kills_channel_id: int,
        gaydar_channel_id: int,
        timezone_suffix: str = "PST",
        npc_timers_repo=None
    ):
        """
        Initialize the event formatter.

        Args:
            npc_kills_channel_id: Channel ID for NPC kill announcements
            gaydar_channel_id: Channel ID for deaths/PvP/suicides
            timezone_suffix: Timezone label for display
            npc_timers_repo: Optional NPC timers repository for item drops
        """
        self.npc_kills_channel_id = npc_kills_channel_id
        self.gaydar_channel_id = gaydar_channel_id
        self.timezone_suffix = timezone_suffix
        self.npc_timers_repo = npc_timers_repo

    def get_channel_id(self, event: PVPEvent) -> int:
        """
        Get the appropriate channel ID for an event.

        Args:
            event: The PVP event

        Returns:
            Discord channel ID
        """
        if event.event_type == EventType.PLAYER_KILLED_NPC:
            return self.npc_kills_channel_id
        else:
            # NPC_KILLED_PLAYER, PLAYER_KILLED_PLAYER, SUICIDE
            return self.gaydar_channel_id

    def format_event(self, event: PVPEvent) -> Optional[discord.Embed]:
        """
        Create a Discord embed for an event.

        Args:
            event: The PVP event to format

        Returns:
            Discord embed or None if event shouldn't be posted
        """
        if event.event_type == EventType.PLAYER_KILLED_NPC:
            # Get item drops for this NPC if we have the repo
            drops = None
            if self.npc_timers_repo and event.npc_name:
                drops = self.npc_timers_repo.get_npc_drops(event.npc_name, limit=6)
            return create_npc_kill_embed(event, self.timezone_suffix, drops=drops)
        elif event.event_type in (
            EventType.NPC_KILLED_PLAYER,
            EventType.PLAYER_KILLED_PLAYER,
            EventType.SUICIDE
        ):
            return create_gaydar_embed(event, self.timezone_suffix)
        else:
            logger.warning(f"Unknown event type: {event.event_type}")
            return None

    def get_channel_name(self, event: PVPEvent) -> str:
        """Get human-readable channel name for logging."""
        if event.event_type == EventType.PLAYER_KILLED_NPC:
            return "NPC Kills"
        else:
            return "Gaydar"


class EventRouter:
    """
    Routes events to the message queue with proper formatting.
    """

    def __init__(
        self,
        formatter: EventFormatter,
        message_queue,  # RateLimitedMessageQueue
        events_repo=None  # For marking events as posted
    ):
        """
        Initialize the event router.

        Args:
            formatter: Event formatter instance
            message_queue: Rate-limited message queue
            events_repo: Events repository for marking posted
        """
        self.formatter = formatter
        self.message_queue = message_queue
        self.events_repo = events_repo
        self._events_routed = 0

    async def route_event(self, event: PVPEvent, event_id: Optional[int] = None) -> bool:
        """
        Route an event to the appropriate Discord channel.

        Args:
            event: The PVP event to route
            event_id: Database event ID (for marking as posted)

        Returns:
            True if event was queued, False otherwise
        """
        # Get channel and embed
        channel_id = self.formatter.get_channel_id(event)
        embed = self.formatter.format_event(event)

        if not embed:
            logger.warning(f"No embed created for event: {event.event_type}")
            return False

        # Queue the message
        await self.message_queue.enqueue(
            channel_id=channel_id,
            embed=embed,
            event_id=event_id
        )

        self._events_routed += 1
        logger.debug(
            f"Routed {event.event_type.value} event to {self.formatter.get_channel_name(event)}"
        )

        return True

    @property
    def stats(self) -> dict:
        """Get routing statistics."""
        return {
            "events_routed": self._events_routed,
        }
