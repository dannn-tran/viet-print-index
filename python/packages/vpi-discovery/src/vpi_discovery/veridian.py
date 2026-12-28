"""Issue and page-image enumeration from a Veridian catalogue."""

from __future__ import annotations

import html
import logging
import re
import urllib.parse
from dataclasses import dataclass
from datetime import date

from vpi_discovery.http import HttpClient
from vpi_discovery.models import VeridianIssue, VeridianPage, VeridianSource

logger = logging.getLogger(__name__)

_CATALOGUE_ENCODING = "latin-1"
_ISSUE_ID_RE = re.compile(r"[?&]d=([A-Za-z0-9]+\d{8})")
_DOCUMENT_OID_RE = re.compile(r"var\s+documentOID\s*=\s*['\"]([^'\"]+)['\"]\s*;")
_PAGE_SIZE_RE = re.compile(
    r"['\"]?(\d+\.\d+)['\"]?\s*:\s*\{\s*['\"]?w['\"]?\s*:\s*(\d+)\s*,"
    r"\s*['\"]?h['\"]?\s*:\s*(\d+)\s*\}"
)


@dataclass(frozen=True)
class _CatalogueIssue:
    issue_id: str
    published_on: date


def enumerate_veridian_issues(
    source: VeridianSource, *, http: HttpClient
) -> tuple[VeridianIssue, ...]:
    """Enumerate matching issues and their native page-image URLs."""
    veridian_base_url = source.veridian_base_url.rstrip("/")
    catalogue_html = http.fetch_text(
        _url_with_query(
            veridian_base_url, {"a": "cl", "cl": "CL1", "sp": source.title_id, "ai": "1"}
        ),
        encoding=_CATALOGUE_ENCODING,
    )
    issues = _issues_from_catalogue(catalogue_html, source.title_id)
    matching_issues = sorted(
        (
            issue
            for issue in issues
            if source.from_date <= issue.published_on <= source.to_date
        ),
        key=lambda issue: issue.published_on,
    )

    results: list[VeridianIssue] = []
    for issue in matching_issues:
        issue_html = http.fetch_text(
            _url_with_query(veridian_base_url, {"a": "d", "d": issue.issue_id}),
            encoding=_CATALOGUE_ENCODING,
        )
        pages = _pages_from_issue_html(
            issue_html, issue.issue_id, source.image_server_url
        )
        results.append(VeridianIssue(issue.issue_id, issue.published_on, pages))
    return tuple(results)


def _issues_from_catalogue(
    catalogue_html: str, title_id: str
) -> tuple[_CatalogueIssue, ...]:
    issue_ids = dict.fromkeys(_ISSUE_ID_RE.findall(html.unescape(catalogue_html)))
    issues: list[_CatalogueIssue] = []
    for issue_id in issue_ids:
        if not issue_id.startswith(title_id):
            continue
        encoded_date = issue_id[-8:]
        try:
            published_on = date.fromisoformat(
                f"{encoded_date[:4]}-{encoded_date[4:6]}-{encoded_date[6:]}"
            )
        except ValueError:
            logger.warning(
                "Ignoring Veridian issue ID with an invalid encoded date: %s", issue_id
            )
            continue
        issues.append(_CatalogueIssue(issue_id, published_on))
    return tuple(issues)


def _pages_from_issue_html(
    issue_html: str,
    expected_issue_id: str,
    image_server_url: str,
) -> tuple[VeridianPage, ...]:
    document_oid = _DOCUMENT_OID_RE.search(issue_html)
    if document_oid is None:
        raise ValueError(f"Could not find documentOID for {expected_issue_id}")
    if document_oid.group(1) != expected_issue_id:
        raise ValueError(
            f"Viewer documentOID {document_oid.group(1)!r} does not match {expected_issue_id!r}"
        )

    page_sizes = _PAGE_SIZE_RE.findall(issue_html)
    if not page_sizes:
        raise ValueError(f"Could not find pageImageSizes for {expected_issue_id}")

    pages = []
    for page_oid, width_text, height_text in page_sizes:
        page_number = int(page_oid.rsplit(".", maxsplit=1)[1])
        width = int(width_text)
        height = int(height_text)
        pages.append(
            VeridianPage(
                page_id=f"{page_number:03d}",
                url=_page_image_url(
                    image_server_url, expected_issue_id, page_oid, width, height
                ),
                width=width,
                height=height,
            )
        )
    return tuple(pages)


def _page_image_url(
    image_server_url: str,
    issue_id: str,
    page_oid: str,
    width: int,
    height: int,
) -> str:
    query = {
        "color": "all",
        "ext": "jpg",
        "oid": f"{issue_id}.{page_oid}",
        "key": "",
        "width": str(width),
        "crop": f"0,0,{width},{height}",
    }
    return _url_with_query(image_server_url, query)


def _url_with_query(url: str, params: dict[str, str]) -> str:
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    query.extend(params.items())
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))
