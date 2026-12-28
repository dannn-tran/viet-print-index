"""Immutable Veridian source configuration and discovery result records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class VeridianSource:
    """Endpoints and issue date range required for one Veridian title."""

    veridian_base_url: str
    image_server_url: str
    title_id: str
    from_date: date
    to_date: date

    def __post_init__(self) -> None:
        if not self.veridian_base_url.strip():
            raise ValueError("veridian_base_url must not be empty")
        if not self.image_server_url.strip():
            raise ValueError("image_server_url must not be empty")
        if not self.title_id.strip():
            raise ValueError("title_id must not be empty")
        if self.from_date > self.to_date:
            raise ValueError("from_date must not be after to_date")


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
