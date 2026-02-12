"""Regex patterns for parsing EverQuest PVP log lines."""

import re
from typing import Pattern

# Timestamp pattern: [Day Mon DD HH:MM:SS YYYY]
# Example: [Mon Sep 29 20:00:25 2025]
TIMESTAMP_PATTERN = r'\[(\w{3} \w{3} \s?\d{1,2} \d{2}:\d{2}:\d{2} \d{4})\]'

# Event Type 1: Player killed NPC
# Example: [Mon Sep 29 20:30:41 2025] [PVP] Forsworn of <Rise of Zek> has killed The Statue of Rallos Zek in Kael Drakkel!
PLAYER_KILLED_NPC: Pattern = re.compile(
    TIMESTAMP_PATTERN + r' \[PVP\] (\w+) of <([^>]*)> has killed (.+) in (.+)!$'
)

# Event Type 2: NPC killed Player
# Example: [Mon Sep 29 20:00:25 2025] [PVP] Quitis of <Mayhem> has died to Wuoshi in combat!
NPC_KILLED_PLAYER: Pattern = re.compile(
    TIMESTAMP_PATTERN + r' \[PVP\] (\w+) of <([^>]*)> has died to (.+) in combat!$'
)

# Event Type 3: Player killed Player
# Example: [Mon Sep 29 20:41:18 2025] [PVP] Gitzo of <Haven> has been killed in combat by Sars of <Rise of Zek>!
PLAYER_KILLED_PLAYER: Pattern = re.compile(
    TIMESTAMP_PATTERN + r' \[PVP\] (\w+) of <([^>]*)> has been killed in combat by (\w+) of <([^>]*)>!$'
)

# Event Type 4: Suicide
# Example: [Fri Oct 10 22:00:50 2025] [PVP] Darkstrider of <Hardened Casuals> has unalived themselves!
SUICIDE: Pattern = re.compile(
    TIMESTAMP_PATTERN + r' \[PVP\] (\w+) of <([^>]*)> has unalived themselves!$'
)

# Quick check if line contains [PVP] tag
PVP_TAG_CHECK: Pattern = re.compile(r'\[PVP\]')

# Timestamp format for parsing
TIMESTAMP_FORMAT = "%a %b %d %H:%M:%S %Y"
# Handles single-digit days with leading space: "%a %b  %d %H:%M:%S %Y"
