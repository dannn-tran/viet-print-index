import unittest
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from gc_vision_adapter.ocr.run import RunBatchOcrCommand, submit_ocr_batches
from vie_doc_pipeline.common.config import (
    GcsTarget,
    LocalPdfSource,
    PipelineConfig,
    PublicationConfig,
)
from vie_doc_pipeline.images.config import ExplodeParams
from vie_doc_pipeline.ledger.events import image_normalized
from vie_doc_pipeline.ocr.config import OcrConfig
from vie_doc_pipeline.ocr.service import (
    OcrJobSubmissionService,
    OcrSubmissionNeedsReconciliation,
    OcrStatusService,
)
from vie_doc_pipeline.state import PipelineState
from vpi_contracts.assets import ImageAsset


class VisionAdapterSubmissionTest(unittest.TestCase):
    def test_returns_vision_operation_name_and_closes_client(self) -> None:
        operation = SimpleNamespace(
            name="projects/p/locations/us/operations/vision-op-1"
        )
        client = _FakeVisionClient(operation)
        command = RunBatchOcrCommand(
            input_bucket="bucket",
            input_file_prefix="images",
            output_bucket="bucket",
            output_prefix="ocr",
        )

        with patch(
            "gc_vision_adapter.ocr.run.vision.ImageAnnotatorClient", return_value=client
        ):
            jobs = submit_ocr_batches(
                "project",
                command,
                ["gs://bucket/images/page-1.png"],
                submission_ids=("submission-1",),
            )

        self.assertEqual(jobs[0].submission_id, "submission-1")
        self.assertEqual(jobs[0].operation_name, operation.name)
        self.assertEqual(jobs[0].input_uris, ("gs://bucket/images/page-1.png",))
        self.assertEqual(
            jobs[0].output_prefix, "gs://bucket/ocr/jobs/submission-1/batch_0/"
        )
        self.assertTrue(client.closed)


class OcrSubmissionServiceTest(unittest.TestCase):
    def test_records_operation_name_and_gcs_output_completes_job(self) -> None:
        config = _gcs_config()
        asset = _image_asset()
        storage_client = _FakeStorageClient(["result.json"])
        with TemporaryDirectory() as directory:
            state = PipelineState.open(Path(directory) / "state.jsonl", config)
            state.record(image_normalized(asset))
            service = OcrJobSubmissionService(state, config.ocr_submission)

            def submit_mock(
                project_id: str,
                command: RunBatchOcrCommand,
                image_uris: Sequence[str],
                *,
                submission_ids: tuple[str, ...],
            ) -> list[object]:
                self.assertEqual(project_id, "project")
                self.assertEqual(tuple(image_uris), ("gs://bucket/images/page-1.png",))
                return [
                    SimpleNamespace(
                        operation_name="projects/project/locations/us/operations/vision-op-1",
                        input_uris=tuple(image_uris),
                        output_prefix=f"gs://bucket/{command.output_prefix}/jobs/{submission_ids[0]}/batch_0/",
                    )
                ]

            with (
                patch(
                    "vie_doc_pipeline.ocr.service.submit_ocr_batches",
                    side_effect=submit_mock,
                ) as submit,
                patch(
                    "vie_doc_pipeline.ocr.service.storage.Client",
                    return_value=storage_client,
                ),
            ):
                summary = service.execute()
                status = OcrStatusService(state, config.ocr_status).execute()

            self.assertEqual(summary.submitted, 1)
            self.assertEqual(len(submit.call_args.kwargs["submission_ids"]), 1)
            self.assertEqual(status.completed, 1)
            self.assertEqual(status.pending, 0)
            recorded = state.asset_state(asset.key)
            self.assertEqual(
                recorded.operation_name,
                "projects/project/locations/us/operations/vision-op-1",
            )
            self.assertEqual(recorded.event, "ocr_output_available")
            self.assertTrue(storage_client.closed)

    def test_ambiguous_submission_is_not_submitted_again(self) -> None:
        config = _gcs_config()
        asset = _image_asset()
        with TemporaryDirectory() as directory:
            state = PipelineState.open(Path(directory) / "state.jsonl", config)
            state.record(image_normalized(asset))
            service = OcrJobSubmissionService(state, config.ocr_submission)
            with patch(
                "vie_doc_pipeline.ocr.service.submit_ocr_batches",
                side_effect=TimeoutError("submission response was lost"),
            ) as submit:
                with self.assertRaises(TimeoutError):
                    service.execute()
                with self.assertRaises(OcrSubmissionNeedsReconciliation) as error:
                    service.execute()

            self.assertEqual(error.exception.asset_keys, (asset.key,))
            self.assertEqual(submit.call_count, 1)
            self.assertEqual(
                state.asset_state(asset.key).event, "ocr_submission_started"
            )


class _FakeVisionClient:
    def __init__(self, operation: object) -> None:
        self.operation = operation
        self.closed = False

    def async_batch_annotate_images(self, **_: object) -> object:
        return self.operation

    def close(self) -> None:
        self.closed = True


class _FakeStorageClient:
    def __init__(self, names: list[str]) -> None:
        self.names = names
        self.closed = False

    def list_blobs(self, bucket: str, prefix: str) -> list[object]:
        return [SimpleNamespace(name=f"{prefix}{name}") for name in self.names]

    def close(self) -> None:
        self.closed = True


def _gcs_config() -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("pub", "Publication"),
        target=GcsTarget("project", "bucket", "pub/pdf", "images", "ocr"),
        source=LocalPdfSource("."),
        explode=ExplodeParams(),
        ocr=OcrConfig(),
        config_toml="ocr-submission-test",
    )


def _image_asset() -> ImageAsset:
    return ImageAsset(
        "pub", "issue", "001", "https://example.test/001.jpg", "images/page-1.png"
    )
