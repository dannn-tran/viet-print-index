from __future__ import annotations

from datetime import date
from unittest import TestCase
from unittest.mock import MagicMock, patch
from urllib.request import Request

from vpi_discovery import (
    VeridianIssue,
    VeridianPage,
    VeridianSource,
    enumerate_veridian_issues,
)


class VeridianDiscoveryTest(TestCase):
    @patch("vpi_discovery._http.urllib.request.urlopen")
    def test_when_catalogue_has_matching_issues__then_groups_pages_and_filters_dates(
        self, urlopen: MagicMock
    ) -> None:
        responses = [
            _FakeResponse(
                b"""
                <a href="?a=d&amp;d=WNyf19510101">January</a>
                <a href="?a=d&amp;d=WNyf19510101">duplicate</a>
                <a href="?a=d&amp;d=WNyf19510201">February</a>
                <a href="?a=d&amp;d=Other19510102">other title</a>
                <a href="?a=d&amp;d=WNyf19511301">bad date</a>
                """
            ),
            _FakeResponse(
                b"var documentOID = 'WNyf19510101'; var pageImageSizes = "
                b"{ '1.1':{'w':1890,'h':2602}, '1.2':{'w':800,'h':1000} };"
            ),
        ]
        urlopen.side_effect = responses

        with self.assertLogs("vpi_discovery.veridian", level="WARNING") as logs:
            issues = enumerate_veridian_issues(_source())

        self.assertTrue(
            any("invalid encoded date" in message for message in logs.output)
        )
        self.assertEqual(len(issues), 1)
        issue = issues[0]
        self.assertEqual(
            issue,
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
        )
        self.assertEqual(urlopen.call_count, 2)
        catalogue_request = urlopen.call_args_list[0].args[0]
        issue_request = urlopen.call_args_list[1].args[0]
        self.assertIsInstance(catalogue_request, Request)
        self.assertIn("sp=WNyf", catalogue_request.full_url)
        self.assertIn("d=WNyf19510101", issue_request.full_url)

    @patch("vpi_discovery._http.urllib.request.urlopen")
    def test_when_issue_view_has_wrong_identifier__then_raises_value_error(
        self, urlopen: MagicMock
    ) -> None:
        urlopen.side_effect = [
            _FakeResponse(b"<a href='?d=WNyf19510101'>issue</a>"),
            _FakeResponse(
                b"var documentOID = 'WNyf19510102'; "
                b"var pageImageSizes = { '1.1':{'w':10,'h':20} };"
            ),
        ]

        with self.assertRaisesRegex(ValueError, "does not match"):
            enumerate_veridian_issues(_source())

    def test_when_date_range_is_reversed__then_rejects_source(self) -> None:
        with self.assertRaisesRegex(ValueError, "from_date must not be after to_date"):
            VeridianSource(
                catalogue_url="https://example.test/catalogue",
                image_server_url="https://example.test/images",
                title_id="WNyf",
                from_date=date(1951, 2, 1),
                to_date=date(1951, 1, 1),
            )


class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


def _source() -> VeridianSource:
    return VeridianSource(
        catalogue_url="https://example.test/catalogue",
        image_server_url="https://example.test/images",
        title_id="WNyf",
        from_date=date(1951, 1, 1),
        to_date=date(1951, 1, 31),
    )
