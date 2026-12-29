from datetime import date
from itertools import islice
import unittest
from unittest.mock import patch

from vpi_jobs.common.config import (
    GcsTarget,
    PipelineConfig,
    PublicationConfig,
    UrlSequencePdfSource,
    VeridianSource,
)
from vpi_jobs.images.config import ExplodeParams
from vpi_jobs.http import HttpClientFactory, _encode_url
from vpi_jobs.ocr.config import OcrConfig
from vpi_jobs.sources.config import HttpRequestConfig
from vpi_jobs.sources.factory import SourceItemProviderFactory


class SourceAdapterTest(unittest.TestCase):
    def test_http_factory_reuses_one_client_and_closes_it_at_run_end(self) -> None:
        http = _FakeHttpClient()
        policy = HttpRequestConfig()

        with patch("vpi_jobs.http.HttpClient", return_value=http) as open_http, \
             patch("vpi_jobs.http._create_transport") as open_transport:
            with HttpClientFactory(policy) as http_client_factory:
                self.assertIs(http_client_factory.get_client(), http_client_factory.get_client())

        open_http.assert_called_once()
        open_transport.assert_called_once_with(policy.max_concurrent_requests)
        self.assertTrue(http.closed)
        with self.assertRaises(RuntimeError):
            http_client_factory.get_client()

    def test_percent_encodes_unicode_path_and_query(self) -> None:
        url = "https://example.test/tư-liệu/Đời mới.pdf?q=văn nghệ&n=1"

        self.assertEqual(
            _encode_url(url),
            "https://example.test/t%C6%B0-li%E1%BB%87u/%C4%90%E1%BB%9Di%20m%E1%BB%9Bi.pdf?q=v%C4%83n%20ngh%E1%BB%87&n=1",
        )

    def test_preserves_existing_percent_escapes(self) -> None:
        self.assertEqual(
            _encode_url("https://example.test/Ngay%20Nay.pdf?q=%C4%91ời"),
            "https://example.test/Ngay%20Nay.pdf?q=%C4%91%E1%BB%9Di",
        )

    def test_sequence_source_includes_explicit_combined_issues(self) -> None:
        config = UrlSequencePdfSource(
            base_url="https://example.test/issues",
            pattern="{:03d}.pdf",
            issue_range=(1, 2),
            extra_urls=("https://example.test/issues/001-002.pdf",),
        )

        pipeline_config = PipelineConfig(
            publication=PublicationConfig("pub", "Publication"),
            target=GcsTarget("project", "bucket", "pub/pdf", "pub/images", "pub/ocr"),
            source=config,
            explode=ExplodeParams(),
            ocr=OcrConfig(),
        )

        with HttpClientFactory(pipeline_config.http_requests) as http_client_factory:
            source_item_provider = SourceItemProviderFactory(
                pipeline_config.source, http_client_factory
            ).create()
            urls = [item.source_url for item in source_item_provider.iter_source_items()]

        self.assertEqual(urls, [
            "https://example.test/issues/001.pdf",
            "https://example.test/issues/002.pdf",
            "https://example.test/issues/001-002.pdf",
        ])

    def test_factory_opens_and_closes_http_only_for_network_discovery(self) -> None:
        config = PipelineConfig(
            publication=PublicationConfig("pub", "Publication"),
            target=GcsTarget("project", "bucket", "pub/pdf", "pub/images", "pub/ocr"),
            source=VeridianSource(
                "https://example.test/catalogue",
                "https://example.test/images",
                "WNyf",
                date(1951, 1, 1),
                date(1951, 1, 31),
            ),
            explode=ExplodeParams(),
            ocr=OcrConfig(),
        )
        http = _FakeHttpClient(
            {
                (
                    "https://example.test/catalogue",
                    (("a", "cl"), ("cl", "CL1"), ("sp", "WNyf"), ("ai", "1")),
                ): '<a href="?a=d&amp;d=WNyf19510101">1</a>',
                (
                    "https://example.test/catalogue",
                    (("a", "d"), ("d", "WNyf19510101")),
                ): (
                    "var documentOID = 'WNyf19510101'; "
                    "var pageImageSizes = { '1.1':{'w':10,'h':20} };"
                ),
            }
        )

        with patch("vpi_jobs.http.HttpClient", return_value=http) as open_http, \
             patch("vpi_jobs.http._create_transport") as open_transport:
            with HttpClientFactory(config.http_requests) as http_client_factory:
                source_item_provider = SourceItemProviderFactory(
                    config.source, http_client_factory
                ).create()
                self.assertEqual(len(list(islice(source_item_provider.iter_source_items(), 1))), 1)

        open_http.assert_called_once()
        open_transport.assert_called_once_with(config.http_requests.max_concurrent_requests)
        self.assertTrue(http.closed)


class _FakeHttpClient:
    def __init__(
        self,
        responses_by_request: dict[tuple[str, tuple[tuple[str, str], ...]], str]
        | None = None,
    ) -> None:
        self.closed = False
        self.responses_by_request = responses_by_request or {}
        self.requests: list[tuple[str, str, tuple[tuple[str, str], ...]]] = []

    def fetch_text(
        self, url: str, *, encoding: str, query_params=None
    ) -> str:
        query = tuple((query_params or {}).items())
        self.requests.append((url, encoding, query))
        try:
            return self.responses_by_request[(url, query)]
        except KeyError as error:
            raise AssertionError(
                f"No HTTP response configured for {url!r} and {query!r}"
            ) from error

    def close(self) -> None:
        self.closed = True
