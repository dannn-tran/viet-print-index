"""Domain values shared by configuration and workflow boundaries."""

from dataclasses import dataclass
from datetime import date
from typing import Literal, TypeAlias


@dataclass(frozen=True)
class PublicationConfig:
    id: str
    name: str


@dataclass(frozen=True)
class GcsTarget:
    """Google Cloud Storage target for durable source, image, and OCR objects."""

    project: str
    bucket: str
    pdf_prefix: str
    images_prefix: str
    ocr_output_prefix: str
    type: Literal["gcs"] = "gcs"


@dataclass(frozen=True)
class LocalTarget:
    """Filesystem target using paths relative to one local root directory."""

    root: str = "."
    pdf_prefix: str = "pdf"
    images_prefix: str = "images"
    ocr_output_prefix: str = "ocr"
    type: Literal["local"] = "local"


TargetStorage: TypeAlias = GcsTarget | LocalTarget


@dataclass(frozen=True)
class VeridianSource:
    veridian_base_url: str
    image_server_url: str
    title_id: str
    from_date: date
    to_date: date


@dataclass(frozen=True)
class WebPagePdfSource:
    page_url: str


@dataclass(frozen=True)
class UrlSequencePdfSource:
    base_url: str
    pattern: str
    issue_range: tuple[int, int]
    extra_urls: tuple[str, ...] = ()


@dataclass(frozen=True)
class UrlListPdfSource:
    urls: tuple[str, ...]


@dataclass(frozen=True)
class LocalPdfSource:
    path: str


SourceConfig: TypeAlias = (
    VeridianSource | WebPagePdfSource | UrlSequencePdfSource | UrlListPdfSource | LocalPdfSource
)
