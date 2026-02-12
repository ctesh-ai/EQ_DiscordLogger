"""Check if loot tables exist in the NPC timers database."""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "npc_timers.db"

def check_tables():
    """Check what tables exist in the database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get all tables
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [row['name'] for row in cursor.fetchall()]

    print("=== Tables in npc_timers.db ===")
    for table in tables:
        cursor.execute(f"SELECT COUNT(*) as count FROM {table}")
        count = cursor.fetchone()['count']
        print(f"  {table}: {count} rows")

    # Check for loot-related tables
    loot_tables = ['loottable', 'loottable_entries', 'lootdrop', 'lootdrop_entries', 'items']
    print("\n=== Loot table status ===")
    for table in loot_tables:
        if table in tables:
            print(f"  {table}: EXISTS")
        else:
            print(f"  {table}: MISSING")

    # If npc_types exists, check if it has loottable_id column
    if 'npc_types' in tables:
        cursor.execute("PRAGMA table_info(npc_types)")
        columns = [row['name'] for row in cursor.fetchall()]
        print(f"\n=== npc_types columns ===")
        for col in columns:
            print(f"  {col}")

        if 'loottable_id' in columns:
            print("\n  loottable_id column exists!")
        else:
            print("\n  loottable_id column NOT found")

    conn.close()

if __name__ == "__main__":
    check_tables()
