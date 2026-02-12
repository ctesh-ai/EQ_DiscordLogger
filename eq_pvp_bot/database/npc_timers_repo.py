"""Repository for NPC spawn timer queries."""

import logging
from typing import Optional, List

from .connection import DatabaseManager
from .models import NPCSpawnInfo

logger = logging.getLogger(__name__)


class NPCTimersRepository:
    """
    Repository for querying NPC spawn timer data.

    Uses the prebuilt npc_timers.db database imported from EQMacEmu SQL dumps.
    All queries are read-only.
    """

    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize the NPC timers repository.

        Args:
            db_manager: Database manager instance
        """
        self.db = db_manager

    def get_spawn_info(self, npc_name: str) -> Optional[NPCSpawnInfo]:
        """
        Get spawn timer information for an NPC.

        Searches for the NPC by name (case-insensitive) and returns
        the shortest and longest respawn times across all spawn points.

        Args:
            npc_name: NPC name to search for

        Returns:
            NPCSpawnInfo with min/max respawn times, or None if not found
        """
        try:
            with self.db.npc_timers_connection() as conn:
                # Try exact match first (case-insensitive)
                # Also get the zone(s) where this NPC spawns
                cursor = conn.execute(
                    """
                    SELECT
                        n.id as npc_id,
                        n.name as npc_name,
                        MIN(s2.respawntime) as min_respawn_seconds,
                        MAX(s2.respawntime + s2.variance) as max_respawn_seconds,
                        COUNT(DISTINCT s2.id) as spawn_point_count,
                        GROUP_CONCAT(DISTINCT s2.zone) as zones
                    FROM npc_types n
                    JOIN spawnentry se ON n.id = se.npcID
                    JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
                    WHERE LOWER(n.name) = LOWER(?)
                      AND s2.enabled = 1
                      AND s2.respawntime > 0
                    GROUP BY n.id, n.name
                    """,
                    (npc_name,)
                )
                row = cursor.fetchone()

                if row and row['min_respawn_seconds']:
                    # Get the primary zone (first one if multiple)
                    zones = row['zones'].split(',') if row['zones'] else []
                    primary_zone = zones[0] if zones else None

                    return NPCSpawnInfo(
                        npc_id=row['npc_id'],
                        npc_name=row['npc_name'],
                        zone_short_name=primary_zone,
                        zone_long_name=None,
                        min_respawn_seconds=row['min_respawn_seconds'],
                        max_respawn_seconds=row['max_respawn_seconds'] or row['min_respawn_seconds'],
                        spawn_point_count=row['spawn_point_count'],
                        zones=zones,
                    )

                # Try with underscores replaced (EQ database uses underscores for spaces)
                search_name = npc_name.replace(' ', '_')
                cursor = conn.execute(
                    """
                    SELECT
                        n.id as npc_id,
                        n.name as npc_name,
                        MIN(s2.respawntime) as min_respawn_seconds,
                        MAX(s2.respawntime + s2.variance) as max_respawn_seconds,
                        COUNT(DISTINCT s2.id) as spawn_point_count,
                        GROUP_CONCAT(DISTINCT s2.zone) as zones
                    FROM npc_types n
                    JOIN spawnentry se ON n.id = se.npcID
                    JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
                    WHERE LOWER(n.name) = LOWER(?)
                      AND s2.enabled = 1
                      AND s2.respawntime > 0
                    GROUP BY n.id, n.name
                    """,
                    (search_name,)
                )
                row = cursor.fetchone()

                if row and row['min_respawn_seconds']:
                    zones = row['zones'].split(',') if row['zones'] else []
                    primary_zone = zones[0] if zones else None

                    return NPCSpawnInfo(
                        npc_id=row['npc_id'],
                        npc_name=row['npc_name'],
                        zone_short_name=primary_zone,
                        zone_long_name=None,
                        min_respawn_seconds=row['min_respawn_seconds'],
                        max_respawn_seconds=row['max_respawn_seconds'] or row['min_respawn_seconds'],
                        spawn_point_count=row['spawn_point_count'],
                        zones=zones,
                    )

                # Try with # prefix (EQ raid mobs often have # prefix)
                search_name_hash = '#' + search_name
                cursor = conn.execute(
                    """
                    SELECT
                        n.id as npc_id,
                        n.name as npc_name,
                        MIN(s2.respawntime) as min_respawn_seconds,
                        MAX(s2.respawntime + s2.variance) as max_respawn_seconds,
                        COUNT(DISTINCT s2.id) as spawn_point_count,
                        GROUP_CONCAT(DISTINCT s2.zone) as zones
                    FROM npc_types n
                    JOIN spawnentry se ON n.id = se.npcID
                    JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
                    WHERE LOWER(n.name) = LOWER(?)
                      AND s2.enabled = 1
                      AND s2.respawntime > 0
                    GROUP BY n.id, n.name
                    """,
                    (search_name_hash,)
                )
                row = cursor.fetchone()

                if row and row['min_respawn_seconds']:
                    zones = row['zones'].split(',') if row['zones'] else []
                    primary_zone = zones[0] if zones else None

                    return NPCSpawnInfo(
                        npc_id=row['npc_id'],
                        npc_name=row['npc_name'],
                        zone_short_name=primary_zone,
                        zone_long_name=None,
                        min_respawn_seconds=row['min_respawn_seconds'],
                        max_respawn_seconds=row['max_respawn_seconds'] or row['min_respawn_seconds'],
                        spawn_point_count=row['spawn_point_count'],
                        zones=zones,
                    )

                return None

        except FileNotFoundError:
            logger.error("NPC timers database not found")
            return None
        except Exception as e:
            logger.error(f"Error querying NPC spawn info: {e}")
            return None

    def search_npcs(self, search_term: str, limit: int = 10) -> List[str]:
        """
        Search for NPC names matching a term.

        Args:
            search_term: Partial NPC name to search for
            limit: Maximum results to return

        Returns:
            List of matching NPC names
        """
        try:
            with self.db.npc_timers_connection() as conn:
                # Search with LIKE, handling both spaces and underscores
                search_pattern = f"%{search_term}%"
                cursor = conn.execute(
                    """
                    SELECT DISTINCT n.name
                    FROM npc_types n
                    JOIN spawnentry se ON n.id = se.npcID
                    JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
                    WHERE (LOWER(n.name) LIKE LOWER(?)
                           OR LOWER(REPLACE(n.name, '_', ' ')) LIKE LOWER(?))
                      AND s2.enabled = 1
                      AND s2.respawntime > 0
                    ORDER BY n.name
                    LIMIT ?
                    """,
                    (search_pattern, search_pattern, limit)
                )
                return [row['name'] for row in cursor.fetchall()]

        except Exception as e:
            logger.error(f"Error searching NPCs: {e}")
            return []

    def get_spawn_info_with_zone(self, npc_name: str, zone: Optional[str] = None) -> List[NPCSpawnInfo]:
        """
        Get spawn info for an NPC, optionally filtered by zone.

        Returns all spawn points for the NPC, which may have different timers.

        Args:
            npc_name: NPC name to search for
            zone: Optional zone short name to filter by

        Returns:
            List of NPCSpawnInfo for each spawn point
        """
        try:
            with self.db.npc_timers_connection() as conn:
                if zone:
                    cursor = conn.execute(
                        """
                        SELECT
                            n.id as npc_id,
                            n.name as npc_name,
                            s2.zone as zone_short,
                            s2.respawntime as min_respawn_seconds,
                            s2.respawntime + s2.variance as max_respawn_seconds,
                            1 as spawn_point_count
                        FROM npc_types n
                        JOIN spawnentry se ON n.id = se.npcID
                        JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
                        WHERE LOWER(n.name) = LOWER(?)
                          AND LOWER(s2.zone) = LOWER(?)
                          AND s2.enabled = 1
                          AND s2.respawntime > 0
                        """,
                        (npc_name, zone)
                    )
                else:
                    cursor = conn.execute(
                        """
                        SELECT
                            n.id as npc_id,
                            n.name as npc_name,
                            s2.zone as zone_short,
                            s2.respawntime as min_respawn_seconds,
                            s2.respawntime + s2.variance as max_respawn_seconds,
                            1 as spawn_point_count
                        FROM npc_types n
                        JOIN spawnentry se ON n.id = se.npcID
                        JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
                        WHERE LOWER(n.name) = LOWER(?)
                          AND s2.enabled = 1
                          AND s2.respawntime > 0
                        """,
                        (npc_name,)
                    )

                results = []
                for row in cursor.fetchall():
                    results.append(NPCSpawnInfo(
                        npc_id=row['npc_id'],
                        npc_name=row['npc_name'],
                        zone_short_name=row['zone_short'],
                        zone_long_name=None,
                        min_respawn_seconds=row['min_respawn_seconds'],
                        max_respawn_seconds=row['max_respawn_seconds'],
                        spawn_point_count=1,
                    ))
                return results

        except Exception as e:
            logger.error(f"Error getting spawn info with zone: {e}")
            return []

    def get_npc_drops(self, npc_name: str, limit: int = 10) -> List[dict]:
        """
        Get item drops for an NPC.

        Args:
            npc_name: NPC name to look up
            limit: Maximum number of items to return

        Returns:
            List of dicts with item_name and drop_chance
        """
        try:
            with self.db.npc_timers_connection() as conn:
                # Try different name variants
                search_variants = [
                    npc_name,
                    npc_name.replace(' ', '_'),
                    '#' + npc_name.replace(' ', '_'),
                ]

                for search_name in search_variants:
                    cursor = conn.execute(
                        """
                        SELECT DISTINCT
                            i.name as item_name,
                            lde.chance as drop_chance
                        FROM npc_types n
                        JOIN loottable lt ON n.loottable_id = lt.id
                        JOIN loottable_entries lte ON lt.id = lte.loottable_id
                        JOIN lootdrop ld ON lte.lootdrop_id = ld.id
                        JOIN lootdrop_entries lde ON ld.id = lde.lootdrop_id
                        JOIN items i ON lde.item_id = i.id
                        WHERE LOWER(n.name) = LOWER(?)
                          AND lde.chance > 0
                        ORDER BY lde.chance DESC, i.name
                        LIMIT ?
                        """,
                        (search_name, limit)
                    )
                    rows = cursor.fetchall()
                    if rows:
                        return [
                            {
                                'item_name': row['item_name'],
                                'drop_chance': row['drop_chance'],
                            }
                            for row in rows
                        ]

                return []

        except Exception as e:
            logger.error(f"Error getting NPC drops: {e}")
            return []

    def verify_database(self) -> dict:
        """
        Verify the NPC timers database and return statistics.

        Returns:
            Dict with database statistics or error info
        """
        try:
            with self.db.npc_timers_connection() as conn:
                # Count NPCs
                cursor = conn.execute("SELECT COUNT(*) as count FROM npc_types")
                npc_count = cursor.fetchone()['count']

                # Count spawn entries
                cursor = conn.execute("SELECT COUNT(*) as count FROM spawnentry")
                entry_count = cursor.fetchone()['count']

                # Count spawn2 records
                cursor = conn.execute("SELECT COUNT(*) as count FROM spawn2")
                spawn_count = cursor.fetchone()['count']

                # Count NPCs with valid spawn timers
                cursor = conn.execute(
                    """
                    SELECT COUNT(DISTINCT n.id) as count
                    FROM npc_types n
                    JOIN spawnentry se ON n.id = se.npcID
                    JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
                    WHERE s2.enabled = 1 AND s2.respawntime > 0
                    """
                )
                npcs_with_timers = cursor.fetchone()['count']

                return {
                    'status': 'ok',
                    'npc_count': npc_count,
                    'spawnentry_count': entry_count,
                    'spawn2_count': spawn_count,
                    'npcs_with_timers': npcs_with_timers,
                }

        except FileNotFoundError:
            return {'status': 'error', 'message': 'Database file not found'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}
