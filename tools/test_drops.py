"""Test NPC drops lookup."""

import sys
sys.path.insert(0, str(__file__).rsplit('\\', 2)[0])

from pathlib import Path
from eq_pvp_bot.database.connection import DatabaseManager
from eq_pvp_bot.database.npc_timers_repo import NPCTimersRepository

def test_drops():
    db = DatabaseManager(
        events_db_path=Path("data/events.db"),
        npc_timers_db_path=Path("data/npc_timers.db")
    )
    repo = NPCTimersRepository(db)

    test_npcs = ["Lord of Ire", "#Lord_of_Ire", "Tunare", "#Tunare", "Cazic Thule", "a fire beetle"]

    print("=== Testing NPC drops lookup ===\n")
    for npc in test_npcs:
        drops = repo.get_npc_drops(npc, limit=5)
        print(f'"{npc}":')
        if drops:
            for drop in drops:
                print(f"  - {drop['item_name']} ({drop['drop_chance']:.1f}%)")
        else:
            print("  No drops found")
        print()

if __name__ == "__main__":
    test_drops()
