"""Issue and page-image enumeration from a Veridian catalogue."""

from __future__ import annotations

import html
import re
import urllib.parse
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import partial

from vpi_contracts import Either, Err, Ok, traverse
from vpi_discovery.models import (
    InvalidVeridianIssueDate,
    InvalidVeridianPageCollectionEntry,
    MissingVeridianDocumentOid,
    MissingVeridianPageCollectionMetadata,
    VeridianDiscoveryError,
    VeridianDocumentOidMismatch,
    VeridianIssue,
    VeridianIssuePageError,
    VeridianPage,
)
from vpi_discovery.veridian_client import VeridianClient

_ISSUE_ID_RE = re.compile(r"[?&]d=([A-Za-z0-9]+\d{8})")
_DOCUMENT_OID_RE = re.compile(r"var\s+documentOID\s*=\s*['\"]([^'\"]+)['\"]\s*;")
_PAGE_SIZE_RE = re.compile(
    r"['\"]?(\d+\.\d+)['\"]?\s*:\s*\{\s*['\"]?w['\"]?\s*:\s*(\d+)\s*,"
    r"\s*['\"]?h['\"]?\s*:\s*(\d+)\s*\}"
)


@dataclass(frozen=True)
class VeridianDiscovery:
    """Discover issues using stable client and image-server configuration."""

    client: VeridianClient
    image_server_url: str

    def __post_init__(self) -> None:
        if not self.image_server_url.strip():
            raise ValueError("image_server_url must not be empty")

    def enumerate_issues(
        self,
        title_id: str,
        from_date: date,
        to_date: date,
    ) -> Iterator[Either[VeridianDiscoveryError, VeridianIssue]]:
        """Yield outcomes in source order, fetching issue pages lazily."""
        if not title_id.strip():
            raise ValueError("title_id must not be empty")
        if from_date > to_date:
            raise ValueError("from_date must not be after to_date")

        catalogue_html = self.client.fetch_catalogue_html(title_id)
        issue_ids = dict.fromkeys(
            _ISSUE_ID_RE.findall(html.unescape(catalogue_html))
        )
        for issue_id in issue_ids:
            if not issue_id.startswith(title_id):
                continue
            encoded_date = issue_id[-8:]
            try:
                published_on = date(
                    int(encoded_date[:4]),
                    int(encoded_date[4:6]),
                    int(encoded_date[6:]),
                )
            except ValueError:
                yield Err(InvalidVeridianIssueDate(issue_id, encoded_date))
                continue
            if not from_date <= published_on <= to_date:
                continue

            yield self._fetch_issue_pages(issue_id).map(
                lambda pages: VeridianIssue(issue_id, published_on, pages)
            )

    def _fetch_issue_pages(
        self, issue_id: str
    ) -> Either[VeridianIssuePageError, tuple[VeridianPage, ...]]:
        issue_html = self.client.fetch_issue_html(issue_id)
        document_oid = _DOCUMENT_OID_RE.search(issue_html)
        if document_oid is None:
            return Err(MissingVeridianDocumentOid(issue_id))
        if document_oid.group(1) != issue_id:
            return Err(
                VeridianDocumentOidMismatch(issue_id, document_oid.group(1))
            )

        page_sizes = _PAGE_SIZE_RE.findall(issue_html)
        if not page_sizes:
            return Err(MissingVeridianPageCollectionMetadata(issue_id))

        return traverse(
            page_sizes,
            partial(self._page_from_collection_entry, issue_id),
        )

    def _page_from_collection_entry(
        self,
        issue_id: str,
        collection_entry: tuple[str, str, str],
    ) -> Either[VeridianIssuePageError, VeridianPage]:
        page_oid, width_text, height_text = collection_entry
        try:
            page_number = int(page_oid.rsplit(".", maxsplit=1)[1])
            width = int(width_text)
            height = int(height_text)
        except ValueError:
            return Err(InvalidVeridianPageCollectionEntry(issue_id, page_oid))

        query = {
            "color": "all",
            "ext": "jpg",
            "oid": f"{issue_id}.{page_oid}",
            "key": "",
            "width": str(width),
            "crop": f"0,0,{width},{height}",
        }
        return Ok(
            VeridianPage(
                page_id=f"{page_number:03d}",
                url=_url_with_query_params(self.image_server_url, query),
                width=width,
                height=height,
            )
        )


def _url_with_query_params(base_url: str, query_params: dict[str, str]) -> str:
    parts = urllib.parse.urlsplit(base_url)
    existing_query_params = urllib.parse.parse_qsl(
        parts.query, keep_blank_values=True
    )
    existing_query_params.extend(query_params.items())
    parts = parts._replace(
        path=parts.path.rstrip("/"),
        query=urllib.parse.urlencode(existing_query_params),
    )
    return urllib.parse.urlunsplit(parts)
