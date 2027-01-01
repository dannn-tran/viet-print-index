"""Download Veridian page images and retain their source metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from vpi_contracts import Err, Ok
from vpi_discovery import (
    VeridianDiscovery,
    VeridianDiscoveryError,
    VeridianIssue,
    VeridianClient,
)
from document_helper.common.models import VeridianSource
from document_helper.transfers.download import (
    AssetDownloadClient,
    DownloadOutcome,
    download_asset,
)

_SAFE_PATH_COMPONENT = re.compile(r"[A-Za-z0-9._-]+\Z")


@dataclass(frozen=True)
class VeridianDownloadTemplate:
    publication_id: str
    source: VeridianSource
    destination: Path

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
    discovery_errors: tuple[VeridianDiscoveryError, ...]


def run_download_veridian(
    template: VeridianDownloadTemplate,
    *,
    veridian_client: VeridianClient,
    download_client: AssetDownloadClient,
) -> VeridianDownloadResult:
    """Discover Veridian issues and download their page images locally."""
    template.destination.mkdir(parents=True, exist_ok=True)
    staging_directory = template.destination / ".vpi-staging"

    issue_results: list[VeridianIssueDownload] = []
    discovery_errors: list[VeridianDiscoveryError] = []
    discovery = VeridianDiscovery(veridian_client, template.source.image_server_url)
    for result in discovery.enumerate_issues(
        template.source.title_id,
        template.source.from_date,
        template.source.to_date,
    ):
        match result:
            case Err(error):
                discovery_errors.append(error)
                continue
            case Ok(issue):
                pass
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
            absolute_path = template.destination / relative_path
            outcome = download_asset(
                page.url,
                absolute_path,
                staging_directory=staging_directory,
                client=download_client,
            )
            page_results.append(
                VeridianPageDownload(
                    issue.issue_id, page.page_id, relative_path, outcome
                )
            )
        issue_results.append(VeridianIssueDownload(issue, tuple(page_results)))

    return VeridianDownloadResult(tuple(issue_results), tuple(discovery_errors))


def _validate_path_component(value: str, field: str) -> None:
    if value in {".", ".."} or _SAFE_PATH_COMPONENT.fullmatch(value) is None:
        raise ValueError(f"{field} must be a safe path component: {value!r}")
