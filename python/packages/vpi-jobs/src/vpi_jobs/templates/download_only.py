"""Download-only job template for web pages that list PDF assets."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vpi_discovery import HttpClient as DiscoveryHttpClient
from vpi_discovery import enumerate_web_page_pdfs
from vpi_jobs.transfers.download import (
    AssetDownloadClient,
    DownloadOutcome,
    download_assets,
)


class DownloadOnlyClient(AssetDownloadClient, Protocol):
    """Caller-owned HTTP client used by both discovery and download."""

    def fetch_text(self, url: str, *, encoding: str) -> str:
        """Fetch and decode one source index page."""
        ...


@dataclass(frozen=True)
class DownloadOnlyJobTemplate:
    source_page_url: str
    destination: Path

    def __post_init__(self) -> None:
        if not self.source_page_url.strip():
            raise ValueError("source_page_url must not be empty")


@dataclass(frozen=True)
class DownloadOnlyJobResult:
    source_page_url: str
    asset_urls: tuple[str, ...]
    outcomes: tuple[DownloadOutcome, ...]


def run_download_only(
    template: DownloadOnlyJobTemplate,
    *,
    client: DownloadOnlyClient,
) -> DownloadOnlyJobResult:
    """Enumerate one web page's PDF links and download them locally."""
    discovery_client: DiscoveryHttpClient = client
    asset_urls = enumerate_web_page_pdfs(template.source_page_url, http=discovery_client)
    outcomes = download_assets(asset_urls, template.destination, client=client)
    return DownloadOnlyJobResult(template.source_page_url, asset_urls, outcomes)
