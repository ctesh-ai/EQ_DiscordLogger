"""!showall command for listing recent NPC kills with respawn predictions."""

import logging
from datetime import datetime, timedelta

from discord.ext import commands
import discord

from ..database.events_repo import EventsRepository
from ..database.npc_timers_repo import NPCTimersRepository
from ..discord_integration.embeds import create_showall_embed

logger = logging.getLogger(__name__)


class ShowAllCommand(commands.Cog):
    """Command cog for !showall."""

    def __init__(
        self,
        bot: commands.Bot,
        events_repo: EventsRepository,
        npc_timers_repo: NPCTimersRepository
    ):
        """
        Initialize the showall command.

        Args:
            bot: Discord bot instance
            events_repo: Events repository for kill history
            npc_timers_repo: NPC timers repository for spawn times
        """
        self.bot = bot
        self.events_repo = events_repo
        self.npc_timers_repo = npc_timers_repo

    @commands.command(name='showall')
    async def showall(self, ctx, days: int = 7):
        """
        List all NPCs killed in the last N days with respawn predictions.

        Usage:
            !showall        - Shows last 7 days
            !showall 3      - Shows last 3 days

        Args:
            days: Number of days to look back (default 7, max 14)
        """
        # Validate days parameter
        if days < 1:
            days = 1
        elif days > 14:
            days = 14
            await ctx.send("Note: Maximum lookback is 14 days.")

        logger.info(f"Showall query for last {days} days")

        # Get kills since cutoff
        cutoff = datetime.now() - timedelta(days=days)
        kills = self.events_repo.get_npc_kills_since(cutoff)

        if not kills:
            embed = discord.Embed(
                title=f"NPC Kills (Last {days} Days)",
                description="No NPC kills recorded in this time period.",
                color=discord.Color.blue()
            )
            await ctx.send(embed=embed)
            return

        # Add spawn info to each kill
        for kill in kills:
            spawn_info = self.npc_timers_repo.get_spawn_info(kill['npc_name'])
            kill['spawn_info'] = spawn_info

        # Sort by respawn time (longest first, unknown at bottom)
        def get_respawn_seconds(kill):
            spawn_info = kill.get('spawn_info')
            if spawn_info:
                return spawn_info.min_respawn_seconds
            return -1  # Unknown spawns go to bottom

        kills.sort(key=get_respawn_seconds, reverse=True)

        # Paginate results (10 per page)
        items_per_page = 10
        total_pages = (len(kills) + items_per_page - 1) // items_per_page

        for page_num in range(total_pages):
            start_idx = page_num * items_per_page
            end_idx = start_idx + items_per_page
            page_kills = kills[start_idx:end_idx]

            embed = create_showall_embed(
                kills=page_kills,
                page=page_num + 1,
                total_pages=total_pages,
                timezone_suffix="PST"
            )

            await ctx.send(embed=embed)

            # Rate limiting: small delay between pages
            if page_num < total_pages - 1:
                import asyncio
                await asyncio.sleep(0.5)

        # Summary footer
        await ctx.send(f"Total: **{len(kills)}** NPC kills in the last {days} days.")

    @showall.error
    async def showall_error(self, ctx, error):
        """Handle errors from the showall command."""
        if isinstance(error, commands.BadArgument):
            await ctx.send(
                "Usage: `!showall [days]`\n"
                "Example: `!showall 7`"
            )
        else:
            logger.error(f"Showall command error: {error}")
            await ctx.send("An error occurred while listing kills.")
