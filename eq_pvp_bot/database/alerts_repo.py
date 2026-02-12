"""Repository for respawn alert subscriptions."""

import logging
from datetime import datetime
from typing import List, Optional
from dataclasses import dataclass

from .connection import DatabaseManager

logger = logging.getLogger(__name__)


@dataclass
class RespawnAlert:
    """Represents a respawn alert subscription."""
    id: int
    user_id: str
    npc_name: str
    message_id: Optional[str]
    channel_id: Optional[str]
    alert_time: datetime
    zone_name: Optional[str]
    created_at: datetime
    alerted: bool
    alerted_at: Optional[datetime]


class AlertsRepository:
    """Repository for respawn alert subscriptions."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def subscribe(
        self,
        user_id: str,
        npc_name: str,
        alert_time: datetime,
        zone_name: Optional[str] = None,
        message_id: Optional[str] = None,
        channel_id: Optional[str] = None
    ) -> bool:
        """
        Subscribe a user to respawn alerts for an NPC.

        Args:
            user_id: Discord user ID
            npc_name: NPC to get alerts for
            alert_time: When to send the alert
            zone_name: Zone where NPC spawns
            message_id: Discord message ID (for tracking)
            channel_id: Discord channel ID

        Returns:
            True if subscription was created, False if already exists
        """
        with self.db.events_connection() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO respawn_alerts (
                        user_id, npc_name, alert_time, zone_name,
                        message_id, channel_id
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, npc_name, alert_time.isoformat(), zone_name,
                     message_id, channel_id)
                )
                conn.commit()
                logger.info(f"User {user_id} subscribed to alerts for {npc_name}")
                return True
            except Exception as e:
                # Likely duplicate
                logger.debug(f"Subscription already exists or error: {e}")
                return False

    def unsubscribe(self, user_id: str, npc_name: str) -> bool:
        """
        Unsubscribe a user from alerts for an NPC.

        Args:
            user_id: Discord user ID
            npc_name: NPC to stop alerts for

        Returns:
            True if subscription was removed
        """
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                DELETE FROM respawn_alerts
                WHERE user_id = ? AND LOWER(npc_name) = LOWER(?) AND alerted = 0
                """,
                (user_id, npc_name)
            )
            conn.commit()
            return cursor.rowcount > 0

    def get_pending_alerts(self, before_time: Optional[datetime] = None) -> List[RespawnAlert]:
        """
        Get all pending alerts that should be sent.

        Args:
            before_time: Only get alerts scheduled before this time (default: now)

        Returns:
            List of pending alerts
        """
        if before_time is None:
            before_time = datetime.now()

        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                SELECT id, user_id, npc_name, message_id, channel_id,
                       alert_time, zone_name, created_at, alerted, alerted_at
                FROM respawn_alerts
                WHERE alerted = 0 AND alert_time <= ?
                ORDER BY alert_time ASC
                """,
                (before_time.isoformat(),)
            )

            alerts = []
            for row in cursor.fetchall():
                alerts.append(RespawnAlert(
                    id=row['id'],
                    user_id=row['user_id'],
                    npc_name=row['npc_name'],
                    message_id=row['message_id'],
                    channel_id=row['channel_id'],
                    alert_time=datetime.fromisoformat(row['alert_time']) if isinstance(row['alert_time'], str) else row['alert_time'],
                    zone_name=row['zone_name'],
                    created_at=datetime.fromisoformat(row['created_at']) if isinstance(row['created_at'], str) else row['created_at'],
                    alerted=bool(row['alerted']),
                    alerted_at=datetime.fromisoformat(row['alerted_at']) if row['alerted_at'] else None
                ))

            return alerts

    def mark_alerted(self, alert_id: int) -> None:
        """Mark an alert as sent."""
        with self.db.events_connection() as conn:
            conn.execute(
                """
                UPDATE respawn_alerts
                SET alerted = 1, alerted_at = ?
                WHERE id = ?
                """,
                (datetime.now().isoformat(), alert_id)
            )
            conn.commit()

    def get_user_subscriptions(self, user_id: str) -> List[RespawnAlert]:
        """Get all pending subscriptions for a user."""
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                SELECT id, user_id, npc_name, message_id, channel_id,
                       alert_time, zone_name, created_at, alerted, alerted_at
                FROM respawn_alerts
                WHERE user_id = ? AND alerted = 0
                ORDER BY alert_time ASC
                """,
                (user_id,)
            )

            alerts = []
            for row in cursor.fetchall():
                alerts.append(RespawnAlert(
                    id=row['id'],
                    user_id=row['user_id'],
                    npc_name=row['npc_name'],
                    message_id=row['message_id'],
                    channel_id=row['channel_id'],
                    alert_time=datetime.fromisoformat(row['alert_time']) if isinstance(row['alert_time'], str) else row['alert_time'],
                    zone_name=row['zone_name'],
                    created_at=datetime.fromisoformat(row['created_at']) if isinstance(row['created_at'], str) else row['created_at'],
                    alerted=bool(row['alerted']),
                    alerted_at=datetime.fromisoformat(row['alerted_at']) if row['alerted_at'] else None
                ))

            return alerts

    def cleanup_old_alerts(self, days: int = 7) -> int:
        """
        Remove old alerted subscriptions.

        Args:
            days: Remove alerts older than this many days

        Returns:
            Number of alerts removed
        """
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                DELETE FROM respawn_alerts
                WHERE alerted = 1
                  AND alerted_at < datetime('now', ?)
                """,
                (f'-{days} days',)
            )
            conn.commit()
            return cursor.rowcount

    def is_subscribed(self, user_id: str, npc_name: str) -> bool:
        """Check if a user is subscribed to alerts for an NPC."""
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                SELECT 1 FROM respawn_alerts
                WHERE user_id = ? AND LOWER(npc_name) = LOWER(?) AND alerted = 0
                LIMIT 1
                """,
                (user_id, npc_name)
            )
            return cursor.fetchone() is not None

    def clear_all_alerts(self) -> int:
        """
        Clear all pending alerts (used after server quake/reset).

        Returns:
            Number of alerts cleared
        """
        with self.db.events_connection() as conn:
            cursor = conn.execute(
                """
                UPDATE respawn_alerts
                SET alerted = 1, alerted_at = ?
                WHERE alerted = 0
                """,
                (datetime.now().isoformat(),)
            )
            conn.commit()
            count = cursor.rowcount
            if count > 0:
                logger.info(f"Cleared {count} pending alerts (quake triggered)")
            return count
