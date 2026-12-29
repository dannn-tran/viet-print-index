"""HTTP capability required by the discovery operations."""

from collections.abc import Mapping
from typing import Protocol


class HttpClient(Protocol):
    """Caller-owned HTTP capability used to fetch and decode source pages."""

    def fetch_text(
        self,
        url: str,
        *,
        encoding: str,
        query_params: Mapping[str, str] | None = None,
    ) -> str:
        """Fetch and decode one URL, with optional GET query parameters."""
        ...
