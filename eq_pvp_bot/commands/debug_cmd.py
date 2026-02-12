"""Debug commands for testing and troubleshooting (admin-only)."""

import logging
from datetime import datetime, timedelta
from typing import List

import discord
from discord.ext import commands

from ..database.alerts_repo import AlertsRepository
from ..database.events_repo import EventsRepository
from ..database.npc_timers_repo import NPCTimersRepository
from ..discord_integration.embeds import format_duration, ALERT_EMOJI

logger = logging.getLogger(__name__)


class DebugCommand(commands.Cog):
    """Debug commands for testing (admin-only)."""

    def __init__(
        self,
        bot: commands.Bot,
        alerts_repo: AlertsRepository,
        events_repo: EventsRepository,
        npc_timers_repo: NPCTimersRepository,
        admin_role_ids: List[int]
    ):
        self.bot = bot
        self.alerts_repo = alerts_repo
        self.events_repo = events_repo
        self.npc_timers_repo = npc_timers_repo
        self.admin_role_ids = admin_role_ids

    def _check_admin(self, ctx) -> bool:
        """Check if the user has an admin role."""
        if not ctx.guild:
            return False
        user_role_ids = {role.id for role in ctx.author.roles}
        return bool(user_role_ids.intersection(self.admin_role_ids))

    @commands.command(name='debug')
    async def debug(self, ctx):
        """
        Show debug information about the bot state (admin-only).

        Usage: !debug
        """
        if not self._check_admin(ctx):
            await ctx.send("You don't have permission to use this command.")
            return

        embed = discord.Embed(
            title="Bot Debug Info",
            color=discord.Color.purple()
        )

        # Log watcher state
        if self.bot.log_watcher:
            watcher = self.bot.log_watcher
            try:
                file_size = watcher.log_path.stat().st_size
            except:
                file_size = 0
            embed.add_field(
                name="Log Watcher",
                value=(
                    f"Position: {watcher._position:,} / {file_size:,} bytes\n"
                    f"Lines processed: {watcher._lines_processed:,}\n"
                    f"Running: {watcher._running}"
                ),
                inline=False
            )

        # Message queue state
        if self.bot.message_queue:
            stats = self.bot.message_queue.stats
            embed.add_field(
                name="Message Queue",
                value=(
                    f"Messages sent: {stats['messages_sent']}\n"
                    f"Currently queued: {stats['total_queued']}\n"
                    f"Rate limits hit: {stats['rate_limits_hit']}"
                ),
                inline=False
            )

        # Parser stats
        if self.bot.log_parser:
            stats = self.bot.log_parser.stats
            embed.add_field(
                name="Parser",
                value=f"Events parsed: {stats['parsed_count']}",
                inline=True
            )

        # Show tracked messages count
        tracked_count = len(self.bot._respawn_messages)
        embed.add_field(
            name="Tracked Respawn Messages",
            value=f"{tracked_count} messages in memory\n(Lost on restart)",
            inline=True
        )

        # Show pending alerts
        user_alerts = self.alerts_repo.get_user_subscriptions(str(ctx.author.id))
        embed.add_field(
            name="Your Pending Alerts",
            value=f"{len(user_alerts)} alerts",
            inline=True
        )

        # Show all pending alerts (global)
        all_pending = self.alerts_repo.get_pending_alerts(
            before_time=datetime.now() + timedelta(days=30)
        )
        embed.add_field(
            name="Global Pending Alerts",
            value=f"{len(all_pending)} alerts",
            inline=True
        )

        # List tracked messages
        if self.bot._respawn_messages:
            msg_list = []
            for msg_id, data in list(self.bot._respawn_messages.items())[:5]:
                npc = data['npc_name'].replace('_', ' ')
                msg_list.append(f"• {npc} (msg:{msg_id})")
            if len(self.bot._respawn_messages) > 5:
                msg_list.append(f"...and {len(self.bot._respawn_messages) - 5} more")
            embed.add_field(
                name="Tracked Messages (can receive reactions)",
                value="\n".join(msg_list) if msg_list else "None",
                inline=False
            )
        else:
            embed.add_field(
                name="Tracked Messages",
                value="None - run !respawn to create trackable messages",
                inline=False
            )

        embed.set_footer(text=f"Tip: Reactions only work on messages created AFTER bot started")
        await ctx.send(embed=embed)

    @commands.command(name='testalert')
    async def testalert(self, ctx, minutes: int = 1):
        """
        Create a test alert that fires in X minutes (admin-only).

        Usage: !testalert [minutes]
        Example: !testalert 1
        """
        if not self._check_admin(ctx):
            await ctx.send("You don't have permission to use this command.")
            return

        alert_time = datetime.now() + timedelta(minutes=minutes)

        success = self.alerts_repo.subscribe(
            user_id=str(ctx.author.id),
            npc_name="Test_Alert_NPC",
            alert_time=alert_time,
            zone_name="Test Zone",
            message_id=str(ctx.message.id),
            channel_id=str(ctx.channel.id)
        )

        if success:
            await ctx.send(
                f"{ALERT_EMOJI} **Test alert created!**\n"
                f"You'll receive a DM in **{minutes} minute(s)**.\n"
                f"Alert time: {alert_time.strftime('%H:%M:%S')}"
            )
        else:
            await ctx.send("Failed to create test alert (might already exist)")

    @commands.command(name='subscribenpc')
    async def subscribenpc(self, ctx, *, npc_name: str):
        """
        Manually subscribe to respawn alerts for an NPC (admin-only).

        Usage: !subscribenpc <NPC name>
        Example: !subscribenpc Lord of Ire
        """
        if not self._check_admin(ctx):
            await ctx.send("You don't have permission to use this command.")
            return

        npc_name = npc_name.strip('"\'')

        # Get spawn info
        spawn_info = self.npc_timers_repo.get_spawn_info(npc_name)
        if not spawn_info:
            await ctx.send(f"NPC '{npc_name}' not found in spawn database.")
            return

        # Get last kill
        last_kill = self.events_repo.get_last_npc_kill(npc_name)
        if not last_kill:
            await ctx.send(
                f"No kills recorded for '{npc_name}'.\n"
                f"Cannot set alert without a kill timestamp."
            )
            return

        # Calculate alert time
        killed_at = last_kill['killed_at']
        alert_time = killed_at + timedelta(seconds=spawn_info.min_respawn_seconds)
        zone_name = last_kill.get('zone_name')

        # Check if already past
        now = datetime.now()
        if alert_time <= now:
            time_ago = format_duration(int((now - alert_time).total_seconds()))
            await ctx.send(
                f"Respawn window for **{spawn_info.npc_name.replace('_', ' ')}** "
                f"already opened **{time_ago} ago**.\n"
                f"The NPC may have already respawned."
            )
            return

        # Subscribe
        success = self.alerts_repo.subscribe(
            user_id=str(ctx.author.id),
            npc_name=spawn_info.npc_name,
            alert_time=alert_time,
            zone_name=zone_name,
            message_id=str(ctx.message.id),
            channel_id=str(ctx.channel.id)
        )

        if success:
            time_until = format_duration(int((alert_time - now).total_seconds()))
            await ctx.send(
                f"{ALERT_EMOJI} **Subscribed to alert!**\n"
                f"NPC: **{spawn_info.npc_name.replace('_', ' ')}**\n"
                f"Zone: {zone_name or 'Unknown'}\n"
                f"Alert in: **{time_until}**\n"
                f"Alert time: {alert_time.strftime('%Y-%m-%d %H:%M:%S')} PST"
            )
        else:
            await ctx.send("Already subscribed to this NPC or error occurred.")

    @commands.command(name='clearalerts')
    async def clearalerts(self, ctx):
        """
        Clear all your pending alerts.

        Usage: !clearalerts
        """
        user_id = str(ctx.author.id)
        subs = self.alerts_repo.get_user_subscriptions(user_id)

        if not subs:
            await ctx.send("You have no pending alerts to clear.")
            return

        # Delete all pending alerts for this user
        from ..database.connection import DatabaseManager
        with self.alerts_repo.db.events_connection() as conn:
            cursor = conn.execute(
                "DELETE FROM respawn_alerts WHERE user_id = ? AND alerted = 0",
                (user_id,)
            )
            count = cursor.rowcount
            conn.commit()

        await ctx.send(f"Cleared **{count}** pending alert(s).")

    @commands.command(name='reloadlog')
    async def reloadlog(self, ctx):
        """
        Reset log file position to start, re-reading entire log (admin-only).

        WARNING: This will re-process all events from the log file!
        Note: Duplicate events will be skipped (already in database).

        Usage: !reloadlog
        """
        if not self._check_admin(ctx):
            await ctx.send("You don't have permission to use this command.")
            return

        if not self.bot.checkpoint_manager or not self.bot.log_watcher:
            await ctx.send("Log watcher not initialized.")
            return

        log_path = self.bot.log_watcher.log_path

        # Clear the checkpoint (resets to position 0)
        self.bot.checkpoint_manager.clear(log_path)
        self.bot.checkpoint_manager.save()

        # Also reset the in-memory position immediately
        self.bot.log_watcher._position = 0

        await ctx.send(
            f"**Log position reset to start (position 0).**\n"
            f"Re-reading log file now...\n"
            f"Note: Events already in database will be skipped."
        )
        logger.info(f"Log position reset to start by {ctx.author}")

    @commands.command(name='fullreload')
    async def fullreload(self, ctx):
        """
        Clear all events and re-read log from start (admin-only).

        Use this when moving to a new server/channel to re-post all events.
        WARNING: This clears ALL event history, kill timers, and alerts!

        Usage: !fullreload
        """
        if not self._check_admin(ctx):
            await ctx.send("You don't have permission to use this command.")
            return

        if not self.bot.checkpoint_manager or not self.bot.log_watcher:
            await ctx.send("Log watcher not initialized.")
            return

        log_path = self.bot.log_watcher.log_path

        # Clear all events from database
        cleared = self.events_repo.clear_all_events()

        # Clear all alerts
        alerts_cleared = self.alerts_repo.clear_all_alerts()

        # Clear tracked respawn messages
        self.bot._respawn_messages.clear()

        # Reset log position to start
        self.bot.checkpoint_manager.clear(log_path)
        self.bot.checkpoint_manager.save()
        self.bot.log_watcher._position = 0

        await ctx.send(
            f"**Full reload initiated!**\n"
            f"Cleared: {cleared['events']} events, {cleared['kills']} kill records, {alerts_cleared} alerts\n"
            f"Log position reset to 0.\n"
            f"All events will now be re-posted to this channel."
        )
        logger.info(
            f"Full reload by {ctx.author}: cleared {cleared['events']} events, "
            f"{cleared['kills']} kills, {alerts_cleared} alerts"
        )

    @commands.command(name='skiplog')
    async def skiplog(self, ctx):
        """
        Skip to end of log file, ignoring all existing content (admin-only).

        Use this to start fresh without processing old events.

        Usage: !skiplog
        """
        if not self._check_admin(ctx):
            await ctx.send("You don't have permission to use this command.")
            return

        if not self.bot.checkpoint_manager or not self.bot.log_watcher:
            await ctx.send("Log watcher not initialized.")
            return

        log_path = self.bot.log_watcher.log_path

        try:
            # Get current file size
            file_size = log_path.stat().st_size

            # Update checkpoint to end of file
            self.bot.checkpoint_manager.update(
                log_path=log_path,
                position=file_size,
                last_line="[skipped to end]",
                file_size=file_size
            )
            self.bot.checkpoint_manager.save()

            # Also update the in-memory position immediately
            self.bot.log_watcher._position = file_size

            await ctx.send(
                f"**Log position set to end of file.**\n"
                f"Skipped to position: {file_size:,} bytes\n"
                f"Only new log entries will be processed."
            )
            logger.info(f"Log position skipped to end ({file_size} bytes) by {ctx.author}")

        except FileNotFoundError:
            await ctx.send(f"Log file not found: {log_path}")
        except Exception as e:
            await ctx.send(f"Error: {e}")
            logger.error(f"Error skipping log: {e}")

    @commands.command(name='addentry')
    async def addentry(self, ctx, *, log_line: str):
        """
        Manually process a log line as if it came from the log file (admin-only).

        Usage: !addentry [Mon Dec 22 11:20:07 2025] [PVP] Player of <Guild> has killed NPC in Zone!

        The log line must be in the exact EQ log format with [PVP] tag.
        """
        if not self._check_admin(ctx):
            await ctx.send("You don't have permission to use this command.")
            return

        # Clean up the log line (remove any Discord formatting)
        log_line = log_line.strip()
        if log_line.startswith('`') and log_line.endswith('`'):
            log_line = log_line[1:-1]

        # Check for [PVP] tag
        if '[PVP]' not in log_line:
            await ctx.send(
                "**Error:** Log line must contain `[PVP]` tag.\n"
                "Example: `[Mon Dec 22 11:20:07 2025] [PVP] Player of <Guild> has killed NPC in Zone!`"
            )
            return

        # Parse the line
        if not self.bot.log_parser:
            await ctx.send("Log parser not initialized.")
            return

        event = self.bot.log_parser.parse(log_line)
        if not event:
            await ctx.send(
                "**Error:** Could not parse log line. Make sure it matches one of these formats:\n"
                "• `[PVP] Player of <Guild> has killed NPC in Zone!` (NPC kill)\n"
                "• `[PVP] Player of <Guild> has died to NPC in combat!` (death to NPC)\n"
                "• `[PVP] Player of <Guild> has been killed in combat by Killer of <Guild>!` (PvP)\n"
                "• `[PVP] Player of <Guild> has unalived themselves!` (suicide)"
            )
            return

        # Store in database
        event_id = self.events_repo.store_event(event)
        if event_id is None:
            await ctx.send("**Warning:** Event already exists in database (duplicate).")
            return

        # Route to Discord
        if self.bot.event_router:
            await self.bot.event_router.route_event(event, event_id)

        await ctx.send(
            f"**Entry added successfully!**\n"
            f"Type: `{event.event_type.value}`\n"
            f"Player: **{event.formatted_player}**\n"
            f"{'NPC: **' + event.npc_name + '**' if event.npc_name else ''}\n"
            f"{'Killer: **' + event.formatted_killer + '**' if event.killer_name else ''}\n"
            f"Event ID: {event_id}"
        )
        logger.info(f"Manual entry added by {ctx.author}: {event.event_type.value} - {log_line[:50]}...")

    @debug.error
    @testalert.error
    @subscribenpc.error
    @clearalerts.error
    @reloadlog.error
    @fullreload.error
    @skiplog.error
    @addentry.error
    async def debug_error(self, ctx, error):
        """Handle errors from debug commands."""
        logger.error(f"Debug command error: {error}")
        await ctx.send(f"Error: {error}")
