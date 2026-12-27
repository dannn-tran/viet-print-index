import unittest
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from vie_doc_pipeline.common.config import (
    GcsTarget,
    LocalPdfSource,
    PipelineConfig,
    PublicationConfig,
)
from vie_doc_pipeline.images.config import ExplodeParams
from vie_doc_pipeline.ledger.events import image_normalized
from vie_doc_pipeline.ocr.config import OcrConfig
from vie_doc_pipeline.ocr.ports import OcrBatchSubmissionResult
from vie_doc_pipeline.ocr.service import (
    OcrJobSubmissionService,
    OcrStatusService,
    OcrSubmissionNeedsReconciliation,
)
from vie_doc_pipeline.state import PipelineState
from vpi_contracts.assets import ImageAsset


class OcrJobSubmissionServiceTests(unittest.TestCase):
    def test_execute_records_operation_name_and_status_finds_outputs(self) -> None:
        config = sample_gcs_config()
        asset = sample_image_asset()
        submitter = FakeOcrBatchSubmitter()
        output_reader = FakeOcrOutputReader({"result.json"})
        with TemporaryDirectory() as directory:
            state = PipelineState.open(Path(directory) / "state.jsonl", config)
            state.record(image_normalized(asset))

            summary = OcrJobSubmissionService(
                state, config.ocr_submission, submitter
            ).execute()
            status = OcrStatusService(state, config.ocr_status, output_reader).execute()

            submitted_state = state.asset_state(asset.key)
            self.assertEqual(summary.submitted, 1)
            self.assertEqual(len(submitter.calls), 1)
            self.assertEqual(
                submitter.calls[0]["image_uris"],
                ("gs://bucket/images/page-1.png",),
            )
            self.assertEqual(
                submitted_state.operation_name,
                "projects/project/locations/us/operations/vision-op-1",
            )
            self.assertEqual(status.completed, 1)
            self.assertEqual(status.pending, 0)
            self.assertEqual(len(output_reader.calls), 1)
            self.assertEqual(
                submitter.calls[0]["output_prefix"], submitted_state.output_prefix
            )
            self.assertEqual(
                output_reader.calls[0][1], (submitted_state.output_prefix,)
            )

    def test_execute_refuses_to_resubmit_an_ambiguous_submission(self) -> None:
        config = sample_gcs_config()
        asset = sample_image_asset()
        submitter = FakeOcrBatchSubmitter(error=TimeoutError("response was lost"))
        with TemporaryDirectory() as directory:
            state = PipelineState.open(Path(directory) / "state.jsonl", config)
            state.record(image_normalized(asset))
            service = OcrJobSubmissionService(state, config.ocr_submission, submitter)

            with self.assertRaises(TimeoutError):
                service.execute()
            with self.assertRaises(OcrSubmissionNeedsReconciliation) as error:
                service.execute()

            self.assertEqual(error.exception.asset_keys, (asset.key,))
            self.assertEqual(len(submitter.calls), 1)
            self.assertEqual(
                state.asset_state(asset.key).event, "ocr_submission_started"
            )


class FakeOcrBatchSubmitter:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, str | tuple[str, ...]]] = []

    def submit(
        self,
        image_uris: Sequence[str],
        *,
        output_prefix: str,
        language_hints: Sequence[str],
    ) -> OcrBatchSubmissionResult:
        self.calls.append(
            {
                "image_uris": tuple(image_uris),
                "output_prefix": output_prefix,
                "language_hints": tuple(language_hints),
            }
        )
        if self.error:
            raise self.error
        return FakeOcrBatchSubmissionResult(
            "projects/project/locations/us/operations/vision-op-1"
        )


@dataclass(frozen=True)
class FakeOcrBatchSubmissionResult:
    operation_name: str


class FakeOcrOutputReader:
    def __init__(self, output_names: set[str]) -> None:
        self.output_names = output_names
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def list_outputs(
        self, project_id: str, output_prefixes: Sequence[str]
    ) -> Mapping[str, Sequence[str]]:
        prefixes = tuple(output_prefixes)
        self.calls.append((project_id, prefixes))
        return {
            prefix: tuple(f"{prefix}{name}" for name in self.output_names)
            for prefix in prefixes
        }


def sample_gcs_config() -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("pub", "Publication"),
        target=GcsTarget("project", "bucket", "pub/pdf", "images", "ocr"),
        source=LocalPdfSource("."),
        explode=ExplodeParams(),
        ocr=OcrConfig(),
        config_toml="ocr-submission-test",
    )


def sample_image_asset() -> ImageAsset:
    return ImageAsset(
        "pub", "issue", "001", "https://example.test/001.jpg", "images/page-1.png"
    )
