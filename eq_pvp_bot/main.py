#!/usr/bin/env python3
"""
EQ PVP Discord Bot - Main Entry Point

Real-time EverQuest PVP log parser and Discord poster.
"""

import asyncio
import logging
import logging.handlers
import signal
import sys
from pathlib import Path

from .config import Config, ConfigurationError
from .bot import EQPVPBot


def setup_logging(config) -> None:
    """Configure application logging."""
    log_level = getattr(logging, config.level.upper(), logging.INFO)

    # Create logs directory
    log_file = Path(config.file)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_format = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    root_logger.addHandler(console_handler)

    # File handler with rotation
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=config.max_size_mb * 1024 * 1024,
        backupCount=config.backup_count,
        encoding='utf-8'
    )
    file_handler.setLevel(log_level)
    file_format = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_format)
    root_logger.addHandler(file_handler)

    # Reduce noise from discord.py
    logging.getLogger('discord').setLevel(logging.WARNING)
    logging.getLogger('discord.http').setLevel(logging.WARNING)


def find_config() -> Path:
    """Find the configuration file."""
    # Check several locations
    script_dir = Path(__file__).parent.parent
    locations = [
        script_dir / 'config' / 'config.yaml',
        script_dir / 'config.yaml',
        Path('config/config.yaml'),
        Path('config.yaml'),
    ]

    for path in locations:
        if path.exists():
            return path

    # Return default location (will fail with helpful error)
    return script_dir / 'config' / 'config.yaml'


def main() -> int:
    """Main entry point."""
    print("=" * 60)
    print("EQ PVP Discord Bot")
    print("=" * 60)
    print()

    # Find and load configuration
    config_path = find_config()
    print(f"Loading configuration from: {config_path}")

    try:
        config = Config.load(str(config_path))
        config.validate()
    except ConfigurationError as e:
        print(f"\nConfiguration Error:\n{e}")
        print("\nPlease check your configuration file and try again.")
        return 1

    # Setup logging
    setup_logging(config.logging)
    logger = logging.getLogger(__name__)
    logger.info("Configuration loaded successfully")

    # Verify required files
    log_path = config.resolve_path(config.log_watcher.log_file_path)
    npc_db_path = config.resolve_path(config.database.npc_timers_db)

    if not log_path.exists():
        logger.warning(f"Log file not found: {log_path}")
        logger.info("Bot will wait for log file to appear...")

    if not npc_db_path.exists():
        logger.error(f"NPC timers database not found: {npc_db_path}")
        logger.error("Please run the import tool first:")
        logger.error("  python tools/import_npc_timers.py")
        return 1

    # Create and run bot
    logger.info("Starting Discord bot...")
    bot = EQPVPBot(config)

    # Setup signal handlers for graceful shutdown
    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}, shutting down...")
        asyncio.create_task(bot.close())

    # Windows-compatible signal handling
    if sys.platform == 'win32':
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    else:
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, lambda: asyncio.create_task(bot.close()))

    # Run the bot
    try:
        bot.run(config.discord.token, log_handler=None)
    except Exception as e:
        logger.exception(f"Bot crashed: {e}")
        return 1

    logger.info("Bot shutdown complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
