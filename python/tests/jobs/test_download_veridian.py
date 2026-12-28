from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import BinaryIO

from vpi_discovery import VeridianSource
from vpi_jobs.http import HttpStatusError
from vpi_jobs.templates.download_veridian import (
    VeridianDownloadTemplate,
    run_download_veridian,
)
from vpi_jobs.transfers.download import AssetDownloadFailure


class _FakeVeridianClient:
    def __init__(self, downloads: dict[str, bytes | Exception]) -> None:
        self._responses = iter(
            (
                '<a href="?d=WNyf19510101">issue</a>',
                "var documentOID = 'WNyf19510101'; var pageImageSizes = "
                "{ '1.1':{'w':100,'h':200}, '1.2':{'w':300,'h':400} };",
            )
        )
        self.downloads = downloads

    def fetch_text(self, url: str, *, encoding: str) -> str:
        return next(self._responses)

    def fetch_to(self, url: str, output: BinaryIO) -> int:
        response = self.downloads[url]
        if isinstance(response, Exception):
            raise response
        output.write(response)
        return len(response)


class VeridianDownloadTests(unittest.TestCase):
    def test_veridian_pages_are_downloaded__then_preserves_issue_and_page_metadata(self) -> None:
        first_url = (
            "https://example.test/images?color=all&ext=jpg&oid=WNyf19510101.1.1&"
            "key=&width=100&crop=0%2C0%2C100%2C200"
        )
        second_url = (
            "https://example.test/images?color=all&ext=jpg&oid=WNyf19510101.1.2&"
            "key=&width=300&crop=0%2C0%2C300%2C400"
        )
        client = _FakeVeridianClient({first_url: b"page one", second_url: b"page two"})

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "archive"
            result = run_download_veridian(
                VeridianDownloadTemplate(
                    "cuu-quoc",
                    VeridianSource(
                        "https://example.test/catalogue",
                        "https://example.test/images",
                        "WNyf",
                        date(1951, 1, 1),
                        date(1951, 1, 31),
                    ),
                    destination,
                ),
                client=client,
            )

            relative_path = Path("cuu-quoc/issues/WNyf19510101/pages/001.jpg")
            self.assertEqual(b"page one", (destination / relative_path).read_bytes())
            self.assertEqual(relative_path, result.issues[0].pages[0].relative_path)

        issue = result.issues[0].issue
        page = issue.pages[0]
        self.assertEqual("WNyf19510101", issue.issue_id)
        self.assertEqual(date(1951, 1, 1), issue.published_on)
        self.assertEqual("001", page.page_id)
        self.assertEqual(100, page.width)
        self.assertEqual(200, page.height)

    def test_page_download_fails__then_returns_discovered_metadata(self) -> None:
        first_url = (
            "https://example.test/images?color=all&ext=jpg&oid=WNyf19510101.1.1&"
            "key=&width=100&crop=0%2C0%2C100%2C200"
        )
        second_url = (
            "https://example.test/images?color=all&ext=jpg&oid=WNyf19510101.1.2&"
            "key=&width=300&crop=0%2C0%2C300%2C400"
        )
        client = _FakeVeridianClient(
            {
                first_url: HttpStatusError(first_url, 404),
                second_url: b"page two",
            }
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            result = run_download_veridian(
                VeridianDownloadTemplate(
                    "cuu-quoc",
                    VeridianSource(
                        "https://example.test/catalogue",
                        "https://example.test/images",
                        "WNyf",
                        date(1951, 1, 1),
                        date(1951, 1, 31),
                    ),
                    Path(temp_dir) / "archive",
                ),
                client=client,
            )

        self.assertEqual("WNyf19510101", result.issues[0].issue.issue_id)
        self.assertIsInstance(result.issues[0].pages[0].outcome, AssetDownloadFailure)
        self.assertEqual("001", result.issues[0].issue.pages[0].page_id)


if __name__ == "__main__":
    unittest.main()
