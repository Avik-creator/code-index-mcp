"""File watcher using Git for change detection."""

import subprocess
import time
from pathlib import Path
from threading import Event, Thread

from indexer.hashing import generate_repo_id


class FileWatcher:
    """Internal file watcher using Git for change detection."""

    def __init__(self, repo_path: Path, indexer, debounce_ms: int = 500):
        self.repo_path = repo_path
        self.indexer = indexer
        self.debounce_ms = debounce_ms / 1000.0
        self._stop_event = Event()
        self._last_hash = self._get_git_hash()
        self._thread: Thread | None = None

    def start(self):
        """Start watching for file changes."""
        self._stop_event.clear()
        self._thread = Thread(target=self._watch_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop watching for changes."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _watch_loop(self):
        """Main watching loop."""
        while not self._stop_event.is_set():
            time.sleep(self.debounce_ms)

            current_hash = self._get_git_hash()
            if current_hash == self._last_hash:
                continue

            try:
                result = subprocess.run(
                    ["git", "status", "--porcelain"],
                    cwd=self.repo_path,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )

                for line in result.stdout.strip().split("\n"):
                    if not line:
                        continue

                    status = line[:2]
                    file_path = line[3:].strip()

                    if "D" in status:
                        self._handle_deletion(file_path)
                    elif status.strip():
                        self._handle_modification(file_path)

            except Exception as e:
                print(f"Error watching {self.repo_path}: {e}")

            self._last_hash = current_hash

    def _get_git_hash(self) -> str:
        """Get current Git HEAD hash."""
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result.stdout.strip()
        except Exception:
            return ""

    def _handle_deletion(self, file_path: str):
        """Handle file deletion."""
        try:
            repo_id = generate_repo_id(self.repo_path)
            self.indexer.db.delete_file(repo_id, file_path)
            self.indexer.vector_store.delete_by_file(file_path, repo_id)
        except Exception as e:
            print(f"Error handling deletion: {e}")

    def _handle_modification(self, file_path: str):
        """Handle file modification."""
        try:
            self.indexer.index_file(self.repo_path, self.repo_path / file_path)
        except Exception as e:
            print(f"Error handling modification: {e}")
