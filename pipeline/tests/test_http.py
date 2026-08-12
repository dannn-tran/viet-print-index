import unittest
from unittest.mock import Mock

from vie_doc_pipeline.http import (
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
        transport.request.assert_called_once()
        scheduler.wait_for_start.assert_called_once_with()
        response.release_conn.assert_called_once_with()
