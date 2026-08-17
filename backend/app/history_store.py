from __future__ import annotations

from .history_store_common import (
    IDEA_ASSET_STATUSES,
    MEMORY_SCOPE_VALUES,
    PROJECT_STATUSES,
    TASK_RECORD_STATUSES,
    HistoryStoreBase,
)
from .history_records_store import HistoryRecordsStoreMixin
from .project_store import ProjectStoreMixin
from .product_memory_store import ProductMemoryStoreMixin


class HistoryStore(
    ProductMemoryStoreMixin,
    HistoryRecordsStoreMixin,
    ProjectStoreMixin,
    HistoryStoreBase,
):
    pass
