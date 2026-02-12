"""!respawn command for querying NPC respawn times."""

import logging
from datetime import timedelta

from discord.ext import commands

from ..database.events_repo import EventsRepository
from ..database.npc_timers_repo import NPCTimersRepository
from ..discord_integration.embeds import create_respawn_embed, ALERT_EMOJI

logger = logging.getLogger(__name__)


class RespawnCommand(commands.Cog):
    """Command cog for !respawn."""

    def __init__(
        self,
        bot: commands.Bot,
        events_repo: EventsRepository,
        npc_timers_repo: NPCTimersRepository
    ):
        """
        Initialize the respawn command.

        Args:
            bot: Discord bot instance
            events_repo: Events repository for kill history
            npc_timers_repo: NPC timers repository for spawn times
        """
        self.bot = bot
        self.events_repo = events_repo
        self.npc_timers_repo = npc_timers_repo

    @commands.command(name='respawn')
    async def respawn(self, ctx, *, npc_name: str):
        """
        Show last kill and predicted respawn window for an NPC.

        Usage:
            !respawn "NPC Name"
            !respawn The Statue of Rallos Zek
            !respawn lord yelinak

        Args:
            npc_name: Name of the NPC (quotes optional, case-insensitive)
        """
        # Strip quotes if present
        npc_name = npc_name.strip('"\'')

        if len(npc_name) < 2:
            await ctx.send("Please provide an NPC name (at least 2 characters).")
            return

        logger.info(f"Respawn query for: {npc_name}")

        # Get spawn info from NPC timers database
        spawn_info = self.npc_timers_repo.get_spawn_info(npc_name)

        # Get last kill from events database
        last_kill = self.events_repo.get_last_npc_kill(npc_name)

        # Get item drops for the NPC
        drops = self.npc_timers_repo.get_npc_drops(npc_name, limit=8)

        # Create and send embed
        embed = create_respawn_embed(
            npc_name=npc_name,
            last_kill=last_kill,
            spawn_info=spawn_info,
            timezone_suffix="PST",
            drops=drops
        )

        message = await ctx.send(embed=embed)

        # Calculate alert time and register for reaction tracking
        alert_time = None
        zone_name = None

        if last_kill and spawn_info:
            # Calculate earliest respawn time from last kill
            killed_at = last_kill['killed_at']
            alert_time = killed_at + timedelta(seconds=spawn_info.min_respawn_seconds)
            zone_name = last_kill.get('zone_name')

            # Register the message for reaction tracking
            self.bot.register_respawn_message(
                message_id=message.id,
                npc_name=spawn_info.npc_name if spawn_info else npc_name,
                alert_time=alert_time,
                zone_name=zone_name
            )

            # Add the alert emoji as a reaction for easy subscription
            try:
                await message.add_reaction(ALERT_EMOJI)
            except Exception as e:
                logger.debug(f"Could not add reaction: {e}")

        # If NPC not found in database, suggest similar names
        if spawn_info is None:
            similar = self.npc_timers_repo.search_npcs(npc_name, limit=5)
            if similar:
                suggestions = "\n".join(f"  - {name}" for name in similar)
                await ctx.send(f"Did you mean one of these?\n{suggestions}")

    @respawn.error
    async def respawn_error(self, ctx, error):
        """Handle errors from the respawn command."""
        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(
                "Usage: `!respawn <NPC name>`\n"
                "Example: `!respawn Lord Yelinak`"
            )
        else:
            logger.error(f"Respawn command error: {error}")
            await ctx.send("An error occurred while looking up respawn info.")
