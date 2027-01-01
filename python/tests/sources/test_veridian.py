from datetime import date
from itertools import islice
import unittest
from unittest.mock import patch

from document_helper.common.config import VeridianSource
from document_helper.sources.veridian import Issue, iter_source_items_from_veridian, _issues_from_catalogue_html, _page_image_url, _parse_pages


class VeridianParsingTest(unittest.TestCase):
    def test_parses_full_native_pages(self) -> None:
        html = """
        <script>
        var documentOID = 'WNyf19510101';
        var pageImageSizes = { '1.1':{'w':1890,'h':2602}, '1.2':{'w':1890,'h':2602} };
        </script>
        """
        pages = _parse_pages(html, "WNyf19510101")
        self.assertEqual([page.filename for page in pages], ["001.jpg", "002.jpg"])
        self.assertEqual((pages[0].width, pages[0].height), (1890, 2602))

    def test_parses_issue_links_from_complete_catalogue(self) -> None:
        catalogue_html = """
        <a href="?a=d&amp;d=WNyf19510101&amp;e=x">1 Tháng Một</a>
        <a href="?a=d&amp;d=WNyf19510101&amp;e=x">duplicate</a>
        <a href="?a=d&amp;d=Other19510101&amp;e=x">other title</a>
        <a href="?a=d&amp;d=WNyf19511301&amp;e=x">invalid date</a>
        """
        with patch("document_helper.sources.veridian.logger.warning") as warning:
            issues = _issues_from_catalogue_html(catalogue_html, "WNyf")

        self.assertEqual(issues, [Issue("WNyf19510101", date(1951, 1, 1))])
        warning.assert_called_once_with(
            "Ignoring Veridian issue ID with an invalid encoded date: %s",
            "WNyf19511301",
        )

    def test_full_page_url_uses_native_crop(self) -> None:
        page = _parse_pages("var documentOID = 'WNyf19510101'; var pageImageSizes = { '1.1':{'w':1890,'h':2602} };", "WNyf19510101")[0]
        url = _page_image_url("http://example.test/imageserver.pl", page)
        self.assertIn("oid=WNyf19510101.1.1", url)
        self.assertIn("width=1890", url)
        self.assertIn("crop=0%2C0%2C1890%2C2602", url)

    def test_discovery_limit_stops_before_later_issue_requests(self) -> None:
        config = VeridianSource(
            veridian_base_url="https://example.test/catalogue",
            image_server_url="https://example.test/images",
            title_id="WNyf",
            from_date=date(1951, 1, 1),
            to_date=date(1951, 1, 31),
        )
        client = _FakeVeridianClient()

        pages = list(islice(iter_source_items_from_veridian(config, client), 1))

        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0].issue_label, "1951-01-01_WNyf19510101")
        self.assertEqual(["WNyf"], client.catalogue_title_ids)
        self.assertEqual(["WNyf19510101"], client.issue_ids)


if __name__ == "__main__":
    unittest.main()


class _FakeVeridianClient:
    def __init__(self) -> None:
        self.catalogue_title_ids: list[str] = []
        self.issue_ids: list[str] = []

    def fetch_catalogue_html(self, title_id: str) -> str:
        self.catalogue_title_ids.append(title_id)
        return (
            '<a href="?a=d&amp;d=WNyf19510101">1</a>'
            '<a href="?a=d&amp;d=WNyf19510102">2</a>'
        )

    def fetch_issue_html(self, issue_id: str) -> str:
        self.issue_ids.append(issue_id)
        return (
            f"var documentOID = '{issue_id}'; "
            "var pageImageSizes = { '1.1':{'w':10,'h':20} };"
        )
