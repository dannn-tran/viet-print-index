from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import BinaryIO

from vpi_discovery import InvalidVeridianIssueDate
from document_helper.common.models import VeridianSource
from document_helper.http import HttpStatusError
from document_helper.templates.download_veridian import (
    VeridianDownloadTemplate,
    run_download_veridian,
)
from document_helper.transfers.download import AssetDownloadFailure


class _FakeVeridianClient:
    def __init__(self, catalogue_html: str, issue_html: str) -> None:
        self.catalogue_html = catalogue_html
        self.issue_html = issue_html
        self.catalogue_title_ids: list[str] = []
        self.issue_ids: list[str] = []

    def fetch_catalogue_html(self, title_id: str) -> str:
        self.catalogue_title_ids.append(title_id)
        return self.catalogue_html

    def fetch_issue_html(self, issue_id: str) -> str:
        self.issue_ids.append(issue_id)
        return self.issue_html


class _FakeAssetDownloadClient:
    def __init__(self, downloads: dict[str, bytes | Exception]) -> None:
        self.downloads = downloads

    def fetch_to(self, url: str, output: BinaryIO) -> int:
        response = self.downloads[url]
        if isinstance(response, Exception):
            raise response
        output.write(response)
        return len(response)


class VeridianDownloadTests(unittest.TestCase):
    def test_invalid_catalogue_record_is_returned__then_valid_issue_downloads(
        self,
    ) -> None:
        issue_url = (
            "https://example.test/images?color=all&ext=jpg&oid=WNyf19510101.1.1&"
            "key=&width=100&crop=0%2C0%2C100%2C200"
        )
        veridian_client = _FakeVeridianClient(
            '<a href="?d=WNyf19511301">bad date</a>'
            '<a href="?d=WNyf19510101">issue</a>',
            "var documentOID = 'WNyf19510101'; "
            "var pageImageSizes = { '1.1':{'w':100,'h':200} };",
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
                veridian_client=veridian_client,
                download_client=_FakeAssetDownloadClient({issue_url: b"page"}),
            )

        self.assertEqual(
            result.discovery_errors,
            (InvalidVeridianIssueDate("WNyf19511301", "19511301"),),
        )
        self.assertEqual(len(result.issues), 1)

    def test_veridian_pages_are_downloaded__then_preserves_issue_and_page_metadata(
        self,
    ) -> None:
        first_url = (
            "https://example.test/images?color=all&ext=jpg&oid=WNyf19510101.1.1&"
            "key=&width=100&crop=0%2C0%2C100%2C200"
        )
        second_url = (
            "https://example.test/images?color=all&ext=jpg&oid=WNyf19510101.1.2&"
            "key=&width=300&crop=0%2C0%2C300%2C400"
        )
        veridian_client = _FakeVeridianClient(
            '<a href="?d=WNyf19510101">issue</a>',
            "var documentOID = 'WNyf19510101'; var pageImageSizes = "
            "{ '1.1':{'w':100,'h':200}, '1.2':{'w':300,'h':400} };",
        )
        download_client = _FakeAssetDownloadClient(
            {first_url: b"page one", second_url: b"page two"}
        )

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
                veridian_client=veridian_client,
                download_client=download_client,
            )

            relative_path = Path("cuu-quoc/issues/WNyf19510101/pages/001.jpg")
            self.assertEqual(b"page one", (destination / relative_path).read_bytes())
            self.assertEqual(relative_path, result.issues[0].pages[0].relative_path)

        issue = result.issues[0].issue
        page = issue.pages[0]
        self.assertEqual(["WNyf"], veridian_client.catalogue_title_ids)
        self.assertEqual(["WNyf19510101"], veridian_client.issue_ids)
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
        download_client = _FakeAssetDownloadClient(
            {
                first_url: HttpStatusError(first_url, 404),
                second_url: b"page two",
            }
        )
        veridian_client = _FakeVeridianClient(
            '<a href="?d=WNyf19510101">issue</a>',
            "var documentOID = 'WNyf19510101'; var pageImageSizes = "
            "{ '1.1':{'w':100,'h':200}, '1.2':{'w':300,'h':400} };",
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
                veridian_client=veridian_client,
                download_client=download_client,
            )

        self.assertEqual("WNyf19510101", result.issues[0].issue.issue_id)
        self.assertIsInstance(result.issues[0].pages[0].outcome, AssetDownloadFailure)
        self.assertEqual("001", result.issues[0].issue.pages[0].page_id)


if __name__ == "__main__":
    unittest.main()
