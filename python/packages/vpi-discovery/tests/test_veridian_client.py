from unittest import TestCase
from unittest.mock import Mock

from vpi_discovery import HttpClient, HttpVeridianClient


class HttpVeridianClientTests(TestCase):
    def test_fetching_catalogue__then_builds_encoded_query_and_latin1_request(
        self,
    ) -> None:
        http = Mock(spec=HttpClient)
        http.fetch_text.return_value = "catalogue html"
        client = HttpVeridianClient("https://example.test/catalogue/?lang=vi", http)

        result = client.fetch_catalogue_html("W Nyf&")

        self.assertEqual(result, "catalogue html")
        http.fetch_text.assert_called_once_with(
            "https://example.test/catalogue?lang=vi&a=cl&cl=CL1&sp=W+Nyf%26&ai=1",
            encoding="latin-1",
        )

    def test_fetching_issue__then_builds_issue_query_and_latin1_request(
        self,
    ) -> None:
        http = Mock(spec=HttpClient)
        http.fetch_text.return_value = "issue html"
        client = HttpVeridianClient("https://example.test/catalogue", http)

        result = client.fetch_issue_html("WNyf19510101")

        self.assertEqual(result, "issue html")
        http.fetch_text.assert_called_once_with(
            "https://example.test/catalogue?a=d&d=WNyf19510101",
            encoding="latin-1",
        )
