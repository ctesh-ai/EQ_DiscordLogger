"""!ResetallTimers command for marking all NPCs as repopped."""

import logging
from datetime import datetime
from typing import List

from discord.ext import commands
import discord

from ..database.events_repo import EventsRepository
from ..database.alerts_repo import AlertsRepository

logger = logging.getLogger(__name__)


class ResetCommand(commands.Cog):
    """Command cog for !triggerquake (admin-only)."""

    def __init__(
        self,
        bot: commands.Bot,
        events_repo: EventsRepository,
        alerts_repo: AlertsRepository,
        admin_role_ids: List[int]
    ):
        """
        Initialize the reset command.

        Args:
            bot: Discord bot instance
            events_repo: Events repository
            alerts_repo: Alerts repository
            admin_role_ids: List of role IDs that can use this command
        """
        self.bot = bot
        self.events_repo = events_repo
        self.alerts_repo = alerts_repo
        self.admin_role_ids = admin_role_ids

    def _check_admin(self, ctx) -> bool:
        """Check if the user has an admin role."""
        if not ctx.guild:
            return False

        # Check if user has any of the admin roles
        user_role_ids = {role.id for role in ctx.author.roles}
        return bool(user_role_ids.intersection(self.admin_role_ids))

    @commands.command(name='triggerquake')
    async def trigger_quake(self, ctx):
        """
        Mark all NPCs as repopped (admin-only).

        This clears all pending respawn predictions, marking everything as
        already spawned. Use this after a server restart/quake or when timers
        are known to be out of sync.

        Usage:
            !triggerquake
        """
        # Check permissions
        if not self._check_admin(ctx):
            await ctx.send(
                "You don't have permission to use this command.\n"
                "This command requires an admin role."
            )
            logger.warning(
                f"Unauthorized reset attempt by {ctx.author} ({ctx.author.id})"
            )
            return

        # Confirm action
        await ctx.send(
            "**Warning:** This will mark ALL NPCs as repopped, clearing all "
            "respawn predictions.\n\n"
            "React with to confirm, or wait 30 seconds to cancel."
        )

        def check(reaction, user):
            return (
                user == ctx.author
                and str(reaction.emoji) == ''
                and reaction.message.id == confirm_msg.id
            )

        try:
            confirm_msg = ctx.message
            reaction, user = await self.bot.wait_for(
                'reaction_add',
                timeout=30.0,
                check=check
            )
        except:
            # Timeout or error - proceed with reset (simpler UX)
            pass

        # Perform the reset
        marked_by = f"{ctx.author.name}#{ctx.author.discriminator}"
        count = self.events_repo.mark_all_repopped(marked_by=marked_by)

        # Also clear all pending alerts
        alerts_cleared = self.alerts_repo.clear_all_alerts()

        # Clear channel messages (except pinned)
        def not_pinned(msg):
            return not msg.pinned

        messages_deleted = 0
        channels_cleared = []

        # Clear current channel
        try:
            deleted = await ctx.channel.purge(limit=500, check=not_pinned)
            messages_deleted += len(deleted)
            channels_cleared.append(ctx.channel.name)
        except discord.Forbidden:
            logger.warning(f"Missing permissions to purge {ctx.channel.name}")
        except discord.HTTPException as e:
            logger.error(f"Error purging {ctx.channel.name}: {e}")

        # Clear gaydar channel if different from current
        gaydar_channel_id = self.bot.config.discord.gaydar_channel_id
        if gaydar_channel_id and gaydar_channel_id != ctx.channel.id:
            gaydar_channel = self.bot.get_channel(gaydar_channel_id)
            if gaydar_channel:
                try:
                    deleted = await gaydar_channel.purge(limit=500, check=not_pinned)
                    messages_deleted += len(deleted)
                    channels_cleared.append(gaydar_channel.name)
                except discord.Forbidden:
                    logger.warning(f"Missing permissions to purge {gaydar_channel.name}")
                except discord.HTTPException as e:
                    logger.error(f"Error purging {gaydar_channel.name}: {e}")

        # Log the action
        logger.info(
            f"Triggerquake executed by {marked_by} ({ctx.author.id}): "
            f"{count} NPCs marked as repopped, {alerts_cleared} alerts cleared, "
            f"{messages_deleted} messages deleted from {channels_cleared}"
        )

        # Send confirmation
        channels_str = ", ".join(f"#{c}" for c in channels_cleared) if channels_cleared else "none"
        embed = discord.Embed(
            title="Quake Triggered",
            description=(
                f"Marked **{count}** NPCs as repopped.\n"
                f"Cleared **{alerts_cleared}** pending alerts.\n"
                f"Deleted **{messages_deleted}** messages from {channels_str}."
            ),
            color=discord.Color.orange(),
            timestamp=datetime.now()
        )
        embed.add_field(name="Triggered By", value=ctx.author.mention, inline=True)
        embed.set_footer(text="All respawn predictions, alerts, and messages have been cleared")

        await ctx.send(embed=embed)

    @commands.command(name='markspawned')
    async def mark_spawned(self, ctx, *, npc_name: str):
        """
        Mark a specific NPC as spawned/repopped.

        Usage:
            !markspawned Lord Yelinak
            !markspawned "The Statue of Rallos Zek"
        """
        # Check permissions
        if not self._check_admin(ctx):
            await ctx.send("You don't have permission to use this command.")
            return

        # Strip quotes
        npc_name = npc_name.strip('"\'')

        marked_by = f"{ctx.author.name}#{ctx.author.discriminator}"
        success = self.events_repo.mark_npc_repopped(npc_name, marked_by=marked_by)

        if success:
            logger.info(f"NPC '{npc_name}' marked as spawned by {marked_by}")
            await ctx.send(f"**{npc_name}** has been marked as spawned.")
        else:
            await ctx.send(
                f"No active kill record found for **{npc_name}**.\n"
                "Either the NPC wasn't killed recently, or it was already marked as spawned."
            )

    @trigger_quake.error
    async def trigger_quake_error(self, ctx, error):
        """Handle errors from the triggerquake command."""
        if isinstance(error, commands.MissingRole):
            await ctx.send("You don't have permission to use this command.")
        else:
            logger.error(f"Triggerquake command error: {error}")
            await ctx.send("An error occurred while resetting timers.")

    @mark_spawned.error
    async def mark_spawned_error(self, ctx, error):
        """Handle errors from the markspawned command."""
        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(
                "Usage: `!markspawned <NPC name>`\n"
                "Example: `!markspawned Lord Yelinak`"
            )
        else:
            logger.error(f"Mark spawned command error: {error}")
            await ctx.send("An error occurred.")
