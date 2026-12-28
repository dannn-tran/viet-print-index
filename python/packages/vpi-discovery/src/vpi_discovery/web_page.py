"""PDF URL enumeration from one web index page."""

from __future__ import annotations

import urllib.parse
from html.parser import HTMLParser

from vpi_discovery.http import HttpClient

_HTML_ENCODING = "utf-8"


class _PdfLinkParser(HTMLParser):
    def __init__(self, page_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self._page_url = page_url
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        for name, value in attrs:
            if name.lower() != "href" or not value:
                continue
            url = urllib.parse.urljoin(self._page_url, value)
            if urllib.parse.urlsplit(url).path.lower().endswith(".pdf"):
                self.urls.append(url)


def enumerate_web_page_pdfs(page_url: str, *, http: HttpClient) -> tuple[str, ...]:
    """Fetch one index page and return its distinct PDF links in page order."""
    if not page_url.strip():
        raise ValueError("page_url must not be empty")

    page_html = http.fetch_text(page_url, encoding=_HTML_ENCODING)
    parser = _PdfLinkParser(page_url)
    parser.feed(page_html)
    parser.close()
    return tuple(dict.fromkeys(parser.urls))
