"""Veridian-specific HTTP requests over the shared HTTP capability."""

from dataclasses import dataclass
from typing import Protocol

from vpi_discovery.http import HttpClient

_CATALOGUE_ENCODING = "latin-1"


class VeridianClient(Protocol):
    """Source-facing operations used by Veridian discovery."""

    def fetch_catalogue_html(self, title_id: str) -> str: ...

    def fetch_issue_html(self, issue_id: str) -> str: ...


@dataclass(frozen=True)
class HttpVeridianClient:
    """Send Veridian query parameters through a caller-owned HTTP client."""

    base_url: str
    http: HttpClient

    def fetch_catalogue_html(self, title_id: str) -> str:
        return self.http.fetch_text(
            self.base_url,
            encoding=_CATALOGUE_ENCODING,
            query_params={"a": "cl", "cl": "CL1", "sp": title_id, "ai": "1"},
        )

    def fetch_issue_html(self, issue_id: str) -> str:
        return self.http.fetch_text(
            self.base_url,
            encoding=_CATALOGUE_ENCODING,
            query_params={"a": "d", "d": issue_id},
        )
