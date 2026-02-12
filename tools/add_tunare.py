"""Add spawn entries for Tunare to the NPC timers database."""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "npc_timers.db"

def add_tunare_spawn():
    """Add spawn entries for Tunare (ID 127002)."""
    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return False

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    try:
        # Verify Tunare exists
        cursor.execute("SELECT id, name FROM npc_types WHERE id = 127002")
        npc = cursor.fetchone()
        if not npc:
            print("Tunare (ID 127002) not found in npc_types!")
            return False

        print(f"Found NPC: ID={npc['id']}, Name={npc['name']}")

        # Check if spawnentry already exists
        cursor.execute("SELECT * FROM spawnentry WHERE npcID = 127002")
        if cursor.fetchone():
            print("Spawnentry already exists for Tunare")
            return False

        # Get the max spawngroupID to create a new unique one
        cursor.execute("SELECT MAX(spawngroupID) as max_sg FROM spawn2")
        max_sg = cursor.fetchone()['max_sg'] or 0
        new_spawngroup_id = max_sg + 1

        # Get the max id from spawn2
        cursor.execute("SELECT MAX(id) as max_id FROM spawn2")
        max_spawn2_id = cursor.fetchone()['max_id'] or 0
        new_spawn2_id = max_spawn2_id + 1

        print(f"\nAdding spawn entries:")
        print(f"  Spawngroup ID: {new_spawngroup_id}")
        print(f"  Spawn2 ID: {new_spawn2_id}")

        # Insert into spawnentry (links NPC to spawngroup)
        cursor.execute(
            "INSERT INTO spawnentry (spawngroupID, npcID, chance) VALUES (?, ?, ?)",
            (new_spawngroup_id, 127002, 100)
        )

        # Insert into spawn2
        # Zone: growthplane (Plane of Growth)
        # Respawn time: 7 days = 604800 seconds
        # Variance: 0 (exact timer)
        cursor.execute(
            """INSERT INTO spawn2 (id, spawngroupID, zone, respawntime, variance, enabled)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (new_spawn2_id, new_spawngroup_id, "growthplane", 604800, 0, 1)
        )

        conn.commit()
        print("\nSpawn entries added successfully!")
        print("  Zone: growthplane (Plane of Growth)")
        print("  Respawn: 7 days (604800 seconds / 168 hours)")

        # Verify the entry
        cursor.execute("""
            SELECT n.id, n.name, s2.zone, s2.respawntime
            FROM npc_types n
            JOIN spawnentry se ON n.id = se.npcID
            JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
            WHERE n.id = 127002
        """)
        row = cursor.fetchone()
        if row:
            print(f"\nVerification:")
            print(f"  ID: {row['id']}")
            print(f"  Name: {row['name']}")
            print(f"  Zone: {row['zone']}")
            print(f"  Respawn: {row['respawntime']} seconds ({row['respawntime'] // 3600} hours / {row['respawntime'] // 86400} days)")

        return True

    except sqlite3.Error as e:
        print(f"Database error: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


if __name__ == "__main__":
    add_tunare_spawn()
