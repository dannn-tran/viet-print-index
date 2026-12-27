from __future__ import annotations

from contextlib import AbstractContextManager
from unittest import TestCase
from unittest.mock import MagicMock, patch

from vpi_discovery import enumerate_web_page_pdfs


class WebPagePdfDiscoveryTest(TestCase):
    @patch("vpi_discovery._http.urllib.request.urlopen")
    def test_when_page_has_relative_pdf_links__then_returns_unique_absolute_urls(
        self, urlopen: MagicMock
    ) -> None:
        urlopen.return_value = _FakeResponse(
            b"""
            <a href="files/issue-1.pdf">one</a>
            <a href="../issue-2.PDF?download=1">two</a>
            <a href="files/issue-1.pdf">duplicate</a>
            <a href="about.html">ignore</a>
            """
        )

        urls = enumerate_web_page_pdfs("https://example.test/catalog/index.html")

        self.assertEqual(
            urls,
            (
                "https://example.test/catalog/files/issue-1.pdf",
                "https://example.test/issue-2.PDF?download=1",
            ),
        )

    def test_when_page_url_is_empty__then_rejects_input(self) -> None:
        with self.assertRaisesRegex(ValueError, "page_url must not be empty"):
            enumerate_web_page_pdfs("  ")


class _FakeResponse(AbstractContextManager["_FakeResponse"]):
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body
