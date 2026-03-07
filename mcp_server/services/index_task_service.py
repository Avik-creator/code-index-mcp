"""Index task tracking service."""

import threading
import time
from typing import Any


class IndexTaskService:
    """Manage async indexing task state."""

    def __init__(self):
        self._lock = threading.Lock()
        self._tasks: dict[str, dict[str, Any]] = {}

    def start_task(self, task_id: str, path: str, name: str) -> None:
        """Record a new running task."""
        with self._lock:
            self._tasks[task_id] = {
                "task_id": task_id,
                "status": "running",
                "path": path,
                "name": name,
                "started_at": time.time(),
                "stats": None,
                "error": None,
            }

    def complete_task(self, task_id: str, stats: dict[str, Any]) -> None:
        """Mark a task as completed."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return
            task["status"] = "completed"
            task["stats"] = stats
            task["completed_at"] = time.time()

    def fail_task(self, task_id: str, error: str) -> None:
        """Mark a task as failed."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return
            task["status"] = "failed"
            task["error"] = error
            task["completed_at"] = time.time()

    def get_status(self, task_id: str | None = None) -> dict[str, Any]:
        """Return one task or all tasks."""
        with self._lock:
            if task_id is None:
                return {"tasks": list(self._tasks.values())}
            task = self._tasks.get(task_id)
            if task is None:
                return {"error": f"Task not found: {task_id}"}
            return task
