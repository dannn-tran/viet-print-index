"""HTTP capability required by the discovery operations."""

from typing import Protocol


class HttpClient(Protocol):
    """Caller-owned HTTP capability used to fetch and decode source pages."""

    def fetch_text(self, url: str, *, encoding: str) -> str:
        """Fetch one URL and decode its response using the requested encoding."""
        ...
