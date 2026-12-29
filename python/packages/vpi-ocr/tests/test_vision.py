import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from google.longrunning import operations_pb2

from vpi_ocr import (
    OcrBatchSubmission,
    OperationCompleted,
    OperationFailed,
    OperationPending,
    get_operation_status,
    submit_batch,
)


class SubmitBatchTests(unittest.TestCase):
    def test_two_images_are_provided__then_sends_requests_and_returns_operation_name(
        self,
    ) -> None:
        client = Mock()
        client.async_batch_annotate_images.return_value = SimpleNamespace(
            name="projects/p/locations/us/operations/op-1"
        )

        result = submit_batch(
            ("gs://bucket/images/page-1.png", "gs://bucket/images/page-2.png"),
            gcs_output_prefix="gs://bucket/ocr/run-1/batch-0/",
            language_hints=("vi",),
            client=client,
        )

        self.assertEqual(
            result,
            OcrBatchSubmission("projects/p/locations/us/operations/op-1"),
        )
        client.async_batch_annotate_images.assert_called_once()
        self.assertIsNone(
            client.async_batch_annotate_images.call_args.kwargs["retry"]
        )
        request = client.async_batch_annotate_images.call_args.kwargs["requests"][0]
        self.assertEqual(
            request.image.source.image_uri, "gs://bucket/images/page-1.png"
        )
        self.assertEqual(request.image_context.language_hints, ["vi"])
        config = client.async_batch_annotate_images.call_args.kwargs["output_config"]
        self.assertEqual(config.gcs_destination.uri, "gs://bucket/ocr/run-1/batch-0/")
        self.assertEqual(config.batch_size, 20)

    def test_image_uris_are_empty__then_raises_value_error_without_calling_vision(
        self,
    ) -> None:
        client = Mock()

        with self.assertRaisesRegex(ValueError, "image_uris"):
            submit_batch(
                (),
                gcs_output_prefix="gs://bucket/ocr/run-1/",
                client=client,
            )

        client.async_batch_annotate_images.assert_not_called()

    def test_output_prefix_is_empty__then_raises_value_error_without_calling_vision(
        self,
    ) -> None:
        client = Mock()

        with self.assertRaisesRegex(ValueError, "gcs_output_prefix"):
            submit_batch(
                ("gs://bucket/page.png",),
                gcs_output_prefix="",
                client=client,
            )

        client.async_batch_annotate_images.assert_not_called()


class GetOperationStatusTests(unittest.TestCase):
    def test_operation_is_not_done__then_returns_pending(self) -> None:
        client = Mock()
        client.get_operation.return_value = operations_pb2.Operation(done=False)

        result = get_operation_status("projects/p/operations/op-1", client=client)

        self.assertEqual(result, OperationPending("projects/p/operations/op-1"))
        client.get_operation.assert_called_once_with(
            request={"name": "projects/p/operations/op-1"}, retry=None
        )

    def test_operation_is_done_without_error__then_returns_completed(self) -> None:
        client = Mock()
        client.get_operation.return_value = operations_pb2.Operation(done=True)

        result = get_operation_status("projects/p/operations/op-1", client=client)

        self.assertEqual(result, OperationCompleted("projects/p/operations/op-1"))

    def test_operation_is_done_with_error__then_returns_failure_details(
        self,
    ) -> None:
        operation = operations_pb2.Operation(done=True)
        operation.error.code = 13
        operation.error.message = "provider failure"
        client = Mock()
        client.get_operation.return_value = operation

        result = get_operation_status("projects/p/operations/op-1", client=client)

        self.assertEqual(
            result,
            OperationFailed("projects/p/operations/op-1", 13, "provider failure"),
        )

    def test_operation_name_is_empty__then_raises_value_error_without_calling_vision(
        self,
    ) -> None:
        client = Mock()

        with self.assertRaisesRegex(ValueError, "operation_name"):
            get_operation_status("", client=client)

        client.get_operation.assert_not_called()
