"""Log parser for EverQuest PVP events."""

import logging
from datetime import datetime
from typing import Optional

from .patterns import (
    PLAYER_KILLED_NPC,
    NPC_KILLED_PLAYER,
    PLAYER_KILLED_PLAYER,
    SUICIDE,
    PVP_TAG_CHECK,
    TIMESTAMP_FORMAT,
)
from .pvp_events import PVPEvent, EventType

logger = logging.getLogger(__name__)


class LogParser:
    """Parses EverQuest log lines and extracts PVP events."""

    def __init__(self):
        """Initialize the parser."""
        self._parse_count = 0
        self._error_count = 0

    def parse(self, line: str) -> Optional[PVPEvent]:
        """
        Parse a single log line and return a PVPEvent if it matches.

        Args:
            line: Raw log line from the EQ log file

        Returns:
            PVPEvent if the line is a valid PVP event, None otherwise
        """
        # Quick check - skip lines without [PVP] tag
        if not PVP_TAG_CHECK.search(line):
            return None

        line = line.strip()
        if not line:
            return None

        # Try each pattern in order of expected frequency
        event = self._try_npc_killed_player(line)
        if event:
            return event

        event = self._try_player_killed_npc(line)
        if event:
            return event

        event = self._try_player_killed_player(line)
        if event:
            return event

        event = self._try_suicide(line)
        if event:
            return event

        # Line has [PVP] but didn't match any pattern - log for debugging
        logger.debug(f"Unmatched PVP line: {line}")
        return None

    def _parse_timestamp(self, timestamp_str: str) -> Optional[datetime]:
        """Parse EQ timestamp string to datetime."""
        try:
            # Handle single-digit days with leading space
            normalized = ' '.join(timestamp_str.split())
            return datetime.strptime(normalized, TIMESTAMP_FORMAT)
        except ValueError as e:
            logger.warning(f"Failed to parse timestamp '{timestamp_str}': {e}")
            return None

    def _try_player_killed_npc(self, line: str) -> Optional[PVPEvent]:
        """Try to parse as Player killed NPC event."""
        match = PLAYER_KILLED_NPC.match(line)
        if not match:
            return None

        timestamp = self._parse_timestamp(match.group(1))
        if not timestamp:
            return None

        self._parse_count += 1
        return PVPEvent(
            event_type=EventType.PLAYER_KILLED_NPC,
            timestamp=timestamp,
            raw_line=line,
            player_name=match.group(2),
            player_guild=match.group(3),
            npc_name=match.group(4),
            zone_name=match.group(5),
        )

    def _try_npc_killed_player(self, line: str) -> Optional[PVPEvent]:
        """Try to parse as NPC killed Player event."""
        match = NPC_KILLED_PLAYER.match(line)
        if not match:
            return None

        timestamp = self._parse_timestamp(match.group(1))
        if not timestamp:
            return None

        self._parse_count += 1
        return PVPEvent(
            event_type=EventType.NPC_KILLED_PLAYER,
            timestamp=timestamp,
            raw_line=line,
            player_name=match.group(2),
            player_guild=match.group(3),
            npc_name=match.group(4),
        )

    def _try_player_killed_player(self, line: str) -> Optional[PVPEvent]:
        """Try to parse as Player killed Player event."""
        match = PLAYER_KILLED_PLAYER.match(line)
        if not match:
            return None

        timestamp = self._parse_timestamp(match.group(1))
        if not timestamp:
            return None

        self._parse_count += 1
        return PVPEvent(
            event_type=EventType.PLAYER_KILLED_PLAYER,
            timestamp=timestamp,
            raw_line=line,
            player_name=match.group(2),  # Victim
            player_guild=match.group(3),  # Victim guild
            killer_name=match.group(4),
            killer_guild=match.group(5),
        )

    def _try_suicide(self, line: str) -> Optional[PVPEvent]:
        """Try to parse as Suicide event."""
        match = SUICIDE.match(line)
        if not match:
            return None

        timestamp = self._parse_timestamp(match.group(1))
        if not timestamp:
            return None

        self._parse_count += 1
        return PVPEvent(
            event_type=EventType.SUICIDE,
            timestamp=timestamp,
            raw_line=line,
            player_name=match.group(2),
            player_guild=match.group(3),
        )

    @property
    def stats(self) -> dict:
        """Return parsing statistics."""
        return {
            "parsed_count": self._parse_count,
            "error_count": self._error_count,
        }
