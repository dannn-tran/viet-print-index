from __future__ import annotations

from unittest import TestCase

from vpi_discovery import enumerate_web_page_pdfs


class WebPagePdfDiscoveryTest(TestCase):
    def test_page_has_relative_pdf_links__then_returns_unique_absolute_urls(
        self,
    ) -> None:
        http = _FakeHttp(
            """
            <a href="files/issue-1.pdf">one</a>
            <a href="../issue-2.PDF?download=1">two</a>
            <a href="files/issue-1.pdf">duplicate</a>
            <a href="about.html">ignore</a>
            """,
        )

        urls = enumerate_web_page_pdfs(
            "https://example.test/catalog/index.html", http=http
        )

        self.assertEqual(
            urls,
            (
                "https://example.test/catalog/files/issue-1.pdf",
                "https://example.test/issue-2.PDF?download=1",
            ),
        )
        self.assertEqual(
            http.requests,
            [("https://example.test/catalog/index.html", "utf-8")],
        )

    def test_page_url_is_empty__then_rejects_input(self) -> None:
        with self.assertRaisesRegex(ValueError, "page_url must not be empty"):
            enumerate_web_page_pdfs("  ", http=_FakeHttp(""))


class _FakeHttp:
    def __init__(self, response: str) -> None:
        self._response = response
        self.requests: list[tuple[str, str]] = []

    def fetch_text(self, url: str, *, encoding: str, query_params=None) -> str:
        self.requests.append((url, encoding))
        return self._response
