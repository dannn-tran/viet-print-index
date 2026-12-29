from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from vpi_jobs.common.config import (
    LocalPdfSource,
    LocalTarget,
    PipelineConfig,
    PublicationConfig,
)
from vpi_jobs.images.config import ExplodeParams
from vpi_jobs.ledger.events import image_normalized
from vpi_jobs.ocr.config import OcrConfig
from vpi_jobs.state import PipelineState
from vpi_jobs.templates.files_to_ocr import (
    FilesToOcrJobTemplate,
    run_files_to_ocr,
)
from vpi_contracts.assets import ImageAsset


class FilesToOcrJobTests(unittest.TestCase):
    def test_completed_batch_is_synced__then_returns_all_stage_summaries(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            asset = sample_image_asset()
            local_image = root / asset.target_path
            local_image.parent.mkdir(parents=True)
            local_image.write_bytes(b"image")
            config = sample_config(root)
            state = PipelineState.open(root / "state.jsonl", config)
            state.record(image_normalized(asset))
            staging = FakeOcrStagingClient()
            submitter = FakeOcrSubmitter()
            template = FilesToOcrJobTemplate(
                config.ocr_submission,
                destination=root / "archive",
                staging_directory=root / "tmp-staging",
            )

            result = run_files_to_ocr(
                template,
                state,
                submitter=submitter,
                output_reader=staging,
                output_downloader=staging,
                input_stager=staging,
            )

            self.assertEqual(result.submission.submitted, 1)
            self.assertEqual((result.status.completed, result.status.pending), (1, 0))
            self.assertEqual(
                (result.output_sync.downloaded, result.output_sync.already_present),
                (1, 0),
            )
            self.assertEqual(
                staging.uploads,
                [
                    (
                        local_image.resolve(),
                        "gs://ocr-staging/vpi-ocr/inputs/images/page-1.png",
                    )
                ],
            )
            self.assertEqual(
                submitter.calls[0][0],
                ("gs://ocr-staging/vpi-ocr/inputs/images/page-1.png",),
            )
            self.assertEqual(len(staging.listed_prefixes), 1)
            synced_path = result.output_sync.paths[0]
            self.assertEqual(synced_path.read_bytes(), b'{"raw": true}')
            self.assertEqual(
                synced_path.relative_to((root / "archive").resolve()).parts[:2],
                ("ocr", "jobs"),
            )

    def test_pending_batch_is_reported__then_sync_is_empty(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            config = sample_config(root)
            asset = sample_image_asset()
            image_path = root / asset.target_path
            image_path.parent.mkdir(parents=True)
            image_path.write_bytes(b"image")
            state = PipelineState.open(root / "state.jsonl", config)
            state.record(image_normalized(asset))
            staging = FakeOcrStagingClient(complete_outputs=False)

            result = run_files_to_ocr(
                FilesToOcrJobTemplate(
                    config.ocr_submission, root / "archive", root / "tmp-staging"
                ),
                state,
                submitter=FakeOcrSubmitter(),
                output_reader=staging,
                output_downloader=staging,
                input_stager=staging,
            )

            self.assertEqual((result.status.completed, result.status.pending), (0, 1))
            self.assertEqual(result.output_sync.downloaded, 0)
            self.assertEqual(staging.downloads, [])


class FakeOcrSubmitter:
    def __init__(self) -> None:
        self.calls: list[tuple[tuple[str, ...], str, tuple[str, ...]]] = []

    def submit(
        self,
        image_uris: Sequence[str],
        *,
        output_prefix: str,
        language_hints: Sequence[str],
    ) -> "FakeOcrSubmission":
        self.calls.append((tuple(image_uris), output_prefix, tuple(language_hints)))
        return FakeOcrSubmission("projects/project/operations/op-1")


@dataclass(frozen=True)
class FakeOcrSubmission:
    operation_name: str


class FakeOcrStagingClient:
    def __init__(self, *, complete_outputs: bool = True) -> None:
        self.complete_outputs = complete_outputs
        self.uploads: list[tuple[Path, str]] = []
        self.listed_prefixes: list[tuple[str, ...]] = []
        self.downloads: list[tuple[str, Path]] = []

    def upload(self, source: Path, destination_uri: str) -> None:
        self.uploads.append((source, destination_uri))

    def list_outputs(self, output_prefixes: Sequence[str]) -> Mapping[str, Sequence[str]]:
        prefixes = tuple(output_prefixes)
        self.listed_prefixes.append(prefixes)
        if not self.complete_outputs:
            return {prefix: () for prefix in prefixes}
        return {prefix: (f"{prefix}result.json",) for prefix in prefixes}

    def download(self, uri: str, destination: Path) -> None:
        self.downloads.append((uri, destination))
        destination.write_bytes(b'{"raw": true}')


def sample_config(root: Path) -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("pub", "Publication"),
        target=LocalTarget(root=str(root), images_prefix="images"),
        source=LocalPdfSource("."),
        explode=ExplodeParams(),
        ocr=OcrConfig(staging_project="project", staging_bucket="ocr-staging"),
        config_toml="files-to-ocr-test",
    )


def sample_image_asset() -> ImageAsset:
    return ImageAsset(
        "pub", "issue", "page-1", "https://example.test/page-1.png", "images/page-1.png"
    )
