from __future__ import annotations

from datetime import date
from unittest.mock import Mock
from unittest import TestCase

from vpi_discovery import (
    HttpClient,
    VeridianIssue,
    VeridianPage,
    VeridianSource,
    enumerate_veridian_issues,
)


class VeridianDiscoveryTest(TestCase):
    def test_catalogue_has_matching_issues__then_groups_pages_and_filters_dates(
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
        http = _stub_http(
            {
                "https://example.test/catalogue?a=cl&cl=CL1&sp=WNyf&ai=1": catalogue_html,
                "https://example.test/catalogue?a=d&d=WNyf19510101": issue_html,
            }
        )

        with self.assertLogs("vpi_discovery.veridian", level="WARNING") as logs:
            issues = enumerate_veridian_issues(_source(), http=http)

        self.assertTrue(
            any("invalid encoded date" in message for message in logs.output)
        )
        self.assertEqual(
            issues,
            (
                VeridianIssue(
                    issue_id="WNyf19510101",
                    published_on=date(1951, 1, 1),
                    pages=(
                        VeridianPage(
                            page_id="001",
                            url=(
                                "https://example.test/images?color=all&ext=jpg&"
                                "oid=WNyf19510101.1.1&key=&width=1890&crop=0%2C0%2C1890%2C2602"
                            ),
                            width=1890,
                            height=2602,
                        ),
                        VeridianPage(
                            page_id="002",
                            url=(
                                "https://example.test/images?color=all&ext=jpg&"
                                "oid=WNyf19510101.1.2&key=&width=800&crop=0%2C0%2C800%2C1000"
                            ),
                            width=800,
                            height=1000,
                        ),
                    ),
                ),
            ),
        )
        self.assertEqual(2, http.fetch_text.call_count)
        requests = [call.args[0] for call in http.fetch_text.call_args_list]
        self.assertEqual(
            [
                "https://example.test/catalogue?a=cl&cl=CL1&sp=WNyf&ai=1",
                "https://example.test/catalogue?a=d&d=WNyf19510101",
            ],
            requests,
        )
        self.assertEqual(
            ["latin-1", "latin-1"],
            [call.kwargs["encoding"] for call in http.fetch_text.call_args_list],
        )

    def test_issue_view_has_wrong_identifier__then_raises_value_error(
        self,
    ) -> None:
        http = _stub_http(
            {
                "https://example.test/catalogue?a=cl&cl=CL1&sp=WNyf&ai=1": (
                    "<a href='?d=WNyf19510101'>issue</a>"
                ),
                "https://example.test/catalogue?a=d&d=WNyf19510101": (
                    "var documentOID = 'WNyf19510102'; "
                    "var pageImageSizes = { '1.1':{'w':10,'h':20} };"
                ),
            }
        )

        with self.assertRaisesRegex(ValueError, "does not match"):
            enumerate_veridian_issues(_source(), http=http)

    def test_date_range_is_reversed__then_rejects_source(self) -> None:
        with self.assertRaisesRegex(ValueError, "from_date must not be after to_date"):
            VeridianSource(
                veridian_base_url="https://example.test/catalogue",
                image_server_url="https://example.test/images",
                title_id="WNyf",
                from_date=date(1951, 2, 1),
                to_date=date(1951, 1, 1),
            )


def _stub_http(responses_by_url: dict[str, str]) -> Mock:
    http = Mock(spec=HttpClient)

    def fetch_text(url: str, *, encoding: str) -> str:
        try:
            return responses_by_url[url]
        except KeyError as error:
            raise AssertionError(f"No Veridian response configured for {url!r}") from error

    http.fetch_text.side_effect = fetch_text
    return http


def _source() -> VeridianSource:
    return VeridianSource(
        veridian_base_url="https://example.test/catalogue",
        image_server_url="https://example.test/images",
        title_id="WNyf",
        from_date=date(1951, 1, 1),
        to_date=date(1951, 1, 31),
    )
