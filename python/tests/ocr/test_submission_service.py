import unittest
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from vpi_jobs.common.config import (
    GcsTarget,
    LocalPdfSource,
    LocalTarget,
    PipelineConfig,
    PublicationConfig,
)
from vpi_jobs.images.config import ExplodeParams
from vpi_jobs.ledger.events import image_normalized
from vpi_jobs.ocr.config import OcrConfig
from vpi_jobs.ocr.ports import OcrBatchSubmissionResult
from vpi_jobs.ocr.service import (
    OcrJobSubmissionService,
    OcrStatusService,
    OcrSubmissionNeedsReconciliation,
)
from vpi_jobs.state import PipelineState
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

    def test_local_images_are_uploaded_to_temporary_gcs__then_submitted_by_uri(
        self,
    ) -> None:
        asset = sample_image_asset()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            image_path = root / asset.target_path
            image_path.parent.mkdir(parents=True)
            image_path.write_bytes(b"image")
            config = sample_local_config(root)
            state = PipelineState.open(root / "state.jsonl", config)
            state.record(image_normalized(asset))
            submitter = FakeOcrBatchSubmitter()
            input_stager = FakeOcrInputStager()

            result = OcrJobSubmissionService(
                state,
                config.ocr_submission,
                submitter,
                input_stager,
            ).execute()

            self.assertEqual(result.submitted, 1)
            self.assertEqual(
                input_stager.uploads,
                [
                    (
                        image_path.resolve(),
                        "gs://ocr-staging/vpi-ocr/inputs/images/page-1.png",
                    )
                ],
            )
            self.assertEqual(
                submitter.calls[0]["image_uris"],
                ("gs://ocr-staging/vpi-ocr/inputs/images/page-1.png",),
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


class FakeOcrInputStager:
    def __init__(self) -> None:
        self.uploads: list[tuple[Path, str]] = []

    def upload(self, source: Path, destination_uri: str) -> None:
        self.uploads.append((source, destination_uri))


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


def sample_local_config(root: Path) -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("pub", "Publication"),
        target=LocalTarget(root=str(root), images_prefix="images"),
        source=LocalPdfSource("."),
        explode=ExplodeParams(),
        ocr=OcrConfig(staging_project="project", staging_bucket="ocr-staging"),
        config_toml="local-ocr-test",
    )
