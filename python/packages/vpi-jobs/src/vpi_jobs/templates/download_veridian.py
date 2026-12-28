"""Download Veridian page images and register their archive metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vpi_discovery import (
    HttpClient as DiscoveryHttpClient,
    VeridianIssue,
    VeridianSource,
    enumerate_veridian_issues,
)
from vpi_jobs.archive import ArchiveAsset, ArchiveCatalogue
from vpi_jobs.transfers.download import (
    AssetDownloadClient,
    DownloadOutcome,
    DownloadedAsset,
    ExistingAsset,
    download_asset,
)

_SAFE_PATH_COMPONENT = re.compile(r"[A-Za-z0-9._-]+\Z")


class VeridianDownloadClient(AssetDownloadClient, Protocol):
    """Caller-owned HTTP capability used for Veridian discovery and pages."""

    def fetch_text(self, url: str, *, encoding: str) -> str:
        """Fetch one Veridian catalogue or issue page."""
        ...


@dataclass(frozen=True)
class VeridianDownloadTemplate:
    publication_id: str
    source: VeridianSource
    destination: Path
    catalogue_path: Path

    def __post_init__(self) -> None:
        _validate_path_component(self.publication_id, "publication_id")


@dataclass(frozen=True)
class VeridianPageDownload:
    issue_id: str
    page_id: str
    relative_path: Path
    outcome: DownloadOutcome


@dataclass(frozen=True)
class VeridianIssueDownload:
    issue: VeridianIssue
    pages: tuple[VeridianPageDownload, ...]


@dataclass(frozen=True)
class VeridianDownloadResult:
    issues: tuple[VeridianIssueDownload, ...]


def run_download_veridian(
    template: VeridianDownloadTemplate,
    *,
    client: VeridianDownloadClient,
) -> VeridianDownloadResult:
    """Discover Veridian issues, archive pages, and catalogue their metadata."""
    discovery_client: DiscoveryHttpClient = client
    issues = enumerate_veridian_issues(template.source, http=discovery_client)
    template.destination.mkdir(parents=True, exist_ok=True)
    staging_directory = template.destination / ".vpi-staging"

    issue_results: list[VeridianIssueDownload] = []
    with ArchiveCatalogue(template.catalogue_path) as catalogue:
        for issue in issues:
            catalogue.record_issue(
                template.publication_id, issue.issue_id, issue.published_on.isoformat()
            )
            page_results: list[VeridianPageDownload] = []
            for page in issue.pages:
                _validate_path_component(issue.issue_id, "issue_id")
                _validate_path_component(page.page_id, "page_id")
                relative_path = (
                    Path(template.publication_id)
                    / "issues"
                    / issue.issue_id
                    / "pages"
                    / f"{page.page_id}.jpg"
                )
                asset_id = f"{template.publication_id}/{issue.issue_id}/{page.page_id}"
                catalogue.record_discovered_asset(
                    ArchiveAsset(
                        asset_id=asset_id,
                        source_url=page.url,
                        relative_path=relative_path.as_posix(),
                        publication_id=template.publication_id,
                        issue_id=issue.issue_id,
                        page_id=page.page_id,
                        width=page.width,
                        height=page.height,
                        size_bytes=None,
                    )
                )

                absolute_path = template.destination / relative_path
                outcome = download_asset(
                    page.url,
                    absolute_path,
                    staging_directory=staging_directory,
                    client=client,
                )
                if isinstance(outcome, DownloadedAsset):
                    catalogue.mark_asset_available(asset_id, outcome.size_bytes)
                elif isinstance(outcome, ExistingAsset):
                    catalogue.mark_asset_available(asset_id, outcome.path.stat().st_size)
                page_results.append(
                    VeridianPageDownload(issue.issue_id, page.page_id, relative_path, outcome)
                )
            issue_results.append(VeridianIssueDownload(issue, tuple(page_results)))

    return VeridianDownloadResult(tuple(issue_results))


def _validate_path_component(value: str, field: str) -> None:
    if value in {".", ".."} or _SAFE_PATH_COMPONENT.fullmatch(value) is None:
        raise ValueError(f"{field} must be a safe path component: {value!r}")
