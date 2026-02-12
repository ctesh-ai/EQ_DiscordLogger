"""Repository for PVP event storage and queries."""

import logging
from datetime import datetime, timedelta
from typing import List, Optional
import sqlite3

from .connection import DatabaseManager
from .models import StoredEvent
from ..parsers.pvp_events import PVPEvent, EventType

logger = logging.getLogger(__name__)


class EventsRepository:
    """
    Repository for storing and querying PVP events.

    Handles:
    - Event storage with deduplication
    - NPC kill tracking for respawn predictions
    - Data retention cleanup
    - Query operations for commands
    """

    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize the events repository.

        Args:
            db_manager: Database manager instance
        """
        self.db = db_manager

    def store_event(self, event: PVPEvent) -> Optional[int]:
        """
        Store a PVP event in the database.

        Args:
            event: PVPEvent to store

        Returns:
            Event ID if stored, None if duplicate

        Raises:
            sqlite3.Error: On database errors (except duplicates)
        """
        with self.db.events_connection() as conn:
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO pvp_events (
                        event_type, timestamp, player_name, player_guild,
                        zone_name, npc_name, killer_name, killer_guild,
                        line_hash, raw_line
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.event_type.value,
                        event.timestamp.isoformat(),
                        event.player_name,
                        event.player_guild,
                        event.zone_name,
                        event.npc_name,
                        event.killer_name,
                        event.killer_guild,
                        event.line_hash,
                        event.raw_line,
                    )
                )
                event_id = cursor.lastrowid
                conn.commit()

                # If this is an NPC kill, also track it for respawn
                if event.event_type == EventType.PLAYER_KILLED_NPC and event.npc_name:
                    self._track_npc_kill(conn, event, event_id)

                logger.debug(f"Stored event {event_id}: {event.event_type.value}")
                return event_id

            except sqlite3.IntegrityError:
                # Duplicate event (line_hash already exists)
                logger.debug(f"Duplicate event skipped: {event.line_hash}")
                return None

    def _track_npc_kill(self, conn: sqlite3.Connection, event: PVPEvent, event_id: int) -> None:
        """Track an NPC kill for respawn prediction."""
        try:
            conn.execute(
                """
                INSERT OR REPLACE INTO npc_kill_status (
                    npc_name, zone_name, killed_at, killed_by, killed_by_guild, event_id
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    event.npc_name,
                    event.zone_name,
                    event.timestamp.isoformat(),
                    event.player_name,
                    event.player_guild,
                    event_id,
                )
            )
            conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Failed to track NPC kill: {e}")

    def mark_posted(self, event_id: int) -> None:
        """Mark an event as posted to Discord."""
        with self.db.events_connection() as conn:
            conn.execute(
                "UPDATE pvp_events SET discord_posted = 1 WHERE id = ?",
                (event_id,)
            )
            conn.commit()

    def get_unposted_events(self, limit: int = 100) -> List[StoredEvent]:
        """Get events that haven't been posted to Discord yet."""
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM pvp_events
                WHERE discord_posted = 0
                ORDER BY timestamp ASC
                LIMIT ?
                """,
                (limit,)
            )
            return [StoredEvent.from_row(row) for row in cursor.fetchall()]

    def get_last_npc_kill(self, npc_name: str) -> Optional[dict]:
        """
        Get the most recent kill record for an NPC.

        Args:
            npc_name: NPC name (case-insensitive, handles # prefix and underscores)

        Returns:
            Dict with kill info or None if not found
        """
        with self.db.events_connection() as conn:
            # Normalize the search name
            search_name = npc_name.replace(' ', '_')
            search_name_no_hash = search_name.lstrip('#')
            search_name_with_hash = '#' + search_name_no_hash

            # Search for any variant: with #, without #, with spaces, with underscores
            cursor = conn.execute(
                """
                SELECT npc_name, zone_name, killed_at, killed_by, killed_by_guild,
                       marked_repopped
                FROM npc_kill_status
                WHERE LOWER(REPLACE(npc_name, ' ', '_')) = LOWER(?)
                   OR LOWER(REPLACE(npc_name, ' ', '_')) = LOWER(?)
                   OR LOWER(npc_name) = LOWER(?)
                ORDER BY killed_at DESC
                LIMIT 1
                """,
                (search_name_no_hash, search_name_with_hash, npc_name)
            )
            row = cursor.fetchone()
            if row:
                return {
                    'npc_name': row['npc_name'],
                    'zone_name': row['zone_name'],
                    'killed_at': datetime.fromisoformat(row['killed_at']) if isinstance(row['killed_at'], str) else row['killed_at'],
                    'killed_by': row['killed_by'],
                    'killed_by_guild': row['killed_by_guild'],
                    'marked_repopped': bool(row['marked_repopped']),
                }
            return None

    def get_npc_kills_since(self, since: datetime) -> List[dict]:
        """
        Get all NPC kills since a given time.

        Args:
            since: Datetime to query from

        Returns:
            List of kill records
        """
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                SELECT DISTINCT npc_name, zone_name, killed_at, killed_by, killed_by_guild,
                       marked_repopped
                FROM npc_kill_status
                WHERE killed_at >= ?
                  AND marked_repopped = 0
                ORDER BY killed_at DESC
                """,
                (since.isoformat(),)
            )
            return [
                {
                    'npc_name': row['npc_name'],
                    'zone_name': row['zone_name'],
                    'killed_at': datetime.fromisoformat(row['killed_at']) if isinstance(row['killed_at'], str) else row['killed_at'],
                    'killed_by': row['killed_by'],
                    'killed_by_guild': row['killed_by_guild'],
                    'marked_repopped': bool(row['marked_repopped']),
                }
                for row in cursor.fetchall()
            ]

    def mark_all_repopped(self, marked_by: str = "admin") -> int:
        """
        Mark all NPCs as repopped (for !ResetallTimers).

        Args:
            marked_by: Who issued the reset

        Returns:
            Number of records updated
        """
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                UPDATE npc_kill_status
                SET marked_repopped = 1,
                    marked_repopped_at = ?,
                    marked_repopped_by = ?
                WHERE marked_repopped = 0
                """,
                (datetime.now().isoformat(), marked_by)
            )
            count = cursor.rowcount
            conn.commit()
            logger.info(f"Marked {count} NPC kills as repopped by {marked_by}")
            return count

    def mark_npc_repopped(self, npc_name: str, marked_by: str = "admin") -> bool:
        """
        Mark a specific NPC as repopped.

        Args:
            npc_name: NPC name to mark
            marked_by: Who issued the mark

        Returns:
            True if any record was updated
        """
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                UPDATE npc_kill_status
                SET marked_repopped = 1,
                    marked_repopped_at = ?,
                    marked_repopped_by = ?
                WHERE LOWER(npc_name) = LOWER(?)
                  AND marked_repopped = 0
                """,
                (datetime.now().isoformat(), marked_by, npc_name)
            )
            conn.commit()
            return cursor.rowcount > 0

    def cleanup_old_events(self, retention_days: int) -> int:
        """
        Delete events older than retention period.

        Args:
            retention_days: Number of days to retain

        Returns:
            Number of events deleted
        """
        cutoff = datetime.now() - timedelta(days=retention_days)

        with self.db.events_connection() as conn:
            # Delete old events
            cursor = conn.execute(
                "DELETE FROM pvp_events WHERE timestamp < ?",
                (cutoff.isoformat(),)
            )
            events_deleted = cursor.rowcount

            # Delete old kill status records
            cursor = conn.execute(
                "DELETE FROM npc_kill_status WHERE killed_at < ?",
                (cutoff.isoformat(),)
            )
            kills_deleted = cursor.rowcount

            conn.commit()

            total = events_deleted + kills_deleted
            if total > 0:
                logger.info(
                    f"Cleaned up {events_deleted} events and {kills_deleted} kill records "
                    f"older than {retention_days} days"
                )
            return total

    def get_event_stats(self) -> dict:
        """Get statistics about stored events."""
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN event_type = 'player_killed_npc' THEN 1 ELSE 0 END) as npc_kills,
                    SUM(CASE WHEN event_type = 'npc_killed_player' THEN 1 ELSE 0 END) as deaths_to_npc,
                    SUM(CASE WHEN event_type = 'player_killed_player' THEN 1 ELSE 0 END) as pvp_kills,
                    SUM(CASE WHEN event_type = 'suicide' THEN 1 ELSE 0 END) as suicides,
                    SUM(CASE WHEN discord_posted = 1 THEN 1 ELSE 0 END) as posted
                FROM pvp_events
                """
            )
            row = cursor.fetchone()
            return {
                'total': row['total'],
                'npc_kills': row['npc_kills'],
                'deaths_to_npc': row['deaths_to_npc'],
                'pvp_kills': row['pvp_kills'],
                'suicides': row['suicides'],
                'posted': row['posted'],
            }

    def clear_all_events(self) -> dict:
        """
        Clear all events from the database (for server/channel migration).

        Returns:
            Dict with counts of cleared records
        """
        with self.db.events_connection() as conn:
            # Clear pvp_events
            cursor = conn.execute("DELETE FROM pvp_events")
            events_cleared = cursor.rowcount

            # Clear npc_kill_status
            cursor = conn.execute("DELETE FROM npc_kill_status")
            kills_cleared = cursor.rowcount

            conn.commit()

            logger.info(f"Cleared {events_cleared} events and {kills_cleared} kill records")
            return {
                'events': events_cleared,
                'kills': kills_cleared
            }
