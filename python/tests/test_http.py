from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import tempfile
import unittest
from unittest.mock import Mock

import urllib3

from document_helper.http import (
    HttpClient,
    RetryPolicyFactory,
    ThreadSafeRequestStartScheduler,
)


class RequestSchedulerTest(unittest.TestCase):
    def test_reserves_evenly_spaced_request_starts(self) -> None:
        now = [0.0]
        sleeps: list[float] = []

        def sleep(delay: float) -> None:
            sleeps.append(delay)
            now[0] += delay

        scheduler = ThreadSafeRequestStartScheduler(1.0, clock=lambda: now[0], sleep=sleep)
        scheduler.wait_for_start()
        scheduler.wait_for_start()
        scheduler.wait_for_start()

        self.assertEqual(sleeps, [1.0, 1.0])

    def test_retry_policy_uses_the_configured_attempt_budget(self) -> None:
        retry_factory = RetryPolicyFactory(
            max_attempts=4,
            backoff_factor=0.5,
            backoff_max_seconds=10.0,
            backoff_jitter_seconds=0.0,
        )
        retry = retry_factory.create()

        self.assertEqual(retry.total, 3)
        self.assertEqual(retry.backoff_factor, 0.5)

    def test_client_uses_injected_transport_and_scheduler(self) -> None:
        response = Mock(status=200, headers={}, data=b"caf\xe9")
        transport = Mock()
        transport.request.return_value = response
        scheduler = Mock()
        client = HttpClient(
            retry_policy_factory=RetryPolicyFactory(
                max_attempts=1,
                backoff_factor=0.0,
                backoff_max_seconds=0.0,
                backoff_jitter_seconds=0.0,
            ),
            transport=transport,
            scheduler=scheduler,
        )

        self.assertEqual(
            client.fetch_text("https://example.test/issue", encoding="latin-1"),
            "café",
        )
        transport.request.assert_called_once_with(
            "GET",
            "https://example.test/issue",
            fields=None,
            retries=False,
            preload_content=True,
        )
        scheduler.wait_for_start.assert_called_once_with()
        response.release_conn.assert_called_once_with()

    def test_text_request_passes_query_params_to_transport(self) -> None:
        response = Mock(status=200, headers={}, data=b"ok")
        transport = Mock()
        transport.request.return_value = response
        client = HttpClient(
            retry_policy_factory=RetryPolicyFactory(
                max_attempts=1,
                backoff_factor=0.0,
                backoff_max_seconds=0.0,
                backoff_jitter_seconds=0.0,
            ),
            transport=transport,
            scheduler=Mock(),
        )

        self.assertEqual(
            client.fetch_text(
                "https://example.test/catalogue",
                encoding="utf-8",
                query_params={"a": "cl", "sp": "W Nyf&"},
            ),
            "ok",
        )

        transport.request.assert_called_once_with(
            "GET",
            "https://example.test/catalogue",
            fields={"a": "cl", "sp": "W Nyf&"},
            retries=False,
            preload_content=True,
        )
        response.release_conn.assert_called_once_with()

    def test_streaming_download_writes_chunks_to_supplied_file(self) -> None:
        response = Mock(status=200, headers={})
        response.stream.return_value = iter((b"first", b" second"))
        transport = Mock()
        transport.request.return_value = response
        client = HttpClient(
            retry_policy_factory=RetryPolicyFactory(
                max_attempts=1,
                backoff_factor=0.0,
                backoff_max_seconds=0.0,
                backoff_jitter_seconds=0.0,
            ),
            transport=transport,
            scheduler=Mock(),
        )

        with tempfile.TemporaryFile() as output:
            size_bytes = client.fetch_to("https://example.test/asset.pdf", output)
            output.seek(0)
            data = output.read()

        self.assertEqual(b"first second", data)
        self.assertEqual(len(data), size_bytes)
        transport.request.assert_called_once_with(
            "GET",
            "https://example.test/asset.pdf",
            fields=None,
            retries=False,
            preload_content=False,
        )
        response.release_conn.assert_called_once_with()

    def test_streaming_download_clears_partial_data_before_retry(self) -> None:
        first_response = Mock(status=200, headers={})

        def fail_after_chunk():
            yield b"incomplete"
            raise urllib3.exceptions.ProtocolError("connection reset")

        first_response.stream.return_value = fail_after_chunk()
        second_response = Mock(status=200, headers={})
        second_response.stream.return_value = iter((b"complete",))
        transport = Mock()
        transport.request.side_effect = (first_response, second_response)
        client = HttpClient(
            retry_policy_factory=RetryPolicyFactory(
                max_attempts=2,
                backoff_factor=0.0,
                backoff_max_seconds=0.0,
                backoff_jitter_seconds=0.0,
            ),
            transport=transport,
            scheduler=Mock(),
        )

        with tempfile.TemporaryFile() as output:
            size_bytes = client.fetch_to("https://example.test/asset.pdf", output)
            output.seek(0)
            data = output.read()

        self.assertEqual(b"complete", data)
        self.assertEqual(len(data), size_bytes)
        self.assertEqual(2, transport.request.call_count)
        first_response.release_conn.assert_called_once_with()
        second_response.release_conn.assert_called_once_with()


class HttpClientStreamingIntegrationTest(unittest.TestCase):
    def test_local_server_sends_asset__then_streams_response_to_file(self) -> None:
        body = b"first chunk\nsecond chunk\n"
        request_paths: list[str] = []

        class AssetHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                request_paths.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), AssetHandler)
        server_thread = threading.Thread(target=server.serve_forever)
        server_thread.start()
        transport = urllib3.PoolManager(timeout=urllib3.Timeout(total=2.0))
        client = HttpClient(
            retry_policy_factory=RetryPolicyFactory(
                max_attempts=1,
                backoff_factor=0.0,
                backoff_max_seconds=0.0,
                backoff_jitter_seconds=0.0,
            ),
            transport=transport,
            scheduler=ThreadSafeRequestStartScheduler(0.0),
        )

        try:
            with tempfile.TemporaryFile() as output:
                size_bytes = client.fetch_to(
                    f"http://127.0.0.1:{server.server_port}/asset.pdf",
                    output,
                    query_params={"sp": "W Nyf&"},
                )
                output.seek(0)
                downloaded = output.read()
        finally:
            client.close()
            server.shutdown()
            server.server_close()
            server_thread.join()

        self.assertEqual(body, downloaded)
        self.assertEqual(len(body), size_bytes)
        self.assertEqual(request_paths, ["/asset.pdf?sp=W+Nyf%26"])
