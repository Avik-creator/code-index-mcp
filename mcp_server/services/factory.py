"""Request-scoped service factory."""

from mcp_server.services.code_intelligence_service import CodeIntelligenceService
from mcp_server.services.index_task_service import IndexTaskService
from mcp_server.services.project_service import ProjectService
from mcp_server.services.search_service import SearchService
from mcp_server.services.system_service import SystemService


class ServiceFactory:
    """Construct service objects over a shared runtime indexer."""

    def __init__(
        self, runtime_indexer, task_service: IndexTaskService, concurrency_stats
    ):
        self.runtime_indexer = runtime_indexer
        self.task_service = task_service
        self.concurrency_stats = concurrency_stats

    def project(self) -> ProjectService:
        """Create project service."""
        return ProjectService(self.runtime_indexer, self.task_service)

    def search(self) -> SearchService:
        """Create search service."""
        return SearchService(self.runtime_indexer)

    def code_intelligence(self) -> CodeIntelligenceService:
        """Create code intelligence service."""
        return CodeIntelligenceService(self.runtime_indexer)

    def system(self) -> SystemService:
        """Create system service."""
        return SystemService(self.runtime_indexer, self.concurrency_stats)
