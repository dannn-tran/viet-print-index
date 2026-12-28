"""Veridian catalogue parsing and native-page URL construction.

All deployment-specific endpoints are supplied by ``VeridianSource``. HTML
parsing and URL construction remain separate from the HTTP request boundary so
they are testable without network state.
"""

from __future__ import annotations

import html
import logging
import re
import urllib.parse
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from vpi_jobs.sources.models import DiscoveredSourceItem
from vpi_jobs.common.config import VeridianSource
from vpi_jobs.http import HttpClient

logger = logging.getLogger(__name__)

_ISSUE_RE = re.compile(r"[?&]d=([A-Za-z0-9]+\d{8})")
_DOCUMENT_OID_RE = re.compile(r"var documentOID = '([^']+)'\s*;")
_PAGE_SIZE_RE = re.compile(r"'([0-9]+\.[0-9]+)':\{'w':(\d+),'h':(\d+)\}")
_VERIDIAN_HTML_ENCODING = "latin-1"


@dataclass(frozen=True)
class Issue:
    oid: str
    published_on: date


@dataclass(frozen=True)
class Page:
    issue_oid: str
    page_oid: str
    width: int
    height: int

    @property
    def page_id(self) -> str:
        return f"{int(self.page_oid.split('.')[-1]):03d}"

    @property
    def filename(self) -> str:
        return self.page_id + ".jpg"


def iter_source_items_from_veridian(
    config: VeridianSource,
    http: HttpClient,
) -> Iterator[DiscoveredSourceItem]:
    """Discover native full-page images from a configured Veridian catalogue."""
    veridian_base_url = config.veridian_base_url.rstrip("/")
    catalogue_html = http.fetch_text(
        _veridian_request_url(
            veridian_base_url, a="cl", cl="CL1", sp=config.title_id, ai="1"
        ),
        encoding=_VERIDIAN_HTML_ENCODING,
    )
    issues = sorted(_issues_from_catalogue_html(catalogue_html, config.title_id), key=lambda issue: issue.published_on)
    for issue in issues:
        if not config.from_date <= issue.published_on <= config.to_date:
            continue
        issue_html = http.fetch_text(
            _veridian_request_url(veridian_base_url, a="d", d=issue.oid),
            encoding=_VERIDIAN_HTML_ENCODING,
        )
        for page in _parse_pages(issue_html, issue.oid):
            yield DiscoveredSourceItem(
                kind="image",
                source_url=_page_image_url(config.image_server_url, page),
                issue_id=issue.oid,
                issue_label=f"{issue.published_on.isoformat()}_{issue.oid}",
                page_id=page.page_id,
                width=page.width,
                height=page.height,
            )


def _veridian_request_url(veridian_base_url: str, **query: str) -> str:
    return veridian_base_url + "?" + urllib.parse.urlencode(query)


def _page_image_url(image_server_url: str, page: Page) -> str:
    return image_server_url + "?" + urllib.parse.urlencode({
        "color": "all", "ext": "jpg", "oid": f"{page.issue_oid}.{page.page_oid}", "key": "",
        "width": page.width, "crop": f"0,0,{page.width},{page.height}",
    })


def _parse_pages(issue_html: str, expected_issue_oid: str) -> list[Page]:
    document_oid = _DOCUMENT_OID_RE.search(issue_html)
    if not document_oid:
        raise ValueError(f"Could not find documentOID for {expected_issue_oid}")
    if document_oid.group(1) != expected_issue_oid:
        raise ValueError(f"Viewer documentOID {document_oid.group(1)!r} does not match {expected_issue_oid!r}")
    pages = [Page(expected_issue_oid, page_oid, int(width), int(height)) for page_oid, width, height in _PAGE_SIZE_RE.findall(issue_html)]
    if not pages:
        raise ValueError(f"Could not find pageImageSizes for {expected_issue_oid}")
    return pages


def _issues_from_catalogue_html(catalogue_html: str, title_id: str) -> list[Issue]:
    oids = dict.fromkeys(_ISSUE_RE.findall(html.unescape(catalogue_html)))
    return [
        issue
        for oid in oids
        if (issue := _issue_from_oid(oid, title_id=title_id)) is not None
    ]


def _issue_from_oid(oid: str, *, title_id: str) -> Issue | None:
    """Parse one matching catalogue identifier, or reject an invalid record."""
    if not oid.startswith(title_id):
        return None
    try:
        return Issue(oid, date.fromisoformat(f"{oid[-8:-4]}-{oid[-4:-2]}-{oid[-2:]}"))
    except ValueError:
        logger.warning("Ignoring Veridian issue ID with an invalid encoded date: %s", oid)
        return None
