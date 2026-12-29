from __future__ import annotations

from datetime import date
from unittest import TestCase
from unittest.mock import Mock

from vpi_contracts import Err, Ok
from vpi_discovery import (
    InvalidVeridianIssueDate,
    MissingVeridianDocumentOid,
    MissingVeridianPageCollectionMetadata,
    VeridianDiscovery,
    VeridianDocumentOidMismatch,
    VeridianIssue,
    VeridianPage,
    VeridianClient,
)


class VeridianDiscoveryTest(TestCase):
    def test_catalogue_has_matching_issues__then_yields_grouped_pages_and_errors(
        self,
    ) -> None:
        catalogue_html = """
                <a href="?a=d&amp;d=WNyf19510101">January</a>
                <a href="?a=d&amp;d=WNyf19510101">duplicate</a>
                <a href="?a=d&amp;d=WNyf19510201">February</a>
                <a href="?a=d&amp;d=Other19510102">other title</a>
                <a href="?a=d&amp;d=WNyf19511301">bad date</a>
                """
        issue_html = (
            "var documentOID = 'WNyf19510101'; var pageImageSizes = "
            "{ '1.1':{'w':1890,'h':2602}, '1.2':{'w':800,'h':1000} };"
        )
        client = Mock(spec=VeridianClient)
        client.fetch_catalogue_html.return_value = catalogue_html
        client.fetch_issue_html.return_value = issue_html

        results = tuple(_discovery(client).enumerate_issues(*_issue_range()))

        self.assertEqual(
            results,
            (
                Ok(
                    VeridianIssue(
                        issue_id="WNyf19510101",
                        published_on=date(1951, 1, 1),
                        pages=(
                            VeridianPage(
                                page_id="001",
                                url=(
                                    "https://example.test/images?color=all&ext=jpg&"
                                    "oid=WNyf19510101.1.1&key=&width=1890&"
                                    "crop=0%2C0%2C1890%2C2602"
                                ),
                                width=1890,
                                height=2602,
                            ),
                            VeridianPage(
                                page_id="002",
                                url=(
                                    "https://example.test/images?color=all&ext=jpg&"
                                    "oid=WNyf19510101.1.2&key=&width=800&"
                                    "crop=0%2C0%2C800%2C1000"
                                ),
                                width=800,
                                height=1000,
                            ),
                        ),
                    )
                ),
                Err(InvalidVeridianIssueDate("WNyf19511301", "19511301")),
            ),
        )
        client.fetch_catalogue_html.assert_called_once_with("WNyf")
        client.fetch_issue_html.assert_called_once_with("WNyf19510101")

    def test_issue_view_has_wrong_identifier__then_yields_typed_error(self) -> None:
        client = Mock(spec=VeridianClient)
        client.fetch_catalogue_html.return_value = "<a href='?d=WNyf19510101'>issue</a>"
        client.fetch_issue_html.return_value = (
            "var documentOID = 'WNyf19510102'; "
            "var pageImageSizes = { '1.1':{'w':10,'h':20} };"
        )

        results = tuple(_discovery(client).enumerate_issues(*_issue_range()))

        self.assertEqual(
            results,
            (Err(VeridianDocumentOidMismatch("WNyf19510101", "WNyf19510102")),),
        )

    def test_issue_view_has_no_document_oid__then_yields_typed_error(self) -> None:
        client = Mock(spec=VeridianClient)
        client.fetch_catalogue_html.return_value = "<a href='?d=WNyf19510101'>issue</a>"
        client.fetch_issue_html.return_value = "var pageImageSizes = {};"

        results = tuple(_discovery(client).enumerate_issues(*_issue_range()))

        self.assertEqual(results, (Err(MissingVeridianDocumentOid("WNyf19510101")),))

    def test_issue_view_has_no_page_collection__then_yields_typed_error(self) -> None:
        client = Mock(spec=VeridianClient)
        client.fetch_catalogue_html.return_value = "<a href='?d=WNyf19510101'>issue</a>"
        client.fetch_issue_html.return_value = "var documentOID = 'WNyf19510101';"

        results = tuple(_discovery(client).enumerate_issues(*_issue_range()))

        self.assertEqual(
            results,
            (Err(MissingVeridianPageCollectionMetadata("WNyf19510101")),),
        )

    def test_issue_pages_are_fetched_lazily__then_each_advance_fetches_next_issue(
        self,
    ) -> None:
        client = Mock(spec=VeridianClient)
        client.fetch_catalogue_html.return_value = (
            '<a href="?d=WNyf19510101">January</a>'
            '<a href="?d=WNyf19510201">February</a>'
        )
        client.fetch_issue_html.side_effect = lambda issue_id: (
            f"var documentOID = '{issue_id}'; "
            "var pageImageSizes = { '1.1':{'w':10,'h':20} };"
        )

        results = _discovery(client).enumerate_issues(
            "WNyf", date(1951, 1, 1), date(1951, 2, 28)
        )

        client.fetch_catalogue_html.assert_not_called()
        first_issue = next(results)
        self.assertIsInstance(first_issue, Ok)
        client.fetch_issue_html.assert_called_once_with("WNyf19510101")

    def test_issues_are_yielded_in_catalogue_order__then_not_date_sorted(self) -> None:
        client = Mock(spec=VeridianClient)
        client.fetch_catalogue_html.return_value = (
            '<a href="?d=WNyf19510201">February</a>'
            '<a href="?d=WNyf19510101">January</a>'
        )
        client.fetch_issue_html.side_effect = lambda issue_id: (
            f"var documentOID = '{issue_id}'; "
            "var pageImageSizes = { '1.1':{'w':10,'h':20} };"
        )

        results = tuple(
            _discovery(client).enumerate_issues(
                "WNyf", date(1951, 1, 1), date(1951, 2, 28)
            )
        )

        self.assertEqual(
            [result.value.issue_id for result in results if isinstance(result, Ok)],
            ["WNyf19510201", "WNyf19510101"],
        )

    def test_page_image_base_url_has_query__then_preserves_it(self) -> None:
        client = Mock(spec=VeridianClient)
        client.fetch_catalogue_html.return_value = "<a href='?d=WNyf19510101'>issue</a>"
        client.fetch_issue_html.return_value = (
            "var documentOID = 'WNyf19510101'; "
            "var pageImageSizes = { '1.1':{'w':10,'h':20} };"
        )
        discovery = VeridianDiscovery(
            client, "https://example.test/images?lang=vi&key="
        )

        result = next(discovery.enumerate_issues(*_issue_range()))

        self.assertEqual(
            result.value.pages[0].url,
            "https://example.test/images?lang=vi&key=&color=all&ext=jpg&"
            "oid=WNyf19510101.1.1&key=&width=10&crop=0%2C0%2C10%2C20",
        )

    def test_date_range_is_reversed__then_rejects_enumeration(self) -> None:
        client = Mock(spec=VeridianClient)
        with self.assertRaisesRegex(ValueError, "from_date must not be after to_date"):
            tuple(
                _discovery(client).enumerate_issues(
                    "WNyf", date(1951, 2, 1), date(1951, 1, 1)
                )
            )


def _discovery(client: VeridianClient) -> VeridianDiscovery:
    return VeridianDiscovery(client, "https://example.test/images")


def _issue_range() -> tuple[str, date, date]:
    return "WNyf", date(1951, 1, 1), date(1951, 1, 31)
