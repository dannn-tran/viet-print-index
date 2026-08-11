"""Source item model and provider contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass

from vie_doc_pipeline.common.assets import AssetKind


@dataclass(frozen=True)
class DiscoveredSourceItem:
    """One source document or native image returned by a provider."""

    kind: AssetKind
    source_url: str
    issue_id: str | None = None
    issue_label: str | None = None
    page_id: str | None = None
    width: int | None = None
    height: int | None = None


class SourceItemProvider(ABC):
    """One source-specific source-item enumerator."""

    @abstractmethod
    def iter_source_items(self) -> Iterator[DiscoveredSourceItem]:
        """Yield this session's source items."""
