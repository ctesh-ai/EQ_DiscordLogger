"""Discord bot client for EQ PVP Logger."""

import asyncio
import logging
from typing import Optional

import discord
from discord.ext import commands

from .config import Config
from .database import DatabaseManager, EventsRepository, NPCTimersRepository
from .database.alerts_repo import AlertsRepository
from .discord_integration import RateLimitedMessageQueue
from .discord_integration.embeds import ALERT_EMOJI, format_duration
from .discord_integration.formatters import EventFormatter, EventRouter
from .parsers import LogParser, PVPEvent
from .watchers import LogWatcher, CheckpointManager

logger = logging.getLogger(__name__)


class EQPVPBot(commands.Bot):
    """
    Discord bot for EverQuest PVP logging.

    Handles:
    - Real-time log watching and event parsing
    - Discord message posting with rate limiting
    - Bot commands for respawn queries
    """

    def __init__(self, config: Config):
        """
        Initialize the bot.

        Args:
            config: Bot configuration
        """
        intents = discord.Intents.default()
        intents.message_content = True  # Required for commands

        super().__init__(
            command_prefix=config.discord.command_prefix,
            intents=intents,
            help_command=commands.DefaultHelpCommand()
        )

        self.config = config

        # Components (initialized in setup_hook)
        self.db_manager: Optional[DatabaseManager] = None
        self.events_repo: Optional[EventsRepository] = None
        self.npc_timers_repo: Optional[NPCTimersRepository] = None
        self.alerts_repo: Optional[AlertsRepository] = None
        self.checkpoint_manager: Optional[CheckpointManager] = None
        self.log_watcher: Optional[LogWatcher] = None
        self.message_queue: Optional[RateLimitedMessageQueue] = None
        self.event_formatter: Optional[EventFormatter] = None
        self.event_router: Optional[EventRouter] = None
        self.log_parser: Optional[LogParser] = None

        # State
        self._watcher_task: Optional[asyncio.Task] = None
        self._alert_task: Optional[asyncio.Task] = None

        # Track respawn embeds for reaction handling (message_id -> npc_name, alert_time, zone)
        self._respawn_messages: dict = {}

    async def setup_hook(self) -> None:
        """Called when the bot is starting up."""
        logger.info("Bot setup starting...")

        # Initialize database manager
        self.db_manager = DatabaseManager(
            events_db_path=self.config.resolve_path(self.config.database.events_db),
            npc_timers_db_path=self.config.resolve_path(self.config.database.npc_timers_db),
        )

        # Initialize repositories
        self.events_repo = EventsRepository(self.db_manager)
        self.npc_timers_repo = NPCTimersRepository(self.db_manager)
        self.alerts_repo = AlertsRepository(self.db_manager)

        # Run retention cleanup
        self.events_repo.cleanup_old_events(self.config.database.retention_days)
        self.alerts_repo.cleanup_old_alerts(self.config.database.retention_days)

        # Initialize checkpoint manager
        self.checkpoint_manager = CheckpointManager(
            self.config.resolve_path(self.config.checkpoint.checkpoint_file)
        )

        # Initialize message queue
        self.message_queue = RateLimitedMessageQueue(
            bot=self,
            messages_per_window=self.config.rate_limit.messages_per_window,
            window_seconds=self.config.rate_limit.window_seconds,
            max_backoff_seconds=self.config.rate_limit.max_backoff_seconds,
        )

        # Set callback for marking events as posted
        async def mark_posted(event_id: int):
            if self.events_repo:
                self.events_repo.mark_posted(event_id)

        self.message_queue.set_on_sent_callback(mark_posted)

        # Initialize event formatter and router
        self.event_formatter = EventFormatter(
            npc_kills_channel_id=self.config.discord.npc_kills_channel_id,
            gaydar_channel_id=self.config.discord.gaydar_channel_id,
            timezone_suffix="PST",
            npc_timers_repo=self.npc_timers_repo,
        )
        self.event_router = EventRouter(
            formatter=self.event_formatter,
            message_queue=self.message_queue,
            events_repo=self.events_repo,
        )

        # Initialize log parser
        self.log_parser = LogParser()

        # Load command cogs
        await self._load_commands()

        logger.info("Bot setup complete")

    async def _load_commands(self) -> None:
        """Load command cogs."""
        from .commands import RespawnCommand, ShowAllCommand, ResetCommand, TimersCommand, DebugCommand

        await self.add_cog(RespawnCommand(
            self,
            self.events_repo,
            self.npc_timers_repo
        ))
        await self.add_cog(ShowAllCommand(
            self,
            self.events_repo,
            self.npc_timers_repo
        ))
        await self.add_cog(ResetCommand(
            self,
            self.events_repo,
            self.alerts_repo,
            self.config.discord.admin_role_ids
        ))
        await self.add_cog(TimersCommand(
            self,
            self.alerts_repo
        ))
        await self.add_cog(DebugCommand(
            self,
            self.alerts_repo,
            self.events_repo,
            self.npc_timers_repo,
            self.config.discord.admin_role_ids
        ))

        logger.info("Commands loaded")

    async def on_ready(self) -> None:
        """Called when the bot is connected and ready."""
        logger.info(f"Bot connected as {self.user}")
        logger.info(f"Connected to {len(self.guilds)} guild(s)")

        # Verify channels exist
        npc_channel = self.get_channel(self.config.discord.npc_kills_channel_id)
        gaydar_channel = self.get_channel(self.config.discord.gaydar_channel_id)

        if not npc_channel:
            logger.error(f"NPC kills channel not found: {self.config.discord.npc_kills_channel_id}")
        else:
            logger.info(f"NPC kills channel: #{npc_channel.name}")

        if not gaydar_channel:
            logger.error(f"Gaydar channel not found: {self.config.discord.gaydar_channel_id}")
        else:
            logger.info(f"Gaydar channel: #{gaydar_channel.name}")

        # Start message queue
        await self.message_queue.start()

        # Initialize and start log watcher
        self.log_watcher = LogWatcher(
            log_path=self.config.resolve_path(self.config.log_watcher.log_file_path),
            callback=self._on_log_line,
            checkpoint_manager=self.checkpoint_manager,
            poll_interval=self.config.log_watcher.poll_interval,
            max_batch_size=self.config.log_watcher.max_batch_size,
        )
        self._watcher_task = asyncio.create_task(self.log_watcher.start())

        # Start alert scheduler
        self._alert_task = asyncio.create_task(self._alert_scheduler())

        logger.info("Bot fully initialized and watching log file")

    async def _on_log_line(self, line: str) -> None:
        """
        Callback for each log line read.

        Args:
            line: Raw log line
        """
        # Parse the line
        event = self.log_parser.parse(line)
        if not event:
            return

        # Store in database
        event_id = self.events_repo.store_event(event)
        if event_id is None:
            # Duplicate event
            return

        # Route to Discord
        await self.event_router.route_event(event, event_id)

    async def close(self) -> None:
        """Clean shutdown of the bot."""
        logger.info("Bot shutting down...")

        # Stop log watcher
        if self.log_watcher:
            await self.log_watcher.stop()

        if self._watcher_task:
            self._watcher_task.cancel()
            try:
                await self._watcher_task
            except asyncio.CancelledError:
                pass

        # Stop alert scheduler
        if self._alert_task:
            self._alert_task.cancel()
            try:
                await self._alert_task
            except asyncio.CancelledError:
                pass

        # Stop message queue
        if self.message_queue:
            await self.message_queue.stop()

        # Save checkpoint
        if self.checkpoint_manager:
            self.checkpoint_manager.save()

        # Log stats
        if self.log_parser:
            logger.info(f"Parser stats: {self.log_parser.stats}")
        if self.event_router:
            logger.info(f"Router stats: {self.event_router.stats}")
        if self.message_queue:
            logger.info(f"Queue stats: {self.message_queue.stats}")

        await super().close()
        logger.info("Bot shutdown complete")

    async def on_command_error(self, ctx, error) -> None:
        """Handle command errors."""
        if isinstance(error, commands.CommandNotFound):
            return  # Ignore unknown commands

        if isinstance(error, commands.MissingRole):
            await ctx.send("You don't have permission to use this command.")
            return

        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"Missing required argument: {error.param.name}")
            return

        logger.error(f"Command error: {error}")
        await ctx.send(f"An error occurred: {error}")

    def register_respawn_message(
        self,
        message_id: int,
        npc_name: str,
        alert_time,
        zone_name: str = None
    ) -> None:
        """Register a respawn message for reaction tracking."""
        self._respawn_messages[message_id] = {
            'npc_name': npc_name,
            'alert_time': alert_time,
            'zone_name': zone_name
        }

    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        """Handle emoji reactions for alert subscriptions."""
        # Ignore our own reactions
        if payload.user_id == self.user.id:
            return

        # Only handle the alert emoji
        if str(payload.emoji) != ALERT_EMOJI:
            return

        # Check if this is a respawn message we're tracking
        message_data = self._respawn_messages.get(payload.message_id)
        if not message_data:
            return

        npc_name = message_data['npc_name']
        alert_time = message_data['alert_time']
        zone_name = message_data.get('zone_name')

        if not alert_time:
            logger.debug(f"No alert time for message {payload.message_id}")
            return

        # Subscribe the user
        success = self.alerts_repo.subscribe(
            user_id=str(payload.user_id),
            npc_name=npc_name,
            alert_time=alert_time,
            zone_name=zone_name,
            message_id=str(payload.message_id),
            channel_id=str(payload.channel_id)
        )

        if success:
            # Try to DM the user to confirm
            try:
                user = await self.fetch_user(payload.user_id)
                time_until = alert_time - discord.utils.utcnow().replace(tzinfo=None)
                time_str = format_duration(int(time_until.total_seconds()))

                await user.send(
                    f"{ALERT_EMOJI} **Alert Subscribed!**\n\n"
                    f"You'll be notified when **{npc_name.replace('_', ' ')}** "
                    f"can respawn.\n"
                    f"Alert time: **{alert_time.strftime('%a %b %d at %I:%M %p')} PST**\n"
                    f"(in approximately {time_str})"
                )
                logger.info(f"User {payload.user_id} subscribed to alert for {npc_name}")
            except discord.Forbidden:
                logger.warning(f"Cannot DM user {payload.user_id}")
            except Exception as e:
                logger.error(f"Error sending subscription confirmation: {e}")

    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        """Handle emoji reaction removal for unsubscribing."""
        # Ignore our own reactions
        if payload.user_id == self.user.id:
            return

        # Only handle the alert emoji
        if str(payload.emoji) != ALERT_EMOJI:
            return

        # Check if this is a respawn message we're tracking
        message_data = self._respawn_messages.get(payload.message_id)
        if not message_data:
            return

        npc_name = message_data['npc_name']

        # Unsubscribe the user
        success = self.alerts_repo.unsubscribe(
            user_id=str(payload.user_id),
            npc_name=npc_name
        )

        if success:
            logger.info(f"User {payload.user_id} unsubscribed from alert for {npc_name}")

    async def _alert_scheduler(self) -> None:
        """Background task to send respawn alerts."""
        logger.info("Alert scheduler started")

        while True:
            try:
                await asyncio.sleep(30)  # Check every 30 seconds

                # Get pending alerts
                pending = self.alerts_repo.get_pending_alerts()

                for alert in pending:
                    try:
                        # Get the user
                        user = await self.fetch_user(int(alert.user_id))

                        # Send the alert
                        display_name = alert.npc_name.replace('_', ' ')
                        zone_info = f" in **{alert.zone_name}**" if alert.zone_name else ""

                        await user.send(
                            f"{ALERT_EMOJI} **RESPAWN ALERT!**\n\n"
                            f"**{display_name}**{zone_info} can now respawn!\n"
                            f"Earliest spawn window has opened. Go check the spawn!"
                        )

                        # Mark as alerted
                        self.alerts_repo.mark_alerted(alert.id)
                        logger.info(f"Sent alert to user {alert.user_id} for {alert.npc_name}")

                    except discord.NotFound:
                        logger.warning(f"User {alert.user_id} not found, marking alert as sent")
                        self.alerts_repo.mark_alerted(alert.id)
                    except discord.Forbidden:
                        logger.warning(f"Cannot DM user {alert.user_id}, marking alert as sent")
                        self.alerts_repo.mark_alerted(alert.id)
                    except Exception as e:
                        logger.error(f"Error sending alert {alert.id}: {e}")

            except asyncio.CancelledError:
                logger.info("Alert scheduler cancelled")
                break
            except Exception as e:
                logger.error(f"Alert scheduler error: {e}")
                await asyncio.sleep(60)  # Wait longer on error
