#!/usr/bin/env python3
"""
Import NPC spawn timer data from EQMacEmu SQL dumps into SQLite.

This script downloads the latest database dump from the EQMacEmu/Server
repository and creates a local SQLite database for NPC spawn timer lookups.

Usage:
    python import_npc_timers.py [--output OUTPUT_PATH] [--sql-file SQL_FILE]

Options:
    --output    Path to output SQLite database (default: ../data/npc_timers.db)
    --sql-file  Path to combined SQL dump file (if already downloaded)

If --sql-file is not provided, the script will download the latest dump from GitHub.
"""

import argparse
import io
import logging
import os
import re
import sqlite3
import sys
import zipfile
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple
from urllib.request import urlopen, Request
from urllib.error import URLError

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

# EQMacEmu repository info
GITHUB_REPO = "EQMacEmu/Server"
DATABASE_FULL_PATH = "utils/sql/database_full"

# Tables we need to import (order matters for foreign key references)
REQUIRED_TABLES = ['npc_types', 'spawngroup', 'spawnentry', 'spawn2']
OPTIONAL_TABLES = ['zone', 'loottable', 'loottable_entries', 'lootdrop', 'lootdrop_entries', 'items']

# Schema for our SQLite database
SCHEMA = """
-- NPC types table (stores NPC definitions)
CREATE TABLE IF NOT EXISTS npc_types (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    loottable_id INTEGER DEFAULT 0
);

-- Spawn groups
CREATE TABLE IF NOT EXISTS spawngroup (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    spawn_limit INTEGER DEFAULT 0
);

-- Spawn entries (links NPCs to spawn groups)
CREATE TABLE IF NOT EXISTS spawnentry (
    spawngroupID INTEGER NOT NULL,
    npcID INTEGER NOT NULL,
    chance INTEGER DEFAULT 100,
    PRIMARY KEY (spawngroupID, npcID)
);

-- Spawn points with respawn timers
CREATE TABLE IF NOT EXISTS spawn2 (
    id INTEGER PRIMARY KEY,
    spawngroupID INTEGER NOT NULL,
    zone TEXT NOT NULL,
    x REAL DEFAULT 0,
    y REAL DEFAULT 0,
    z REAL DEFAULT 0,
    respawntime INTEGER DEFAULT 0,
    variance INTEGER DEFAULT 0,
    enabled INTEGER DEFAULT 1
);

-- Zone names (optional)
CREATE TABLE IF NOT EXISTS zone (
    id INTEGER PRIMARY KEY,
    short_name TEXT,
    long_name TEXT
);

-- Loot tables (links NPCs to loot drops)
CREATE TABLE IF NOT EXISTS loottable (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);

-- Loot table entries (links loottable to lootdrop)
CREATE TABLE IF NOT EXISTS loottable_entries (
    loottable_id INTEGER NOT NULL,
    lootdrop_id INTEGER NOT NULL,
    multiplier INTEGER DEFAULT 1,
    probability INTEGER DEFAULT 100,
    PRIMARY KEY (loottable_id, lootdrop_id)
);

-- Loot drops
CREATE TABLE IF NOT EXISTS lootdrop (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);

-- Loot drop entries (links lootdrop to items with drop chances)
CREATE TABLE IF NOT EXISTS lootdrop_entries (
    lootdrop_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    item_charges INTEGER DEFAULT 1,
    equip_item INTEGER DEFAULT 0,
    chance REAL DEFAULT 0,
    multiplier INTEGER DEFAULT 1,
    PRIMARY KEY (lootdrop_id, item_id)
);

-- Items table
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    icon INTEGER DEFAULT 0
);

-- Indexes for fast lookups
CREATE INDEX IF NOT EXISTS idx_npc_name ON npc_types(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_npc_loottable ON npc_types(loottable_id);
CREATE INDEX IF NOT EXISTS idx_spawn_npc ON spawnentry(npcID);
CREATE INDEX IF NOT EXISTS idx_spawn_group ON spawn2(spawngroupID);
CREATE INDEX IF NOT EXISTS idx_spawn_zone ON spawn2(zone);
CREATE INDEX IF NOT EXISTS idx_loottable_entries ON loottable_entries(loottable_id);
CREATE INDEX IF NOT EXISTS idx_lootdrop_entries ON lootdrop_entries(lootdrop_id);
CREATE INDEX IF NOT EXISTS idx_items_name ON items(name COLLATE NOCASE);
"""

# Column mappings for each table - maps source column name to our column index
# This handles the full EQMacEmu schema which has many more columns than we need
TABLE_COLUMN_MAPPINGS = {
    'npc_types': {
        'id': 0,
        'name': 1,
        'loottable_id': 2,
    },
    'spawngroup': {
        'id': 0,
        'name': 1,
        'spawn_limit': 2,
    },
    'spawnentry': {
        'spawngroupID': 0,
        'npcID': 1,
        'chance': 2,
    },
    'spawn2': {
        'id': 0,
        'spawngroupID': 1,
        'zone': 2,
        'x': 3,
        'y': 4,
        'z': 5,
        'respawntime': 6,
        'variance': 7,
        'enabled': 8,
    },
    'zone': {
        'id': 0,
        'short_name': 1,
        'long_name': 2,
    },
    'loottable': {
        'id': 0,
        'name': 1,
    },
    'loottable_entries': {
        'loottable_id': 0,
        'lootdrop_id': 1,
        'multiplier': 2,
        'probability': 3,
    },
    'lootdrop': {
        'id': 0,
        'name': 1,
    },
    'lootdrop_entries': {
        'lootdrop_id': 0,
        'item_id': 1,
        'item_charges': 2,
        'equip_item': 3,
        'chance': 4,
        'multiplier': 5,
    },
    'items': {
        'id': 0,
        'Name': 1,  # Note: EQMacEmu uses 'Name' with capital N
        'icon': 2,
    },
}


def download_latest_dump() -> Optional[bytes]:
    """
    Download the latest database dump from GitHub.

    Returns:
        Bytes of the downloaded archive, or None on failure
    """
    # First, get the list of files in database_full
    api_url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{DATABASE_FULL_PATH}"
    logger.info(f"Checking for latest dump at GitHub...")

    try:
        req = Request(api_url, headers={'User-Agent': 'EQ-PVP-Bot'})
        with urlopen(req, timeout=30) as response:
            import json
            files = json.loads(response.read().decode())

        # Find the latest .zip file
        zip_files = [f for f in files if f['name'].endswith('.zip')]
        if not zip_files:
            logger.error("No zip files found in database_full")
            return None

        # Get the most recent one (usually named alkabor_latest.zip or dated)
        latest = None
        for f in zip_files:
            if 'latest' in f['name'].lower():
                latest = f
                break

        if not latest:
            # Sort by name and take the most recent
            latest = sorted(zip_files, key=lambda x: x['name'])[-1]

        download_url = latest['download_url']
        logger.info(f"Downloading {latest['name']}...")

        req = Request(download_url, headers={'User-Agent': 'EQ-PVP-Bot'})
        with urlopen(req, timeout=300) as response:
            return response.read()

    except URLError as e:
        logger.error(f"Failed to download: {e}")
        return None
    except Exception as e:
        logger.error(f"Error downloading dump: {e}")
        return None


def find_data_sql_in_zip(archive_data: bytes) -> Optional[Tuple[str, bytes]]:
    """
    Find and extract the main data SQL file from the zip archive.

    The EQMacEmu zip structure is:
      alkabor_YYYY-MM-DD-HH_MM/
        alkabor_YYYY-MM-DD-HH_MM.sql  (main combined dump)
        data_tables_YYYY-MM-DD-HH_MM.sql
        drop_system.sql
        etc.

    We want the main combined dump or data_tables file.

    Returns:
        Tuple of (filename, content bytes) or None
    """
    try:
        with zipfile.ZipFile(io.BytesIO(archive_data)) as zf:
            sql_files = [name for name in zf.namelist() if name.endswith('.sql')]

            logger.info(f"Found {len(sql_files)} SQL files in archive")
            for f in sql_files:
                logger.debug(f"  - {f}")

            # Look for the main dump file (usually named alkabor_YYYY-MM-DD.sql)
            # This is the large combined dump with all tables
            candidates = []
            for name in sql_files:
                base = os.path.basename(name)
                # Skip drop/system/login/player/data_tables files
                # We want the main alkabor dump which has everything
                if any(x in base.lower() for x in ['drop', 'system', 'login', 'player', 'data_tables']):
                    continue
                # The main alkabor file is what we want
                if 'alkabor' in base.lower():
                    candidates.insert(0, name)  # Prioritize main dump
                else:
                    candidates.append(name)

            if not candidates:
                logger.error("No suitable SQL dump found in archive")
                return None

            # Use the first candidate (data_tables if found, else main dump)
            target = candidates[0]
            logger.info(f"Using SQL file: {target}")

            content = zf.read(target)
            return (target, content)

    except zipfile.BadZipFile as e:
        logger.error(f"Invalid zip file: {e}")
        return None
    except Exception as e:
        logger.error(f"Error reading zip: {e}")
        return None


def parse_column_names(create_statement: str) -> List[str]:
    """Extract column names from a CREATE TABLE statement."""
    # Find the column definitions between parentheses
    match = re.search(r'\(\s*(.+?)\s*\)\s*(?:ENGINE|;|$)', create_statement, re.DOTALL | re.IGNORECASE)
    if not match:
        return []

    columns_section = match.group(1)
    column_names = []

    # Split by comma, but handle nested parentheses (like ENUM definitions)
    depth = 0
    current = ""
    for char in columns_section:
        if char == '(':
            depth += 1
            current += char
        elif char == ')':
            depth -= 1
            current += char
        elif char == ',' and depth == 0:
            column_names.append(current.strip())
            current = ""
        else:
            current += char
    if current.strip():
        column_names.append(current.strip())

    # Extract just the column name from each definition
    result = []
    for col in column_names:
        # Skip PRIMARY KEY, INDEX, KEY, CONSTRAINT definitions
        if re.match(r'^\s*(PRIMARY|UNIQUE|INDEX|KEY|CONSTRAINT|FOREIGN)\s', col, re.IGNORECASE):
            continue
        # Extract column name (first word, possibly backtick-quoted)
        name_match = re.match(r'`?(\w+)`?', col.strip())
        if name_match:
            result.append(name_match.group(1))

    return result


def parse_insert_values_streaming(sql_content: str, table_name: str,
                                   column_mapping: Dict[str, int],
                                   source_columns: List[str]) -> Generator[tuple, None, None]:
    """
    Parse INSERT statements from SQL content, extracting only needed columns.

    This handles the EQMacEmu format which uses:
    INSERT INTO `table` VALUES (row1), (row2), ...;

    Args:
        sql_content: SQL file content
        table_name: Name of table to extract inserts for
        column_mapping: Maps column name to output tuple index
        source_columns: Ordered list of column names in source INSERT

    Yields:
        Tuples with values in the order specified by column_mapping
    """
    # Build index mapping: source index -> target index
    source_to_target = {}
    for i, col_name in enumerate(source_columns):
        if col_name in column_mapping:
            source_to_target[i] = column_mapping[col_name]

    output_size = len(column_mapping)

    # Match INSERT statements for this table
    # Pattern handles: INSERT INTO `table` VALUES (...), (...);
    pattern = re.compile(
        rf"INSERT\s+INTO\s+`?{table_name}`?\s*(?:\([^)]*\))?\s*VALUES\s*",
        re.IGNORECASE
    )

    for match in pattern.finditer(sql_content):
        start_pos = match.end()
        # Find the end of this INSERT statement
        end_pos = sql_content.find(';', start_pos)
        if end_pos == -1:
            end_pos = len(sql_content)

        values_section = sql_content[start_pos:end_pos]

        # Parse each row: (val1, val2, ...)
        pos = 0
        while pos < len(values_section):
            # Find start of row
            row_start = values_section.find('(', pos)
            if row_start == -1:
                break

            # Find matching closing paren, handling nested parens and strings
            row_end = find_matching_paren(values_section, row_start)
            if row_end == -1:
                break

            row_content = values_section[row_start + 1:row_end]
            pos = row_end + 1

            try:
                all_values = parse_values_list(row_content)

                # Extract only the columns we need
                output = [None] * output_size
                for src_idx, tgt_idx in source_to_target.items():
                    if src_idx < len(all_values):
                        output[tgt_idx] = all_values[src_idx]

                yield tuple(output)
            except Exception as e:
                logger.debug(f"Failed to parse row: {e}")
                continue


def find_matching_paren(s: str, start: int) -> int:
    """Find the matching closing parenthesis, handling strings and escapes."""
    depth = 0
    in_string = False
    escape_next = False

    for i in range(start, len(s)):
        char = s[i]

        if escape_next:
            escape_next = False
            continue

        if char == '\\':
            escape_next = True
            continue

        if char == "'" and not in_string:
            in_string = True
            continue

        if char == "'" and in_string:
            # Check for escaped quote ''
            if i + 1 < len(s) and s[i + 1] == "'":
                escape_next = True
                continue
            in_string = False
            continue

        if in_string:
            continue

        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth == 0:
                return i

    return -1


def parse_values_list(values_str: str) -> list:
    """Parse comma-separated SQL values."""
    values = []
    current = ""
    in_string = False
    escape_next = False
    paren_depth = 0

    for char in values_str:
        if escape_next:
            current += char
            escape_next = False
            continue

        if char == '\\':
            escape_next = True
            continue

        if char == "'" and not in_string:
            in_string = True
            current += char
            continue

        if char == "'" and in_string:
            current += char
            in_string = False
            continue

        if char == '(' and not in_string:
            paren_depth += 1
            current += char
            continue

        if char == ')' and not in_string:
            paren_depth -= 1
            current += char
            continue

        if char == ',' and not in_string and paren_depth == 0:
            values.append(parse_single_value(current.strip()))
            current = ""
            continue

        current += char

    if current.strip():
        values.append(parse_single_value(current.strip()))

    return values


def parse_single_value(val: str):
    """Parse a single SQL value."""
    val = val.strip()

    if val.upper() == 'NULL':
        return None

    if val.startswith("'") and val.endswith("'"):
        # String value - unescape
        inner = val[1:-1]
        return inner.replace("''", "'").replace("\\'", "'")

    # Try numeric
    try:
        if '.' in val:
            return float(val)
        return int(val)
    except ValueError:
        return val


def find_table_columns(sql_content: str, table_name: str) -> List[str]:
    """
    Find the column order for a table from its CREATE TABLE statement.
    """
    # Match CREATE TABLE statement
    pattern = re.compile(
        rf"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?{table_name}`?\s*\((.+?)\)\s*(?:ENGINE|;)",
        re.IGNORECASE | re.DOTALL
    )

    match = pattern.search(sql_content)
    if not match:
        logger.debug(f"No CREATE TABLE found for {table_name}")
        return []

    return parse_column_names(f"({match.group(1)})")


def import_table_from_dump(conn: sqlite3.Connection, sql_content: str,
                           table_name: str, column_mapping: Dict[str, int]) -> int:
    """
    Import a table from combined SQL dump.

    Args:
        conn: SQLite connection
        sql_content: Full SQL dump content
        table_name: Table to import
        column_mapping: Maps source column names to output tuple positions

    Returns:
        Number of rows imported
    """
    logger.info(f"Importing {table_name}...")

    # Find column order from CREATE TABLE
    source_columns = find_table_columns(sql_content, table_name)
    if not source_columns:
        # Fallback: try to infer from INSERT statement with column names
        # Some dumps use INSERT INTO table (col1, col2, ...) VALUES ...
        insert_match = re.search(
            rf"INSERT\s+INTO\s+`?{table_name}`?\s*\(([^)]+)\)\s*VALUES",
            sql_content, re.IGNORECASE
        )
        if insert_match:
            cols_str = insert_match.group(1)
            source_columns = [c.strip().strip('`') for c in cols_str.split(',')]
        else:
            logger.warning(f"Could not find column definitions for {table_name}")
            return 0

    logger.debug(f"  Found {len(source_columns)} columns: {source_columns[:5]}...")

    count = 0
    cursor = conn.cursor()
    output_size = len(column_mapping)
    placeholders = ','.join(['?' for _ in range(output_size)])

    batch = []
    batch_size = 1000

    for values in parse_insert_values_streaming(sql_content, table_name,
                                                 column_mapping, source_columns):
        batch.append(values)
        if len(batch) >= batch_size:
            try:
                cursor.executemany(
                    f"INSERT OR REPLACE INTO {table_name} VALUES ({placeholders})",
                    batch
                )
                count += len(batch)
            except sqlite3.Error as e:
                logger.debug(f"Batch insert error: {e}")
                # Try one by one
                for v in batch:
                    try:
                        cursor.execute(
                            f"INSERT OR REPLACE INTO {table_name} VALUES ({placeholders})",
                            v
                        )
                        count += 1
                    except sqlite3.Error:
                        pass
            batch = []

    # Insert remaining
    if batch:
        try:
            cursor.executemany(
                f"INSERT OR REPLACE INTO {table_name} VALUES ({placeholders})",
                batch
            )
            count += len(batch)
        except sqlite3.Error as e:
            logger.debug(f"Final batch insert error: {e}")
            for v in batch:
                try:
                    cursor.execute(
                        f"INSERT OR REPLACE INTO {table_name} VALUES ({placeholders})",
                        v
                    )
                    count += 1
                except sqlite3.Error:
                    pass

    conn.commit()
    logger.info(f"  Imported {count} rows into {table_name}")
    return count


def main():
    parser = argparse.ArgumentParser(
        description="Import EQMacEmu NPC spawn data into SQLite"
    )
    parser.add_argument(
        '--output', '-o',
        default='../data/npc_timers.db',
        help='Output SQLite database path'
    )
    parser.add_argument(
        '--sql-file', '-s',
        help='Path to combined SQL dump file (skip download)'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Verbose output'
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Resolve output path
    script_dir = Path(__file__).parent
    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = script_dir / output_path
    output_path = output_path.resolve()

    # Ensure output directory exists
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Get SQL content
    if args.sql_file:
        sql_file = Path(args.sql_file)
        if not sql_file.exists():
            logger.error(f"SQL file not found: {sql_file}")
            sys.exit(1)
        logger.info(f"Reading SQL from: {sql_file}")
        with open(sql_file, 'r', encoding='utf-8', errors='replace') as f:
            sql_content = f.read()
    else:
        # Download and extract
        logger.info("Downloading latest EQMacEmu database dump...")
        archive_data = download_latest_dump()
        if not archive_data:
            logger.error("Failed to download database dump")
            sys.exit(1)

        result = find_data_sql_in_zip(archive_data)
        if not result:
            logger.error("Failed to find SQL data in archive")
            sys.exit(1)

        filename, content_bytes = result
        sql_content = content_bytes.decode('utf-8', errors='replace')
        logger.info(f"Loaded {len(sql_content) / 1024 / 1024:.1f} MB of SQL data")

    # Create database
    logger.info(f"Creating database: {output_path}")

    # Remove existing database
    if output_path.exists():
        output_path.unlink()

    conn = sqlite3.connect(output_path)

    # Create schema
    conn.executescript(SCHEMA)

    # Import tables
    total_rows = 0
    all_tables = REQUIRED_TABLES + OPTIONAL_TABLES

    for table in all_tables:
        if table in TABLE_COLUMN_MAPPINGS:
            count = import_table_from_dump(
                conn, sql_content, table, TABLE_COLUMN_MAPPINGS[table]
            )
            if count == 0 and table in REQUIRED_TABLES:
                logger.warning(f"No data imported for required table: {table}")
            total_rows += count

    # Verify import
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM npc_types")
    npc_count = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(DISTINCT n.id)
        FROM npc_types n
        JOIN spawnentry se ON n.id = se.npcID
        JOIN spawn2 s2 ON se.spawngroupID = s2.spawngroupID
        WHERE s2.enabled = 1 AND s2.respawntime > 0
    """)
    npcs_with_timers = cursor.fetchone()[0]

    conn.close()

    logger.info("")
    logger.info("Import complete!")
    logger.info(f"  Total rows imported: {total_rows}")
    logger.info(f"  NPCs in database: {npc_count}")
    logger.info(f"  NPCs with spawn timers: {npcs_with_timers}")
    logger.info(f"  Database saved to: {output_path}")

    if npc_count == 0:
        logger.error("No NPCs were imported! The SQL format may have changed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
