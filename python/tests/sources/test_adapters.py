from datetime import date
from itertools import islice
import unittest
from unittest.mock import patch

from vie_doc_pipeline.common.config import (
    GcsTarget,
    PipelineConfig,
    PublicationConfig,
    UrlSequencePdfSource,
    VeridianSource,
)
from vie_doc_pipeline.images.config import ExplodeParams
from vie_doc_pipeline.http import HttpClientFactory, _encode_url
from vie_doc_pipeline.ocr.config import OcrConfig
from vie_doc_pipeline.sources.config import HttpRequestConfig
from vie_doc_pipeline.sources.factory import SourceItemProviderFactory


class SourceAdapterTest(unittest.TestCase):
    def test_http_factory_reuses_one_client_and_closes_it_at_run_end(self) -> None:
        http = _FakeHttpClient()
        policy = HttpRequestConfig()

        with patch("vie_doc_pipeline.http.HttpClient", return_value=http) as open_http, \
             patch("vie_doc_pipeline.http._create_transport") as open_transport:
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
        http = _FakeHttpClient()

        with patch("vie_doc_pipeline.http.HttpClient", return_value=http) as open_http, \
             patch("vie_doc_pipeline.http._create_transport") as open_transport:
            with HttpClientFactory(config.http_requests) as http_client_factory:
                source_item_provider = SourceItemProviderFactory(
                    config.source, http_client_factory
                ).create()
                self.assertEqual(len(list(islice(source_item_provider.iter_source_items(), 1))), 1)

        open_http.assert_called_once()
        open_transport.assert_called_once_with(config.http_requests.max_concurrent_requests)
        self.assertTrue(http.closed)


class _FakeHttpClient:
    def __init__(self) -> None:
        self.closed = False

    def fetch_text(self, url: str, *, encoding: str) -> str:
        if "cl=CL1" in url:
            return '<a href="?a=d&amp;d=WNyf19510101">1</a>'
        return "var documentOID = 'WNyf19510101'; var pageImageSizes = { '1.1':{'w':10,'h':20} };"

    def close(self) -> None:
        self.closed = True
