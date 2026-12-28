from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import BinaryIO

from vpi_jobs.archive import ArchiveAsset, ArchiveCatalogue
from vpi_jobs.http import HttpStatusError
from vpi_jobs.templates.download_veridian import (
    VeridianDownloadTemplate,
    run_download_veridian,
)
from vpi_jobs.transfers.download import AssetDownloadFailure
from vpi_discovery import VeridianSource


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
        self.text_requests: list[str] = []

    def fetch_text(self, url: str, *, encoding: str) -> str:
        self.text_requests.append(url)
        return next(self._responses)

    def fetch_to(self, url: str, output: BinaryIO) -> int:
        response = self.downloads[url]
        if isinstance(response, Exception):
            raise response
        output.write(response)
        return len(response)


class VeridianArchiveDownloadTests(unittest.TestCase):
    def test_when_asset_has_no_issue_identity__then_catalogues_it_unassociated(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            catalogue_path = Path(temp_dir) / "catalogue.sqlite"
            with ArchiveCatalogue(catalogue_path) as catalogue:
                catalogue.record_discovered_asset(
                    ArchiveAsset(
                        asset_id="source/asset-1",
                        source_url="https://example.test/asset.pdf",
                        relative_path="source/asset-1.pdf",
                        publication_id=None,
                        issue_id=None,
                        page_id=None,
                        width=None,
                        height=None,
                        size_bytes=None,
                    )
                )
                asset = catalogue.get_asset("source/asset-1")

        self.assertIsNone(asset.publication_id)
        self.assertIsNone(asset.issue_id)
        self.assertEqual("source/asset-1.pdf", asset.relative_path)

    def test_when_veridian_pages_are_downloaded__then_catalogues_issue_and_files(self) -> None:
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
            root = Path(temp_dir)
            destination = root / "archive"
            catalogue_path = root / "catalogue.sqlite"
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
                    catalogue_path,
                ),
                client=client,
            )

            relative_path = Path("cuu-quoc/issues/WNyf19510101/pages/001.jpg")
            self.assertEqual(b"page one", (destination / relative_path).read_bytes())
            self.assertEqual(relative_path, result.issues[0].pages[0].relative_path)
            with ArchiveCatalogue(catalogue_path) as catalogue:
                issue = catalogue.get_issue("cuu-quoc", "WNyf19510101")
                asset = catalogue.get_asset("cuu-quoc/WNyf19510101/001")

        self.assertEqual("1951-01-01", issue.published_on)
        self.assertEqual("001", asset.page_id)
        self.assertEqual(100, asset.width)
        self.assertEqual(200, asset.height)
        self.assertEqual("cuu-quoc/issues/WNyf19510101/pages/001.jpg", asset.relative_path)
        self.assertEqual(8, asset.size_bytes)

    def test_when_page_download_fails__then_keeps_discovered_issue_metadata(self) -> None:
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
            root = Path(temp_dir)
            catalogue_path = root / "catalogue.sqlite"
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
                    root / "archive",
                    catalogue_path,
                ),
                client=client,
            )
            with ArchiveCatalogue(catalogue_path) as catalogue:
                issue = catalogue.get_issue("cuu-quoc", "WNyf19510101")
                failed_page = catalogue.get_asset("cuu-quoc/WNyf19510101/001")

        self.assertEqual("1951-01-01", issue.published_on)
        self.assertIsInstance(result.issues[0].pages[0].outcome, AssetDownloadFailure)
        self.assertIsNone(failed_page.size_bytes)


if __name__ == "__main__":
    unittest.main()
