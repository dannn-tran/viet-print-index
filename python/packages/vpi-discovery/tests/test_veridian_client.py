from unittest import TestCase
from unittest.mock import Mock

from vpi_discovery import HttpClient, HttpVeridianClient


class HttpVeridianClientTests(TestCase):
    def test_fetching_catalogue__then_passes_query_parameters_and_latin1_encoding(
        self,
    ) -> None:
        http = Mock(spec=HttpClient)
        http.fetch_text.return_value = "catalogue html"
        client = HttpVeridianClient("https://example.test/catalogue/?lang=vi", http)

        result = client.fetch_catalogue_html("W Nyf&")

        self.assertEqual(result, "catalogue html")
        http.fetch_text.assert_called_once_with(
            "https://example.test/catalogue/?lang=vi",
            encoding="latin-1",
            query_params={"a": "cl", "cl": "CL1", "sp": "W Nyf&", "ai": "1"},
        )

    def test_fetching_issue__then_passes_issue_parameters_and_latin1_encoding(
        self,
    ) -> None:
        http = Mock(spec=HttpClient)
        http.fetch_text.return_value = "issue html"
        client = HttpVeridianClient("https://example.test/catalogue", http)

        result = client.fetch_issue_html("WNyf19510101")

        self.assertEqual(result, "issue html")
        http.fetch_text.assert_called_once_with(
            "https://example.test/catalogue",
            encoding="latin-1",
            query_params={"a": "d", "d": "WNyf19510101"},
        )
