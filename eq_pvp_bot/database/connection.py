"""SQLite database connection manager."""

import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

logger = logging.getLogger(__name__)

# Schema for the events database
EVENTS_SCHEMA = """
-- Main events table for all PVP events
CREATE TABLE IF NOT EXISTS pvp_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    timestamp DATETIME NOT NULL,
    player_name TEXT NOT NULL,
    player_guild TEXT DEFAULT '',
    zone_name TEXT,
    npc_name TEXT,
    killer_name TEXT,
    killer_guild TEXT,
    line_hash TEXT NOT NULL UNIQUE,
    raw_line TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    discord_posted INTEGER DEFAULT 0
);

-- Indexes for efficient queries
CREATE INDEX IF NOT EXISTS idx_events_timestamp ON pvp_events(timestamp);
CREATE INDEX IF NOT EXISTS idx_events_npc_name ON pvp_events(npc_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_events_type ON pvp_events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_player ON pvp_events(player_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_events_line_hash ON pvp_events(line_hash);

-- NPC kill status tracking for respawn predictions
CREATE TABLE IF NOT EXISTS npc_kill_status (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    npc_name TEXT NOT NULL,
    zone_name TEXT,
    killed_at DATETIME NOT NULL,
    killed_by TEXT NOT NULL,
    killed_by_guild TEXT DEFAULT '',
    event_id INTEGER REFERENCES pvp_events(id),
    marked_repopped INTEGER DEFAULT 0,
    marked_repopped_at DATETIME,
    marked_repopped_by TEXT,
    UNIQUE(npc_name, killed_at)
);

CREATE INDEX IF NOT EXISTS idx_kill_status_npc ON npc_kill_status(npc_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_kill_status_time ON npc_kill_status(killed_at DESC);

-- Respawn alert subscriptions
CREATE TABLE IF NOT EXISTS respawn_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    npc_name TEXT NOT NULL,
    message_id TEXT,
    channel_id TEXT,
    alert_time DATETIME NOT NULL,
    zone_name TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    alerted INTEGER DEFAULT 0,
    alerted_at DATETIME,
    UNIQUE(user_id, npc_name, alert_time)
);

CREATE INDEX IF NOT EXISTS idx_alerts_user ON respawn_alerts(user_id);
CREATE INDEX IF NOT EXISTS idx_alerts_npc ON respawn_alerts(npc_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_alerts_time ON respawn_alerts(alert_time);
CREATE INDEX IF NOT EXISTS idx_alerts_pending ON respawn_alerts(alerted, alert_time);
"""


class DatabaseManager:
    """
    Manages SQLite connections for both databases.

    Handles:
    - events.db: Runtime event storage (read/write)
    - npc_timers.db: Prebuilt NPC spawn data (read-only)
    """

    def __init__(self, events_db_path: Path, npc_timers_db_path: Path):
        """
        Initialize the database manager.

        Args:
            events_db_path: Path to events database (created if missing)
            npc_timers_db_path: Path to NPC timers database (must exist)
        """
        self.events_db_path = Path(events_db_path)
        self.npc_timers_db_path = Path(npc_timers_db_path)

        # Ensure events database exists and has schema
        self._init_events_db()

    def _init_events_db(self) -> None:
        """Initialize the events database with schema."""
        # Ensure directory exists
        self.events_db_path.parent.mkdir(parents=True, exist_ok=True)

        logger.info(f"Initializing events database: {self.events_db_path}")

        with self.events_connection() as conn:
            conn.executescript(EVENTS_SCHEMA)
            conn.commit()

        logger.info("Events database schema initialized")

    @contextmanager
    def events_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """
        Get a connection to the events database.

        Yields:
            sqlite3.Connection with row_factory set to sqlite3.Row
        """
        conn = sqlite3.connect(
            self.events_db_path,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
        )
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def npc_timers_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """
        Get a read-only connection to the NPC timers database.

        Yields:
            sqlite3.Connection with row_factory set to sqlite3.Row

        Raises:
            FileNotFoundError: If NPC timers database doesn't exist
        """
        if not self.npc_timers_db_path.exists():
            raise FileNotFoundError(
                f"NPC timers database not found: {self.npc_timers_db_path}\n"
                f"Please run the import tool to create it."
            )

        # Open as read-only using URI
        conn = sqlite3.connect(
            f"file:{self.npc_timers_db_path}?mode=ro",
            uri=True,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
        )
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def verify_npc_timers_db(self) -> bool:
        """
        Verify that the NPC timers database exists and is valid.

        Returns:
            True if database exists and has expected tables
        """
        if not self.npc_timers_db_path.exists():
            return False

        try:
            with self.npc_timers_connection() as conn:
                cursor = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
                tables = {row['name'] for row in cursor.fetchall()}

                # Check for expected tables
                expected = {'npc_types', 'spawn2', 'spawnentry'}
                if not expected.issubset(tables):
                    logger.warning(
                        f"NPC timers DB missing tables. Expected: {expected}, Found: {tables}"
                    )
                    return False

                return True
        except Exception as e:
            logger.error(f"Error verifying NPC timers database: {e}")
            return False
