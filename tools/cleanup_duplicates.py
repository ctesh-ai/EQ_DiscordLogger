"""Clean up duplicate entries in the database."""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "events.db"

def normalize_npc_name(name):
    """Normalize NPC name for comparison."""
    # Remove # prefix, replace spaces with underscores, lowercase
    return name.lstrip('#').replace(' ', '_').lower()

def cleanup_duplicates():
    """Remove duplicate entries from both tables."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    print("=== Checking npc_kill_status ===")
    cursor.execute("""
        SELECT id, npc_name, zone_name, killed_at, killed_by
        FROM npc_kill_status
        WHERE marked_repopped = 0
        ORDER BY killed_at DESC
    """)
    kills = list(cursor.fetchall())
    print(f"Active kill records: {len(kills)}")

    # Group by normalized name
    by_norm_name = {}
    for kill in kills:
        norm = normalize_npc_name(kill['npc_name'])
        if norm not in by_norm_name:
            by_norm_name[norm] = []
        by_norm_name[norm].append(kill)

    # Find duplicates
    duplicates = {k: v for k, v in by_norm_name.items() if len(v) > 1}

    if duplicates:
        print(f"\nFound {len(duplicates)} NPCs with duplicate entries:")
        for norm_name, entries in duplicates.items():
            print(f"  - {norm_name}: {len(entries)} entries")
            for e in entries:
                print(f"      [{e['id']}] {e['npc_name']} - {e['killed_at']}")

        print("\nCleaning up (keeping most recent)...")
        for norm_name, entries in duplicates.items():
            # Keep the most recent (first in list since sorted DESC by killed_at)
            keep_id = entries[0]['id']
            delete_ids = [e['id'] for e in entries[1:]]

            for del_id in delete_ids:
                cursor.execute("DELETE FROM npc_kill_status WHERE id = ?", (del_id,))
                print(f"  Deleted id {del_id}")

        conn.commit()

    # Show final state
    print("\n=== Final state ===")
    cursor.execute("""
        SELECT id, npc_name, zone_name, killed_at, killed_by
        FROM npc_kill_status
        WHERE marked_repopped = 0
        ORDER BY npc_name
    """)
    kills = cursor.fetchall()
    print(f"Active kill records: {len(kills)}")
    for kill in kills:
        print(f"  {kill['npc_name']} - {kill['killed_at']} by {kill['killed_by']}")

    conn.close()
    print("\nDone!")

if __name__ == "__main__":
    cleanup_duplicates()
