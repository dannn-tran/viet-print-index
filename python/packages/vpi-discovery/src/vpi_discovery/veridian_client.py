"""Veridian-specific HTTP requests over the shared HTTP capability."""

from dataclasses import dataclass
import urllib.parse
from typing import Protocol

from vpi_discovery.http import HttpClient

_CATALOGUE_ENCODING = "latin-1"


class VeridianClient(Protocol):
    """Source-facing operations used by Veridian discovery."""

    def fetch_catalogue_html(self, title_id: str) -> str: ...

    def fetch_issue_html(self, issue_id: str) -> str: ...


@dataclass(frozen=True)
class HttpVeridianClient:
    """Build Veridian URLs and fetch their HTML through a caller-owned client."""

    base_url: str
    http: HttpClient

    def fetch_catalogue_html(self, title_id: str) -> str:
        url = veridian_url_with_query(
            self.base_url,
            {"a": "cl", "cl": "CL1", "sp": title_id, "ai": "1"},
        )
        return self.http.fetch_text(url, encoding=_CATALOGUE_ENCODING)

    def fetch_issue_html(self, issue_id: str) -> str:
        url = veridian_url_with_query(self.base_url, {"a": "d", "d": issue_id})
        return self.http.fetch_text(url, encoding=_CATALOGUE_ENCODING)


def veridian_url_with_query(base_url: str, params: dict[str, str]) -> str:
    parts = urllib.parse.urlsplit(base_url)
    parts = parts._replace(path=parts.path.rstrip("/"))
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    query.extend(params.items())
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))
