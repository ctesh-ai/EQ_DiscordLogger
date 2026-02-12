"""Checkpoint manager for tracking log file reading position."""

import json
import logging
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional
import hashlib

logger = logging.getLogger(__name__)


@dataclass
class CheckpointState:
    """State for a single log file checkpoint."""
    file_path: str
    position: int
    last_line_hash: str
    file_size: int
    last_updated: str  # ISO timestamp

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CheckpointState":
        """Create from dictionary."""
        return cls(
            file_path=data["file_path"],
            position=data["position"],
            last_line_hash=data["last_line_hash"],
            file_size=data["file_size"],
            last_updated=data["last_updated"],
        )


class CheckpointManager:
    """
    Manages checkpoint state for log file reading.

    Persists file reading position to disk for crash recovery.
    Uses file offset + line hash for deduplication after restart.
    """

    def __init__(self, checkpoint_file: Path):
        """
        Initialize the checkpoint manager.

        Args:
            checkpoint_file: Path to the checkpoint JSON file
        """
        self.checkpoint_file = Path(checkpoint_file)
        self._state: dict[str, CheckpointState] = {}
        self._dirty = False
        self._load()

    def _load(self) -> None:
        """Load checkpoint state from disk."""
        if not self.checkpoint_file.exists():
            logger.info(f"No checkpoint file found at {self.checkpoint_file}, starting fresh")
            return

        try:
            with open(self.checkpoint_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            for key, state_data in data.items():
                self._state[key] = CheckpointState.from_dict(state_data)

            logger.info(f"Loaded checkpoint for {len(self._state)} file(s)")
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Failed to load checkpoint file, starting fresh: {e}")
            self._state = {}

    def save(self) -> None:
        """Persist checkpoint state to disk."""
        if not self._dirty:
            return

        # Ensure directory exists
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)

        try:
            data = {key: state.to_dict() for key, state in self._state.items()}
            with open(self.checkpoint_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            self._dirty = False
            logger.debug(f"Checkpoint saved to {self.checkpoint_file}")
        except IOError as e:
            logger.error(f"Failed to save checkpoint: {e}")

    def get_position(self, log_path: Path) -> int:
        """
        Get the last known position for a log file.

        Args:
            log_path: Path to the log file

        Returns:
            File position (byte offset) to resume from, or 0 if no checkpoint
        """
        key = str(log_path.resolve())
        if key in self._state:
            return self._state[key].position
        return 0

    def get_state(self, log_path: Path) -> Optional[CheckpointState]:
        """
        Get the full checkpoint state for a log file.

        Args:
            log_path: Path to the log file

        Returns:
            CheckpointState or None if no checkpoint exists
        """
        key = str(log_path.resolve())
        return self._state.get(key)

    def update(self, log_path: Path, position: int, last_line: str, file_size: int) -> None:
        """
        Update checkpoint after processing a line.

        Args:
            log_path: Path to the log file
            position: Current file position (byte offset)
            last_line: Last processed line (for hash verification)
            file_size: Current file size (for rotation detection)
        """
        key = str(log_path.resolve())
        self._state[key] = CheckpointState(
            file_path=key,
            position=position,
            last_line_hash=self.hash_line(last_line),
            file_size=file_size,
            last_updated=datetime.now().isoformat(),
        )
        self._dirty = True

    def clear(self, log_path: Path) -> None:
        """
        Clear checkpoint for a log file (e.g., after rotation detected).

        Args:
            log_path: Path to the log file
        """
        key = str(log_path.resolve())
        if key in self._state:
            del self._state[key]
            self._dirty = True
            logger.info(f"Cleared checkpoint for {log_path}")

    def should_reset(self, log_path: Path, current_size: int) -> bool:
        """
        Check if checkpoint should be reset due to file changes.

        Returns True if:
        - File is smaller than checkpoint position (truncated/rotated)
        - File size decreased significantly

        Args:
            log_path: Path to the log file
            current_size: Current file size in bytes

        Returns:
            True if checkpoint should be reset
        """
        state = self.get_state(log_path)
        if not state:
            return False

        # File is smaller than our position - definitely rotated
        if current_size < state.position:
            logger.info(
                f"File rotation detected: size {current_size} < position {state.position}"
            )
            return True

        # File shrank significantly (not just the same position)
        if current_size < state.file_size * 0.5 and state.file_size > 1000:
            logger.info(
                f"File truncation detected: size {current_size} < {state.file_size * 0.5}"
            )
            return True

        return False

    @staticmethod
    def hash_line(line: str) -> str:
        """
        Generate a hash for a log line.

        Args:
            line: Log line to hash

        Returns:
            16-character hex hash
        """
        return hashlib.md5(line.encode('utf-8')).hexdigest()[:16]
