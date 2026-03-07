"""System/watcher service."""

from pathlib import Path


class SystemService:
    """Business logic for watcher/system configuration."""

    def __init__(self, runtime_indexer, concurrency_stats_fn):
        self.indexer = runtime_indexer
        self.concurrency_stats_fn = concurrency_stats_fn

    def get_file_watcher_status(self):
        """Get watcher/concurrency status."""
        watched_repos = []
        for repo in self.indexer.db.list_repos():
            if repo["repo_id"] in self.indexer._watchers:
                watched_repos.append(
                    {
                        "repo_id": repo["repo_id"],
                        "name": repo["name"],
                        "path": repo["path"],
                    }
                )
        return {
            "watch_enabled": self.indexer.config.watch_enabled,
            "watch_debounce_ms": self.indexer.config.watch_debounce_ms,
            "active_watchers": len(self.indexer._watchers),
            "watched_repositories": watched_repos,
            "concurrency": self.concurrency_stats_fn(),
        }

    def configure_file_watcher(
        self,
        enabled: bool | None = None,
        debounce_ms: int | None = None,
    ):
        """Configure watcher settings."""
        if debounce_ms is not None:
            if debounce_ms <= 0:
                return {"error": "debounce_ms must be > 0"}
            self.indexer.config.watch_debounce_ms = debounce_ms

        if enabled is False:
            self.indexer.config.watch_enabled = False
            self.indexer.shutdown()
        elif enabled is True:
            self.indexer.config.watch_enabled = True
            for repo in self.indexer.db.list_repos():
                repo_path = Path(repo["path"])
                if repo_path.exists():
                    self.indexer._start_watcher(repo["repo_id"], repo_path)

        return self.get_file_watcher_status()
