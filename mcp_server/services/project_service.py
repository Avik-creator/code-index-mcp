"""Project/repository management service."""

import threading
import uuid
from pathlib import Path


class ProjectService:
    """Business logic for repository lifecycle tools."""

    def __init__(self, runtime_indexer, task_service):
        self.indexer = runtime_indexer
        self.task_service = task_service

    def index_repository(self, path: str, name: str | None = None, wait: bool = False):
        """Index a repository, optionally asynchronously."""
        path_obj = Path(path)
        if not path_obj.exists():
            return {"error": f"Path does not exist: {path}"}
        if wait:
            stats = self.indexer.index_repo(path_obj, name)
            return {"status": "completed", "stats": stats}

        task_id = uuid.uuid4().hex
        task_name = name or path_obj.name
        self.task_service.start_task(task_id, str(path_obj), task_name)

        def _run_index_task() -> None:
            try:
                stats = self.indexer.index_repo(path_obj, task_name)
                self.task_service.complete_task(task_id, stats)
            except Exception as exc:  # pylint: disable=broad-except
                self.task_service.fail_task(task_id, str(exc))

        thread = threading.Thread(target=_run_index_task, daemon=True)
        thread.start()
        return {
            "status": "started",
            "task_id": task_id,
            "path": str(path_obj),
            "name": task_name,
        }

    def list_repositories(self):
        """List indexed repositories."""
        return {"repositories": self.indexer.list_repos()}

    def delete_repository(self, repo_id: str):
        """Delete repository data."""
        resolved_repo_id = self.indexer.resolve_repo_id(repo_id)
        if resolved_repo_id is None:
            return {"error": f"Repository not found: {repo_id}"}
        self.indexer.delete_repo(resolved_repo_id)
        return {"deleted": resolved_repo_id}
