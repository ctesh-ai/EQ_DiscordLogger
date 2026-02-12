"""Test Tunare spawn lookup."""

import sys
sys.path.insert(0, str(__file__).rsplit('\\', 2)[0])

from pathlib import Path
from eq_pvp_bot.database.connection import DatabaseManager
from eq_pvp_bot.database.npc_timers_repo import NPCTimersRepository

def test_lookup():
    db = DatabaseManager(
        events_db_path=Path("data/events.db"),
        npc_timers_db_path=Path("data/npc_timers.db")
    )
    repo = NPCTimersRepository(db)

    test_names = ["Tunare", "tunare", "#Tunare", "#tunare", "tunare"]

    print("=== Testing Tunare spawn info lookups ===\n")
    for name in test_names:
        result = repo.get_spawn_info(name)
        if result:
            hours = result.min_respawn_seconds // 3600
            days = result.min_respawn_seconds // 86400
            print(f'  "{name}" -> {result.npc_name} (Zone: {result.zone_short_name}, Respawn: {days} days / {hours} hours)')
        else:
            print(f'  "{name}" -> NOT FOUND')

if __name__ == "__main__":
    test_lookup()
