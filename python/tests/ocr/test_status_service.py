import unittest
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

from vie_doc_pipeline.common.config import (
    GcsTarget,
    LocalPdfSource,
    PipelineConfig,
    PublicationConfig,
)
from vie_doc_pipeline.images.config import ExplodeParams
from vie_doc_pipeline.ledger.events import ocr_job_submitted, source_discovered
from vie_doc_pipeline.ocr.config import OcrConfig
from vie_doc_pipeline.ocr.service import OcrStatusService
from vie_doc_pipeline.state import PipelineState
from vpi_contracts.assets import ImageAsset


class OcrStatusServiceTests(unittest.TestCase):
    def test_execute_reports_pending_when_reader_finds_no_outputs(self) -> None:
        config = sample_gcs_config()
        asset = sample_image_asset()
        reader = FakeOcrOutputReader()
        with TemporaryDirectory() as directory:
            state = PipelineState.open(Path(directory) / "state.jsonl", config)
            state.record(source_discovered(asset))
            state.record(
                ocr_job_submitted(
                    [asset.key],
                    operation_name="projects/project/locations/us/operations/job-1",
                    output_prefix="gs://bucket/ocr/jobs/submission-1/batch_0/",
                )[0]
            )

            summary = OcrStatusService(state, config.ocr_status, reader).execute()

        self.assertEqual((summary.completed, summary.pending), (0, 1))
        self.assertEqual(
            reader.calls,
            [
                (
                    "project",
                    ("gs://bucket/ocr/jobs/submission-1/batch_0/",),
                )
            ],
        )


class FakeOcrOutputReader:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def list_outputs(
        self, project_id: str, output_prefixes: Sequence[str]
    ) -> dict[str, tuple[str, ...]]:
        prefixes = tuple(output_prefixes)
        self.calls.append((project_id, prefixes))
        return {prefix: () for prefix in prefixes}


def sample_gcs_config() -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("pub", "Publication"),
        target=GcsTarget("project", "bucket", "pub/pdf", "pub/images", "pub/ocr"),
        source=LocalPdfSource("."),
        explode=ExplodeParams(),
        ocr=OcrConfig(),
        config_toml="ocr-status-test",
    )


def sample_image_asset() -> ImageAsset:
    return ImageAsset(
        "pub", "issue", "001", "https://example.test/001.jpg", "pub/images/001.jpg"
    )
