"""Configuration loader and validator for EQ PVP Discord Bot."""

import os
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, List

import yaml

logger = logging.getLogger(__name__)


class ConfigurationError(Exception):
    """Raised when configuration is invalid or missing."""
    pass


@dataclass
class DiscordConfig:
    """Discord-related configuration."""
    token: str
    npc_kills_channel_id: int
    gaydar_channel_id: int
    admin_role_ids: List[int] = field(default_factory=list)
    command_prefix: str = "!"


@dataclass
class LogWatcherConfig:
    """Log file watcher configuration."""
    log_file_path: str
    poll_interval: float = 0.5
    max_batch_size: int = 100


@dataclass
class RateLimitConfig:
    """Discord rate limiting configuration."""
    messages_per_window: int = 5
    window_seconds: int = 5
    max_backoff_seconds: int = 60


@dataclass
class DatabaseConfig:
    """Database configuration."""
    events_db: str = "data/events.db"
    npc_timers_db: str = "data/npc_timers.db"
    retention_days: int = 14


@dataclass
class CheckpointConfig:
    """Checkpoint configuration."""
    checkpoint_file: str = "data/checkpoint.json"
    save_interval: int = 5


@dataclass
class TimezoneConfig:
    """Timezone configuration."""
    display_timezone: str = "America/Los_Angeles"
    log_timezone: str = "America/Los_Angeles"


@dataclass
class LoggingConfig:
    """Logging configuration."""
    level: str = "INFO"
    file: str = "logs/bot.log"
    max_size_mb: int = 10
    backup_count: int = 5


@dataclass
class Config:
    """Main configuration container."""
    discord: DiscordConfig
    log_watcher: LogWatcherConfig
    rate_limit: RateLimitConfig = field(default_factory=RateLimitConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    checkpoint: CheckpointConfig = field(default_factory=CheckpointConfig)
    timezone: TimezoneConfig = field(default_factory=TimezoneConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)

    @classmethod
    def load(cls, config_path: str) -> "Config":
        """
        Load configuration from YAML file.

        Args:
            config_path: Path to the YAML configuration file

        Returns:
            Config object

        Raises:
            ConfigurationError: If config file is missing or invalid
        """
        path = Path(config_path)
        if not path.exists():
            raise ConfigurationError(
                f"Configuration file not found: {config_path}\n"
                f"Please copy config/config.template.yaml to {config_path} "
                f"and fill in your settings."
            )

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise ConfigurationError(f"Invalid YAML in config file: {e}")

        if not data:
            raise ConfigurationError("Configuration file is empty")

        return cls._from_dict(data)

    @classmethod
    def _from_dict(cls, data: dict) -> "Config":
        """Create Config from dictionary."""
        # Get Discord token from environment variable if specified
        discord_data = data.get("discord", {})
        token = discord_data.get("token", "")
        if token.startswith("$"):
            env_var = token[1:]
            token = os.environ.get(env_var, "")
            if not token:
                raise ConfigurationError(
                    f"Discord token environment variable '{env_var}' is not set"
                )

        # Parse channel IDs
        channels = discord_data.get("channels", {})

        discord_config = DiscordConfig(
            token=token,
            npc_kills_channel_id=channels.get("npc_kills", 0),
            gaydar_channel_id=channels.get("gaydar", 0),
            admin_role_ids=discord_data.get("admin_role_ids", []),
            command_prefix=discord_data.get("prefix", "!"),
        )

        # Parse log watcher config
        log_watcher_data = data.get("log_watcher", {})
        log_file_path = log_watcher_data.get("log_file_path", "")

        # Expand environment variables in path
        if log_file_path:
            log_file_path = os.path.expandvars(log_file_path)

        log_watcher_config = LogWatcherConfig(
            log_file_path=log_file_path,
            poll_interval=log_watcher_data.get("poll_interval", 0.5),
            max_batch_size=log_watcher_data.get("max_batch_size", 100),
        )

        # Parse rate limit config
        rate_limit_data = data.get("rate_limiting", {})
        rate_limit_config = RateLimitConfig(
            messages_per_window=rate_limit_data.get("messages_per_window", 5),
            window_seconds=rate_limit_data.get("window_seconds", 5),
            max_backoff_seconds=rate_limit_data.get("max_backoff_seconds", 60),
        )

        # Parse database config
        db_data = data.get("database", {})
        database_config = DatabaseConfig(
            events_db=db_data.get("events_db", "data/events.db"),
            npc_timers_db=db_data.get("npc_timers_db", "data/npc_timers.db"),
            retention_days=db_data.get("retention_days", 14),
        )

        # Parse checkpoint config
        checkpoint_data = data.get("checkpoint", {})
        checkpoint_config = CheckpointConfig(
            checkpoint_file=checkpoint_data.get("checkpoint_file", "data/checkpoint.json"),
            save_interval=checkpoint_data.get("save_interval", 5),
        )

        # Parse timezone config
        tz_data = data.get("timezone", {})
        timezone_config = TimezoneConfig(
            display_timezone=tz_data.get("display_timezone", "America/Los_Angeles"),
            log_timezone=tz_data.get("log_timezone", "America/Los_Angeles"),
        )

        # Parse logging config
        logging_data = data.get("logging", {})
        logging_config = LoggingConfig(
            level=logging_data.get("level", "INFO"),
            file=logging_data.get("file", "logs/bot.log"),
            max_size_mb=logging_data.get("max_size_mb", 10),
            backup_count=logging_data.get("backup_count", 5),
        )

        return cls(
            discord=discord_config,
            log_watcher=log_watcher_config,
            rate_limit=rate_limit_config,
            database=database_config,
            checkpoint=checkpoint_config,
            timezone=timezone_config,
            logging=logging_config,
        )

    def validate(self) -> None:
        """
        Validate the configuration.

        Raises:
            ConfigurationError: If any required settings are missing or invalid
        """
        errors = []

        # Discord validation
        if not self.discord.token:
            errors.append("Discord token is required")
        if not self.discord.npc_kills_channel_id:
            errors.append("discord.channels.npc_kills channel ID is required")
        if not self.discord.gaydar_channel_id:
            errors.append("discord.channels.gaydar channel ID is required")

        # Log watcher validation
        if not self.log_watcher.log_file_path:
            errors.append("log_watcher.log_file_path is required")

        # Rate limit validation
        if self.rate_limit.messages_per_window < 1:
            errors.append("rate_limiting.messages_per_window must be at least 1")
        if self.rate_limit.window_seconds < 1:
            errors.append("rate_limiting.window_seconds must be at least 1")

        # Database validation
        if self.database.retention_days < 1:
            errors.append("database.retention_days must be at least 1")

        if errors:
            raise ConfigurationError(
                "Configuration validation failed:\n" +
                "\n".join(f"  - {e}" for e in errors)
            )

    def get_base_dir(self) -> Path:
        """Get the base directory for relative paths."""
        return Path(__file__).parent.parent

    def resolve_path(self, relative_path: str) -> Path:
        """Resolve a relative path to absolute using base directory."""
        path = Path(relative_path)
        if path.is_absolute():
            return path
        return self.get_base_dir() / path
