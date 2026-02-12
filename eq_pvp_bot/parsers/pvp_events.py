"""PVP event data classes."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
import hashlib


class EventType(Enum):
    """Types of PVP events that can be parsed from the log."""
    PLAYER_KILLED_NPC = "player_killed_npc"
    NPC_KILLED_PLAYER = "npc_killed_player"
    PLAYER_KILLED_PLAYER = "player_killed_player"
    SUICIDE = "suicide"


@dataclass
class PVPEvent:
    """Represents a parsed PVP event from the EQ log file."""

    event_type: EventType
    timestamp: datetime
    raw_line: str

    # Primary actor (the player who did something or had something done to them)
    player_name: str
    player_guild: str

    # For NPC-related events
    npc_name: Optional[str] = None
    zone_name: Optional[str] = None

    # For PvP events (killer info when player kills another player)
    killer_name: Optional[str] = None
    killer_guild: Optional[str] = None

    # Computed fields
    line_hash: str = field(default="", init=False)

    def __post_init__(self):
        """Compute line hash after initialization."""
        self.line_hash = self._compute_hash()

        # Normalize empty guild to empty string
        if self.player_guild == " ":
            self.player_guild = ""
        if self.killer_guild == " ":
            self.killer_guild = ""

    def _compute_hash(self) -> str:
        """Generate a unique hash for this event to prevent duplicates."""
        # Use the raw line for hashing to ensure uniqueness
        return hashlib.md5(self.raw_line.encode('utf-8')).hexdigest()[:16]

    @property
    def formatted_player(self) -> str:
        """Return formatted player name with guild."""
        if self.player_guild:
            return f"{self.player_name} <{self.player_guild}>"
        return self.player_name

    @property
    def formatted_killer(self) -> str:
        """Return formatted killer name with guild (for PvP events)."""
        if self.killer_name:
            if self.killer_guild:
                return f"{self.killer_name} <{self.killer_guild}>"
            return self.killer_name
        return ""

    def get_channel_type(self) -> str:
        """Determine which Discord channel this event should go to."""
        if self.event_type == EventType.PLAYER_KILLED_NPC:
            return "npc_kills"
        else:
            # NPC_KILLED_PLAYER, PLAYER_KILLED_PLAYER, and SUICIDE go to gaydar
            return "gaydar"

    def to_dict(self) -> dict:
        """Convert event to dictionary for database storage."""
        return {
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat(),
            "player_name": self.player_name,
            "player_guild": self.player_guild,
            "npc_name": self.npc_name,
            "zone_name": self.zone_name,
            "killer_name": self.killer_name,
            "killer_guild": self.killer_guild,
            "line_hash": self.line_hash,
            "raw_line": self.raw_line,
        }
