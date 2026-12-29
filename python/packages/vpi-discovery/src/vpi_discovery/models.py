"""Immutable Veridian source configuration and discovery result records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class VeridianPage:
    """One native page image and dimensions reported by Veridian."""

    page_id: str
    url: str
    width: int
    height: int


@dataclass(frozen=True)
class VeridianIssue:
    """One source issue with its pages grouped together."""

    issue_id: str
    published_on: date
    pages: tuple[VeridianPage, ...]


@dataclass(frozen=True)
class InvalidVeridianIssueDate:
    """A catalogue issue ID whose encoded date is not a calendar date."""

    issue_id: str
    encoded_date: str


@dataclass(frozen=True)
class MissingVeridianDocumentOid:
    """An issue page has no documentOID field."""

    issue_id: str


@dataclass(frozen=True)
class VeridianDocumentOidMismatch:
    """An issue page identifies a different issue than the catalogue entry."""

    expected_issue_id: str
    actual_issue_id: str


@dataclass(frozen=True)
class MissingVeridianPageCollectionMetadata:
    """An issue page has no parseable metadata for enumerating its pages."""

    issue_id: str


@dataclass(frozen=True)
class InvalidVeridianPageCollectionEntry:
    """A page collection entry has numeric values that cannot be parsed."""

    issue_id: str
    page_oid: str


type VeridianIssuePageError = (
    MissingVeridianDocumentOid
    | VeridianDocumentOidMismatch
    | MissingVeridianPageCollectionMetadata
    | InvalidVeridianPageCollectionEntry
)
type VeridianDiscoveryError = InvalidVeridianIssueDate | VeridianIssuePageError
