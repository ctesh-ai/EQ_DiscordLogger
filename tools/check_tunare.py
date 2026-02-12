"""Check Tunare spawn entries in the NPC timers database."""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "npc_timers.db"

def check_tunare():
    """Check all Tunare-related spawn entries."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Find all Tunare NPCs
    print("=== All Tunare NPCs ===")
    cursor.execute("SELECT id, name FROM npc_types WHERE LOWER(name) LIKE '%tunare%'")
    npcs = cursor.fetchall()
    for npc in npcs:
        print(f"  ID: {npc['id']}, Name: {npc['name']}")

    # Check for #Tunare specifically
    print("\n=== Checking #Tunare (ID 127002) spawn entries ===")
    cursor.execute("""
        SELECT se.spawngroupID, se.npcID, se.chance
        FROM spawnentry se
        WHERE se.npcID = 127002
    """)
    spawn_entries = cursor.fetchall()

    if not spawn_entries:
        print("  No spawnentry records found for #Tunare!")
    else:
        for entry in spawn_entries:
            print(f"  SpawnGroup ID: {entry['spawngroupID']}, Chance: {entry['chance']}")

            # Get spawn2 info for this spawngroup
            cursor.execute("""
                SELECT id, zone, respawntime, variance, enabled
                FROM spawn2
                WHERE spawngroupID = ?
            """, (entry['spawngroupID'],))
            spawn2_rows = cursor.fetchall()

            if not spawn2_rows:
                print(f"    No spawn2 records for spawngroup {entry['spawngroupID']}")
            else:
                for s2 in spawn2_rows:
                    print(f"    Zone: {s2['zone']}, Respawn: {s2['respawntime']}s, "
                          f"Variance: {s2['variance']}, Enabled: {s2['enabled']}")

    # Also check #_Tunare (ID 127001)
    print("\n=== Checking #_Tunare (ID 127001) spawn entries ===")
    cursor.execute("""
        SELECT se.spawngroupID, se.npcID, se.chance
        FROM spawnentry se
        WHERE se.npcID = 127001
    """)
    spawn_entries = cursor.fetchall()

    if not spawn_entries:
        print("  No spawnentry records found for #_Tunare!")
    else:
        for entry in spawn_entries:
            print(f"  SpawnGroup ID: {entry['spawngroupID']}, Chance: {entry['chance']}")

            cursor.execute("""
                SELECT id, zone, respawntime, variance, enabled
                FROM spawn2
                WHERE spawngroupID = ?
            """, (entry['spawngroupID'],))
            spawn2_rows = cursor.fetchall()

            if not spawn2_rows:
                print(f"    No spawn2 records for spawngroup {entry['spawngroupID']}")
            else:
                for s2 in spawn2_rows:
                    print(f"    Zone: {s2['zone']}, Respawn: {s2['respawntime']}s, "
                          f"Variance: {s2['variance']}, Enabled: {s2['enabled']}")

    conn.close()

if __name__ == "__main__":
    check_tunare()
