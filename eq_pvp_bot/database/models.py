"""Database models and data transfer objects."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List


@dataclass
class StoredEvent:
    """A PVP event as stored in the database."""
    id: int
    event_type: str
    timestamp: datetime
    player_name: str
    player_guild: str
    zone_name: Optional[str]
    npc_name: Optional[str]
    killer_name: Optional[str]
    killer_guild: Optional[str]
    line_hash: str
    discord_posted: bool
    created_at: datetime

    @classmethod
    def from_row(cls, row) -> "StoredEvent":
        """Create from database row."""
        return cls(
            id=row['id'],
            event_type=row['event_type'],
            timestamp=datetime.fromisoformat(row['timestamp']) if isinstance(row['timestamp'], str) else row['timestamp'],
            player_name=row['player_name'],
            player_guild=row['player_guild'] or '',
            zone_name=row['zone_name'],
            npc_name=row['npc_name'],
            killer_name=row['killer_name'],
            killer_guild=row['killer_guild'],
            line_hash=row['line_hash'],
            discord_posted=bool(row['discord_posted']),
            created_at=datetime.fromisoformat(row['created_at']) if isinstance(row['created_at'], str) else row['created_at'],
        )


@dataclass
class NPCSpawnInfo:
    """NPC spawn timer information from the EQMacEmu database."""
    npc_id: int
    npc_name: str
    zone_short_name: Optional[str]
    zone_long_name: Optional[str]
    min_respawn_seconds: int  # Shortest respawn time
    max_respawn_seconds: int  # Longest respawn time (including variance)
    spawn_point_count: int    # Number of spawn points for this NPC
    zones: List[str] = field(default_factory=list)  # All zones where NPC spawns

    @classmethod
    def from_row(cls, row) -> "NPCSpawnInfo":
        """Create from database row."""
        return cls(
            npc_id=row['npc_id'],
            npc_name=row['npc_name'],
            zone_short_name=row['zone_short'] if 'zone_short' in row.keys() else None,
            zone_long_name=row['zone_long'] if 'zone_long' in row.keys() else None,
            min_respawn_seconds=row['min_respawn_seconds'] or 0,
            max_respawn_seconds=row['max_respawn_seconds'] or 0,
            spawn_point_count=row['spawn_point_count'] if 'spawn_point_count' in row.keys() else 1,
        )

    @property
    def min_respawn_minutes(self) -> float:
        """Get minimum respawn time in minutes."""
        return self.min_respawn_seconds / 60

    @property
    def max_respawn_minutes(self) -> float:
        """Get maximum respawn time in minutes."""
        return self.max_respawn_seconds / 60

    def format_respawn_window(self) -> str:
        """Format respawn window as human-readable string."""
        min_mins = int(self.min_respawn_minutes)
        max_mins = int(self.max_respawn_minutes)

        if min_mins == max_mins:
            if min_mins >= 60:
                hours = min_mins // 60
                mins = min_mins % 60
                if mins:
                    return f"{hours}h {mins}m"
                return f"{hours}h"
            return f"{min_mins}m"
        else:
            return f"{min_mins}m - {max_mins}m"


@dataclass
class NPCKillRecord:
    """Record of an NPC kill with respawn prediction."""
    npc_name: str
    zone_name: Optional[str]
    killed_by: str
    killed_by_guild: str
    killed_at: datetime
    spawn_info: Optional[NPCSpawnInfo]
    marked_repopped: bool

    @property
    def respawn_min(self) -> Optional[datetime]:
        """Calculate earliest possible respawn time."""
        if not self.spawn_info or self.spawn_info.min_respawn_seconds == 0:
            return None
        from datetime import timedelta
        return self.killed_at + timedelta(seconds=self.spawn_info.min_respawn_seconds)

    @property
    def respawn_max(self) -> Optional[datetime]:
        """Calculate latest possible respawn time."""
        if not self.spawn_info or self.spawn_info.max_respawn_seconds == 0:
            return None
        from datetime import timedelta
        return self.killed_at + timedelta(seconds=self.spawn_info.max_respawn_seconds)

    def get_respawn_status(self) -> str:
        """Get current respawn status (in window, before, after, unknown)."""
        if self.marked_repopped:
            return "repopped"

        if not self.spawn_info:
            return "unknown"

        now = datetime.now()
        respawn_min = self.respawn_min
        respawn_max = self.respawn_max

        if not respawn_min or not respawn_max:
            return "unknown"

        if now < respawn_min:
            return "before_window"
        elif now <= respawn_max:
            return "in_window"
        else:
            return "after_window"
