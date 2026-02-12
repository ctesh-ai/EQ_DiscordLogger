"""Discord embed builders for PVP events."""

import discord
from datetime import datetime, timedelta
from typing import Optional, Tuple

from ..parsers.pvp_events import PVPEvent, EventType
from ..database.models import NPCSpawnInfo

# Emoji for subscribing to respawn alerts
ALERT_EMOJI = "🔔"


def format_duration(total_seconds: int) -> str:
    """
    Format a duration in seconds to human-readable string.

    Examples:
        3600 -> "1 hour"
        86400 -> "1 day"
        259200 -> "3 days"
        302400 -> "3 days and 12 hours"
        3660 -> "1 hour and 1 minute"
    """
    if total_seconds <= 0:
        return "0 minutes"

    days, remainder = divmod(total_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)

    parts = []

    if days > 0:
        parts.append(f"{days} day" if days == 1 else f"{days} days")
    if hours > 0:
        parts.append(f"{hours} hour" if hours == 1 else f"{hours} hours")
    if minutes > 0 and days == 0:  # Only show minutes if less than a day
        parts.append(f"{minutes} minute" if minutes == 1 else f"{minutes} minutes")

    if not parts:
        return "less than a minute"
    elif len(parts) == 1:
        return parts[0]
    elif len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    else:
        return f"{parts[0]}, {parts[1]}, and {parts[2]}"


def format_duration_short(total_seconds: int) -> str:
    """
    Format a duration in seconds to short human-readable string.

    Examples:
        3600 -> "1h"
        86400 -> "1d"
        259200 -> "3d"
        302400 -> "3d 12h"
    """
    if total_seconds <= 0:
        return "0m"

    days, remainder = divmod(total_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)

    parts = []

    if days > 0:
        parts.append(f"{days}d")
    if hours > 0:
        parts.append(f"{hours}h")
    if minutes > 0 and days == 0:  # Only show minutes if less than a day
        parts.append(f"{minutes}m")

    if not parts:
        return "<1m"

    return " ".join(parts)


def create_npc_kill_embed(
    event: PVPEvent,
    timezone_suffix: str = "PST",
    drops: Optional[list] = None
) -> discord.Embed:
    """
    Create an embed for a Player killed NPC event.

    Args:
        event: The PVP event
        timezone_suffix: Timezone label to display
        drops: Optional list of item drops with 'item_name' and 'drop_chance'

    Returns:
        Discord embed for the NPC kill channel
    """
    embed = discord.Embed(
        title="NPC Killed",
        color=discord.Color.green(),
        timestamp=event.timestamp
    )

    # Player info
    player_str = event.formatted_player
    embed.add_field(name="Player", value=player_str, inline=True)

    # NPC info
    embed.add_field(name="NPC", value=event.npc_name or "Unknown", inline=True)

    # Zone info
    if event.zone_name:
        embed.add_field(name="Zone", value=event.zone_name, inline=True)

    # Add drops section if available
    if drops:
        drops_lines = []
        for drop in drops[:6]:  # Limit to 6 items for kill embeds
            item_name = drop['item_name']
            chance = drop['drop_chance']
            if chance >= 100:
                chance_str = "100%"
            elif chance >= 10:
                chance_str = f"{chance:.0f}%"
            elif chance >= 1:
                chance_str = f"{chance:.1f}%"
            else:
                chance_str = f"{chance:.2f}%"
            drops_lines.append(f"• {item_name} ({chance_str})")

        if drops_lines:
            embed.add_field(
                name="📦 Drops",
                value="\n".join(drops_lines),
                inline=False
            )

    # Footer with timezone
    embed.set_footer(text=f"Time shown in {timezone_suffix}")

    return embed


def create_gaydar_embed(event: PVPEvent, timezone_suffix: str = "PST") -> discord.Embed:
    """
    Create an embed for Gaydar channel events (deaths, PvP, suicides).

    Args:
        event: The PVP event
        timezone_suffix: Timezone label to display

    Returns:
        Discord embed for the Gaydar channel
    """
    if event.event_type == EventType.NPC_KILLED_PLAYER:
        return _create_death_to_npc_embed(event, timezone_suffix)
    elif event.event_type == EventType.PLAYER_KILLED_PLAYER:
        return _create_pvp_kill_embed(event, timezone_suffix)
    elif event.event_type == EventType.SUICIDE:
        return _create_suicide_embed(event, timezone_suffix)
    else:
        # Fallback
        return discord.Embed(
            title="PVP Event",
            description=event.raw_line,
            color=discord.Color.grey(),
            timestamp=event.timestamp
        )


def _create_death_to_npc_embed(event: PVPEvent, timezone_suffix: str) -> discord.Embed:
    """Create embed for player death to NPC."""
    embed = discord.Embed(
        title="Player Died to NPC",
        color=discord.Color.red(),
        timestamp=event.timestamp
    )

    # Victim
    victim_str = event.formatted_player
    embed.add_field(name="Victim", value=victim_str, inline=True)

    # Killer NPC
    embed.add_field(name="Killed By", value=event.npc_name or "Unknown NPC", inline=True)

    embed.set_footer(text=f"Time shown in {timezone_suffix}")
    return embed


def _create_pvp_kill_embed(event: PVPEvent, timezone_suffix: str) -> discord.Embed:
    """Create embed for PvP kill."""
    embed = discord.Embed(
        title="PvP Kill",
        color=discord.Color.orange(),
        timestamp=event.timestamp
    )

    # Killer
    killer_str = event.formatted_killer
    embed.add_field(name="Killer", value=killer_str, inline=True)

    # Victim
    victim_str = event.formatted_player
    embed.add_field(name="Victim", value=victim_str, inline=True)

    embed.set_footer(text=f"Time shown in {timezone_suffix}")
    return embed


def _create_suicide_embed(event: PVPEvent, timezone_suffix: str) -> discord.Embed:
    """Create embed for suicide."""
    embed = discord.Embed(
        title="Suicide",
        description=f"**{event.formatted_player}** has unalived themselves",
        color=discord.Color.dark_grey(),
        timestamp=event.timestamp
    )

    embed.set_footer(text=f"Time shown in {timezone_suffix}")
    return embed


def create_respawn_embed(
    npc_name: str,
    last_kill: Optional[dict],
    spawn_info: Optional[NPCSpawnInfo],
    timezone_suffix: str = "PST",
    show_alert_hint: bool = True,
    drops: Optional[list] = None
) -> discord.Embed:
    """
    Create an embed for !respawn command response.

    Args:
        npc_name: The NPC name queried
        last_kill: Last kill info from database (or None)
        spawn_info: Spawn timer info from NPC database (or None)
        timezone_suffix: Timezone label to display
        show_alert_hint: Whether to show the alert subscription hint
        drops: Optional list of item drops with 'item_name' and 'drop_chance'

    Returns:
        Discord embed with respawn information
    """
    # Clean up NPC name for display (replace underscores with spaces)
    display_name = npc_name.replace('_', ' ')

    # Determine zone to show in title
    # Priority: last_kill zone > spawn_info zone > None
    title_zone = None
    if last_kill and last_kill.get('zone_name'):
        title_zone = last_kill['zone_name']
    elif spawn_info and spawn_info.zone_short_name:
        title_zone = spawn_info.zone_short_name

    # Build title with zone if available
    if title_zone:
        title = f"Respawn Info: {display_name} | Zone: {title_zone}"
    else:
        title = f"Respawn Info: {display_name}"

    embed = discord.Embed(
        title=title,
        color=discord.Color.blue()
    )

    # Case 1: No spawn info in database
    if spawn_info is None:
        embed.description = "NPC not found in spawn database."
        if last_kill:
            _add_last_kill_field(embed, last_kill, timezone_suffix)
            embed.add_field(
                name="Respawn Timer",
                value="Unknown (NPC not in database)",
                inline=False
            )
        return embed

    # Case 2: No recent kill - show base timer info with human-readable duration
    if last_kill is None:
        # Calculate human-readable durations
        min_duration = format_duration(spawn_info.min_respawn_seconds)
        max_duration = format_duration(spawn_info.max_respawn_seconds)

        embed.description = "No recent kills recorded for this NPC."

        # Show timer in both formats
        timer_value = spawn_info.format_respawn_window()
        if spawn_info.min_respawn_seconds == spawn_info.max_respawn_seconds:
            timer_value += f"\n({min_duration})"
        else:
            timer_value += f"\n({min_duration} to {max_duration})"

        embed.add_field(
            name="Base Respawn Timer",
            value=timer_value,
            inline=True
        )
        if spawn_info.spawn_point_count > 1:
            embed.add_field(
                name="Spawn Points",
                value=str(spawn_info.spawn_point_count),
                inline=True
            )

        # No kill recorded = no respawn time to alert for
        embed.set_footer(text="Kill this NPC to start tracking respawn timer")
        return embed

    # Case 3: Has kill and marked as repopped
    if last_kill.get('marked_repopped'):
        embed.description = "This NPC has been marked as repopped."
        _add_last_kill_field(embed, last_kill, timezone_suffix)
        embed.add_field(
            name="Status",
            value="Marked as available",
            inline=False
        )
        return embed

    # Case 4: Has kill, calculate respawn window
    _add_last_kill_field(embed, last_kill, timezone_suffix)

    killed_at = last_kill['killed_at']
    respawn_min = killed_at + timedelta(seconds=spawn_info.min_respawn_seconds)
    respawn_max = killed_at + timedelta(seconds=spawn_info.max_respawn_seconds)

    # Get zone info
    zone_name = last_kill.get('zone_name', 'Unknown Zone')

    # Human-readable durations
    min_duration = format_duration(spawn_info.min_respawn_seconds)
    max_duration = format_duration(spawn_info.max_respawn_seconds)

    # Format times
    time_format = "%Y-%m-%d %H:%M:%S"
    date_format = "%a %b %d at %I:%M %p"  # e.g., "Sat Dec 21 at 05:03 PM"

    # Build the main respawn prediction message
    if spawn_info.min_respawn_seconds == spawn_info.max_respawn_seconds:
        respawn_msg = (
            f"**{display_name}** should respawn in **{zone_name}** on:\n"
            f"📅 **{respawn_min.strftime(date_format)}** {timezone_suffix}\n"
            f"⏱️ Timer: {min_duration}"
        )
    else:
        respawn_msg = (
            f"**{display_name}** should respawn in **{zone_name}**:\n"
            f"📅 Earliest: **{respawn_min.strftime(date_format)}** {timezone_suffix}\n"
            f"📅 Latest: **{respawn_max.strftime(date_format)}** {timezone_suffix}\n"
            f"⏱️ Timer: {min_duration} to {max_duration}"
        )

    embed.add_field(
        name="Respawn Prediction",
        value=respawn_msg,
        inline=False
    )

    # Calculate current status
    now = datetime.now()
    if now < respawn_min:
        time_until = respawn_min - now
        time_until_str = format_duration(int(time_until.total_seconds()))
        status = f"⏳ Window opens in **{time_until_str}**"
        embed.color = discord.Color.yellow()
    elif now <= respawn_max:
        status = "🟢 **IN SPAWN WINDOW NOW** - Check the spawn!"
        embed.color = discord.Color.green()
    else:
        time_since = now - respawn_max
        time_since_str = format_duration_short(int(time_since.total_seconds()))
        status = f"✅ Window passed {time_since_str} ago - likely already spawned"
        embed.color = discord.Color.light_grey()

    embed.add_field(
        name="Status",
        value=status,
        inline=False
    )

    # Add drops section if available
    if drops:
        drops_lines = []
        for drop in drops[:8]:  # Limit to 8 items to avoid embed limits
            item_name = drop['item_name']
            chance = drop['drop_chance']
            # Format chance nicely
            if chance >= 100:
                chance_str = "100%"
            elif chance >= 10:
                chance_str = f"{chance:.0f}%"
            elif chance >= 1:
                chance_str = f"{chance:.1f}%"
            else:
                chance_str = f"{chance:.2f}%"
            drops_lines.append(f"• {item_name} ({chance_str})")

        if drops_lines:
            embed.add_field(
                name="📦 Notable Drops",
                value="\n".join(drops_lines),
                inline=False
            )

    # Footer with spawn point info and alert hint
    footer_parts = []
    if spawn_info.spawn_point_count > 1:
        footer_parts.append(f"{spawn_info.spawn_point_count} spawn points")
    footer_parts.append(timezone_suffix)

    if show_alert_hint:
        footer_parts.append(f"React with {ALERT_EMOJI} to get alerted at earliest respawn")

    embed.set_footer(text=" | ".join(footer_parts))

    return embed


def _add_last_kill_field(embed: discord.Embed, last_kill: dict, timezone_suffix: str) -> None:
    """Add last kill information to an embed."""
    killed_at = last_kill['killed_at']
    killed_by = last_kill['killed_by']
    killed_by_guild = last_kill.get('killed_by_guild', '')

    if killed_by_guild:
        killer_str = f"{killed_by} <{killed_by_guild}>"
    else:
        killer_str = killed_by

    zone = last_kill.get('zone_name', '')
    zone_str = f" in {zone}" if zone else ""

    time_format = "%Y-%m-%d %H:%M:%S"
    embed.add_field(
        name="Last Kill",
        value=f"By **{killer_str}**{zone_str}\n{killed_at.strftime(time_format)} {timezone_suffix}",
        inline=False
    )


def create_showall_embed(
    kills: list,
    page: int,
    total_pages: int,
    timezone_suffix: str = "PST"
) -> discord.Embed:
    """
    Create an embed for !showall command (paginated).

    Args:
        kills: List of kill records with spawn info
        page: Current page number (1-indexed)
        total_pages: Total number of pages
        timezone_suffix: Timezone label

    Returns:
        Discord embed with kill listing
    """
    embed = discord.Embed(
        title=f"NPC Kills (Last 7 Days) - Page {page}/{total_pages}",
        color=discord.Color.blue()
    )

    if not kills:
        embed.description = "No NPC kills recorded in the last 7 days."
        return embed

    lines = []
    for kill in kills:
        npc_name = kill['npc_name']
        killed_at = kill['killed_at']
        spawn_info = kill.get('spawn_info')

        # Format respawn status
        if spawn_info:
            respawn_max = killed_at + timedelta(seconds=spawn_info.max_respawn_seconds)
            now = datetime.now()

            if now > respawn_max:
                status = "likely up"
            elif now >= killed_at + timedelta(seconds=spawn_info.min_respawn_seconds):
                status = "IN WINDOW"
            else:
                time_until = (killed_at + timedelta(seconds=spawn_info.min_respawn_seconds)) - now
                status = f"~{format_duration_short(int(time_until.total_seconds()))}"
        else:
            status = "unknown"

        time_str = killed_at.strftime("%m/%d %H:%M")
        lines.append(f"**{npc_name}** - {time_str} [{status}]")

    embed.description = "\n".join(lines)
    embed.set_footer(text=f"Times in {timezone_suffix}")

    return embed
