"""!timers command for viewing user's respawn alert subscriptions."""

import logging
from datetime import datetime

import discord
from discord.ext import commands

from ..database.alerts_repo import AlertsRepository
from ..discord_integration.embeds import format_duration, ALERT_EMOJI

logger = logging.getLogger(__name__)


class TimersCommand(commands.Cog):
    """Command cog for !timers."""

    def __init__(self, bot: commands.Bot, alerts_repo: AlertsRepository):
        """
        Initialize the timers command.

        Args:
            bot: Discord bot instance
            alerts_repo: Alerts repository for subscriptions
        """
        self.bot = bot
        self.alerts_repo = alerts_repo

    @commands.command(name='timers')
    async def timers(self, ctx):
        """
        Show your active respawn alert subscriptions.

        Usage:
            !timers
        """
        user_id = str(ctx.author.id)

        # Get user's subscriptions
        subscriptions = self.alerts_repo.get_user_subscriptions(user_id)

        if not subscriptions:
            await ctx.send(
                f"You have no active respawn alerts.\n"
                f"Use `!respawn <NPC name>` and click the {ALERT_EMOJI} reaction to subscribe."
            )
            return

        embed = discord.Embed(
            title=f"{ALERT_EMOJI} Your Respawn Alerts",
            color=discord.Color.blue()
        )

        now = datetime.now()

        lines = []
        for sub in subscriptions:
            npc_name = sub.npc_name.replace('_', ' ')
            alert_time = sub.alert_time

            # Calculate time until alert
            if alert_time > now:
                time_until = alert_time - now
                time_str = format_duration(int(time_until.total_seconds()))
                status = f"in **{time_str}**"
            else:
                time_since = now - alert_time
                time_str = format_duration(int(time_since.total_seconds()))
                status = f"**READY** ({time_str} ago)"

            # Format the alert time
            date_str = alert_time.strftime("%a %b %d at %I:%M %p")

            zone_info = f" ({sub.zone_name})" if sub.zone_name else ""

            lines.append(
                f"**{npc_name}**{zone_info}\n"
                f"  └ {date_str} PST - {status}"
            )

        embed.description = "\n\n".join(lines)
        embed.set_footer(text=f"{len(subscriptions)} active alert(s) | Remove by un-reacting {ALERT_EMOJI}")

        await ctx.send(embed=embed)

    @timers.error
    async def timers_error(self, ctx, error):
        """Handle errors from the timers command."""
        logger.error(f"Timers command error: {error}")
        await ctx.send("An error occurred while fetching your timers.")
