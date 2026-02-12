"""Async log file watcher with rotation detection."""

import asyncio
import logging
import os
from pathlib import Path
from typing import Callable, Awaitable, Optional

from .checkpoint import CheckpointManager

logger = logging.getLogger(__name__)


class LogWatcher:
    """
    Async file tailer for EverQuest log files.

    Features:
    - Real-time tailing of log files
    - File rotation detection (truncation, new file)
    - Resume from checkpoint position
    - Configurable polling interval
    """

    def __init__(
        self,
        log_path: Path,
        callback: Callable[[str], Awaitable[None]],
        checkpoint_manager: CheckpointManager,
        poll_interval: float = 0.5,
        max_batch_size: int = 100,
    ):
        """
        Initialize the log watcher.

        Args:
            log_path: Path to the log file to watch
            callback: Async callback function called for each new line
            checkpoint_manager: Checkpoint manager for persistence
            poll_interval: How often to check for new content (seconds)
            max_batch_size: Max lines to process per poll cycle
        """
        self.log_path = Path(log_path)
        self.callback = callback
        self.checkpoint = checkpoint_manager
        self.poll_interval = poll_interval
        self.max_batch_size = max_batch_size

        self._running = False
        self._file_handle: Optional[object] = None
        self._position = 0
        self._lines_processed = 0
        self._last_line = ""

    async def start(self) -> None:
        """Start watching the log file."""
        self._running = True
        logger.info(f"Starting log watcher for {self.log_path}")

        # Wait for file to exist if it doesn't
        while self._running and not self.log_path.exists():
            logger.warning(f"Log file not found, waiting: {self.log_path}")
            await asyncio.sleep(5)

        if not self._running:
            return

        # Get starting position from checkpoint
        self._position = self.checkpoint.get_position(self.log_path)
        logger.info(f"Resuming from position {self._position}")

        # Start the main tail loop
        await self._tail_loop()

    async def stop(self) -> None:
        """Stop watching and save checkpoint."""
        logger.info("Stopping log watcher...")
        self._running = False

        # Save final checkpoint
        if self._last_line:
            file_size = self._get_file_size()
            self.checkpoint.update(
                self.log_path,
                self._position,
                self._last_line,
                file_size
            )
            self.checkpoint.save()

        logger.info(f"Log watcher stopped. Processed {self._lines_processed} lines total.")

    async def _tail_loop(self) -> None:
        """Main tail loop that watches for new content."""
        while self._running:
            try:
                await self._process_new_lines()
            except FileNotFoundError:
                logger.warning(f"Log file disappeared: {self.log_path}")
                self._position = 0
                self.checkpoint.clear(self.log_path)
                await asyncio.sleep(5)
            except PermissionError as e:
                logger.warning(f"Permission denied reading log: {e}")
                await asyncio.sleep(5)
            except Exception as e:
                logger.exception(f"Error in tail loop: {e}")
                await asyncio.sleep(1)

            await asyncio.sleep(self.poll_interval)

    async def _process_new_lines(self) -> None:
        """Read and process any new lines in the log file."""
        if not self.log_path.exists():
            return

        current_size = self._get_file_size()

        # Check for rotation
        if self.checkpoint.should_reset(self.log_path, current_size):
            logger.info("Log rotation detected, resetting to beginning")
            self._position = 0
            self.checkpoint.clear(self.log_path)

        # Nothing new to read
        if current_size <= self._position:
            return

        lines_in_batch = 0

        try:
            with open(self.log_path, 'r', encoding='utf-8', errors='replace') as f:
                # Seek to our position
                f.seek(self._position)

                # Read new lines
                while self._running and lines_in_batch < self.max_batch_size:
                    line = f.readline()
                    if not line:
                        break

                    # Update position
                    self._position = f.tell()
                    lines_in_batch += 1
                    self._lines_processed += 1

                    # Process non-empty lines
                    line = line.rstrip('\n\r')
                    if line:
                        self._last_line = line
                        try:
                            await self.callback(line)
                        except Exception as e:
                            logger.error(f"Callback error for line: {e}")

        except Exception as e:
            logger.error(f"Error reading log file: {e}")
            return

        # Update checkpoint periodically
        if lines_in_batch > 0 and self._last_line:
            self.checkpoint.update(
                self.log_path,
                self._position,
                self._last_line,
                current_size
            )

    def _get_file_size(self) -> int:
        """Get current file size."""
        try:
            return os.path.getsize(self.log_path)
        except OSError:
            return 0

    @property
    def stats(self) -> dict:
        """Return watcher statistics."""
        return {
            "running": self._running,
            "position": self._position,
            "lines_processed": self._lines_processed,
            "log_path": str(self.log_path),
        }
