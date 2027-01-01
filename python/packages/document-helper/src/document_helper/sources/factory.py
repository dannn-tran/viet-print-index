"""Factories and implementations for source-item enumeration."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from document_helper.sources.models import DiscoveredSourceItem, SourceItemProvider
from document_helper.common.config import (
    LocalPdfSource,
    SourceConfig,
    UrlListPdfSource,
    UrlSequencePdfSource,
    VeridianSource,
    WebPagePdfSource,
)
from document_helper.http import HttpClient, HttpClientFactory
from vpi_discovery import HttpVeridianClient
from document_helper.sources.pdf import (
    iter_source_items_from_local_directory,
    iter_source_items_from_url_list,
    iter_source_items_from_url_sequence,
    iter_source_items_from_web_page,
)
from document_helper.sources.veridian import iter_source_items_from_veridian

_WEB_PAGE_HTML_ENCODING = "utf-8"


@dataclass(frozen=True)
class UrlSequenceSourceItemProvider(SourceItemProvider):
    source: UrlSequencePdfSource

    def iter_source_items(self) -> Iterator[DiscoveredSourceItem]:
        yield from iter_source_items_from_url_sequence(
            self.source.base_url,
            self.source.pattern,
            self.source.issue_range,
            self.source.extra_urls,
        )


@dataclass(frozen=True)
class UrlListSourceItemProvider(SourceItemProvider):
    source: UrlListPdfSource

    def iter_source_items(self) -> Iterator[DiscoveredSourceItem]:
        yield from iter_source_items_from_url_list(self.source.urls)


@dataclass(frozen=True)
class LocalDirectorySourceItemProvider(SourceItemProvider):
    source: LocalPdfSource

    def iter_source_items(self) -> Iterator[DiscoveredSourceItem]:
        yield from iter_source_items_from_local_directory(self.source.path)


@dataclass(frozen=True)
class VeridianSourceItemProvider(SourceItemProvider):
    source: VeridianSource
    http: HttpClient

    def iter_source_items(self) -> Iterator[DiscoveredSourceItem]:
        client = HttpVeridianClient(self.source.veridian_base_url, self.http)
        yield from iter_source_items_from_veridian(self.source, client)


@dataclass(frozen=True)
class WebPageSourceItemProvider(SourceItemProvider):
    source: WebPagePdfSource
    http: HttpClient

    def iter_source_items(self) -> Iterator[DiscoveredSourceItem]:
        yield from iter_source_items_from_web_page(
            self.source.page_url,
            self.http.fetch_text(self.source.page_url, encoding=_WEB_PAGE_HTML_ENCODING),
        )


class SourceItemProviderFactory:
    """Construct the provider selected by one validated source variant."""

    def __init__(self, source: SourceConfig, http_client_factory: HttpClientFactory) -> None:
        self._source = source
        self._http_client_factory = http_client_factory

    def create(self) -> SourceItemProvider:
        """Create a provider without taking ownership of shared HTTP clients."""
        match self._source:
            case VeridianSource() as source:
                return VeridianSourceItemProvider(source, self._http_client_factory.get_client())
            case WebPagePdfSource() as source:
                return WebPageSourceItemProvider(source, self._http_client_factory.get_client())
            case UrlSequencePdfSource() as source:
                return UrlSequenceSourceItemProvider(source)
            case UrlListPdfSource() as source:
                return UrlListSourceItemProvider(source)
            case LocalPdfSource() as source:
                return LocalDirectorySourceItemProvider(source)
