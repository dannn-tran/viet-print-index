from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import BinaryIO

from document_helper.http import HttpStatusError
from document_helper.templates.download_only import (
    DownloadOnlyJobTemplate,
    run_download_only,
)
from document_helper.transfers.download import (
    AssetDownloadFailure,
    DownloadedAsset,
    ExistingAsset,
    download_assets,
)


class _FakeHttpClient:
    def __init__(self, page: str, responses: dict[str, bytes | Exception]) -> None:
        self.page = page
        self.responses = responses
        self.text_requests: list[str] = []
        self.byte_requests: list[str] = []

    def fetch_text(self, url: str, *, encoding: str, query_params=None) -> str:
        self.text_requests.append(url)
        return self.page

    def fetch_to(self, url: str, output: BinaryIO) -> int:
        self.byte_requests.append(url)
        response = self.responses[url]
        if isinstance(response, Exception):
            raise response
        output.write(response)
        return len(response)


class DownloadOnlyJobTemplateTests(unittest.TestCase):
    def test_page_lists_pdf_links__then_downloads_files_to_destination(self) -> None:
        page_url = "https://example.test/issues/7"
        asset_url = "https://example.test/pdfs/issue-7.pdf"
        client = _FakeHttpClient(
            '<a href="/pdfs/issue-7.pdf">PDF</a>',
            {asset_url: b"pdf bytes"},
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "archive"
            result = run_download_only(
                DownloadOnlyJobTemplate(page_url, destination), client=client
            )

            self.assertEqual((asset_url,), result.asset_urls)
            self.assertEqual(b"pdf bytes", (destination / "issue-7.pdf").read_bytes())
            self.assertEqual(
                (DownloadedAsset(asset_url, destination / "issue-7.pdf", 9),),
                result.outcomes,
            )
            self.assertFalse((destination / ".vpi-staging").exists())

        self.assertEqual([page_url], client.text_requests)
        self.assertEqual([asset_url], client.byte_requests)

    def test_download_fails_for_one_asset__then_later_asset_is_attempted(self) -> None:
        first_url = "https://example.test/pdfs/first.pdf"
        second_url = "https://example.test/pdfs/second.pdf"
        client = _FakeHttpClient(
            '<a href="/pdfs/first.pdf">one</a><a href="/pdfs/second.pdf">two</a>',
            {first_url: HttpStatusError(first_url, 404), second_url: b"second"},
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir)
            result = run_download_only(
                DownloadOnlyJobTemplate("https://example.test/issues/7", destination),
                client=client,
            )

        self.assertIsInstance(result.outcomes[0], AssetDownloadFailure)
        self.assertEqual(
            (DownloadedAsset(second_url, destination / "second.pdf", 6),),
            result.outcomes[1:],
        )
        self.assertEqual([first_url, second_url], client.byte_requests)
        self.assertFalse((destination / ".vpi-staging").exists())


class DownloadAssetsTests(unittest.TestCase):
    def test_destination_file_already_exists__then_skips_fetch(self) -> None:
        url = "https://example.test/pdfs/issue.pdf"
        client = _FakeHttpClient("", {url: b"replacement"})

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir)
            path = destination / "issue.pdf"
            path.write_bytes(b"original")

            outcomes = download_assets((url,), destination, client=client)

            self.assertEqual((ExistingAsset(url, path),), outcomes)
            self.assertEqual(b"original", path.read_bytes())

        self.assertEqual([], client.byte_requests)

    def test_urls_have_same_destination_name__then_rejects_before_fetch(self) -> None:
        first_url = "https://one.test/archive/Issue.pdf"
        second_url = "https://two.test/other/issue.PDF"
        client = _FakeHttpClient("", {})

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(ValueError, "duplicate destination filename"):
                download_assets((first_url, second_url), Path(temp_dir), client=client)

        self.assertEqual([], client.byte_requests)

    def test_destination_appears_during_download__then_does_not_overwrite_it(self) -> None:
        url = "https://example.test/pdfs/issue.pdf"

        class RacingClient:
            def fetch_to(self, requested_url: str, output: BinaryIO) -> int:
                output.write(b"downloaded")
                (destination / "issue.pdf").write_bytes(b"created concurrently")
                return len(b"downloaded")

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir)
            outcomes = download_assets((url,), destination, client=RacingClient())

            self.assertEqual(
                (ExistingAsset(url, destination / "issue.pdf"),), outcomes
            )
            self.assertEqual(
                b"created concurrently", (destination / "issue.pdf").read_bytes()
            )
            self.assertEqual([destination / "issue.pdf"], list(destination.glob("*.pdf")))
            self.assertFalse((destination / ".vpi-staging").exists())


if __name__ == "__main__":
    unittest.main()
