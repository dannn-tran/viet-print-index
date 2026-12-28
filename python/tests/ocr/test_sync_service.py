import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from vpi_jobs.common.config import (
    GcsTarget,
    LocalPdfSource,
    PipelineConfig,
    PublicationConfig,
)
from vpi_jobs.images.config import ExplodeParams
from vpi_jobs.ledger.events import ocr_output_available, source_discovered
from vpi_jobs.ocr.config import OcrConfig, OcrStagingLocation
from vpi_jobs.ocr.sync import OcrOutputSyncService
from vpi_jobs.state import PipelineState
from vpi_contracts.assets import ImageAsset


class OcrOutputSyncServiceTests(unittest.TestCase):
    def test_completed_outputs_are_staged_then_published__then_preserves_object_paths(
        self,
    ) -> None:
        asset = sample_image_asset()
        uri = "gs://bucket/ocr/jobs/job-1/batch_0/output-1.json"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = open_state(root, asset, uri)
            storage = FakeOcrOutputStorage()
            destination = root / "external-drive"
            staging = root / "separate-staging"

            summary = OcrOutputSyncService(
                state,
                sample_staging(),
                destination,
                staging,
                storage,
            ).execute()

            expected = destination.resolve() / "ocr/jobs/job-1/batch_0/output-1.json"
            self.assertEqual((summary.downloaded, summary.already_present), (1, 0))
            self.assertEqual(summary.paths, (expected,))
            self.assertEqual(expected.read_bytes(), b'{"raw": true}')
            self.assertEqual(len(storage.downloads), 1)
            self.assertEqual(storage.downloads[0][0], uri)
            self.assertIn(staging.resolve(), storage.downloads[0][1].parents)
            self.assertNotIn(destination.resolve(), storage.downloads[0][1].parents)
            self.assertTrue(staging.is_dir())
            self.assertEqual(tuple(path.name for path in staging.iterdir()), ())
            self.assertFalse((destination / ".vpi-staging").exists())

    def test_existing_output_is_left_in_place__then_skips_download(self) -> None:
        asset = sample_image_asset()
        uri = "gs://bucket/ocr/jobs/job-1/output-1.json"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = open_state(root, asset, uri)
            destination = root / "archive"
            existing = destination / "ocr/jobs/job-1/output-1.json"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b"existing")
            storage = FakeOcrOutputStorage()

            summary = OcrOutputSyncService(
                state,
                sample_staging(),
                destination,
                root / "staging",
                storage,
            ).execute()

            self.assertEqual((summary.downloaded, summary.already_present), (0, 1))
            self.assertEqual(existing.read_bytes(), b"existing")
            self.assertEqual(storage.downloads, [])

    def test_output_from_another_bucket_is_rejected__then_writes_nothing(self) -> None:
        asset = sample_image_asset()
        uri = "gs://other-bucket/ocr/output.json"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = open_state(root, asset, uri)
            destination = root / "archive"

            with self.assertRaisesRegex(ValueError, "bucket"):
                OcrOutputSyncService(
                    state,
                    sample_staging(),
                    destination,
                    root / "staging",
                    FakeOcrOutputStorage(),
                ).execute()

            self.assertFalse(destination.exists())

    def test_download_fails__then_does_not_publish_a_partial_file(self) -> None:
        asset = sample_image_asset()
        uri = "gs://bucket/ocr/jobs/job-1/output-1.json"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = open_state(root, asset, uri)
            destination = root / "archive"
            storage = FakeOcrOutputStorage(error=OSError("transfer failed"))

            with self.assertRaisesRegex(OSError, "transfer failed"):
                OcrOutputSyncService(
                    state,
                    sample_staging(),
                    destination,
                    root / "staging",
                    storage,
                ).execute()

            self.assertFalse((destination / "ocr/jobs/job-1/output-1.json").exists())
            self.assertEqual(tuple((root / "staging").iterdir()), ())

    def test_staging_directory_is_inside_destination__then_rejects_before_download(
        self,
    ) -> None:
        asset = sample_image_asset()
        uri = "gs://bucket/ocr/jobs/job-1/output-1.json"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = open_state(root, asset, uri)
            destination = root / "archive"
            storage = FakeOcrOutputStorage()

            with self.assertRaisesRegex(ValueError, "separate from destination"):
                OcrOutputSyncService(
                    state,
                    sample_staging(),
                    destination,
                    destination / ".staging",
                    storage,
                ).execute()

            self.assertEqual(storage.downloads, [])

    def test_local_gcs_prefix_is_removed__then_uses_durable_ocr_prefix(self) -> None:
        asset = sample_image_asset()
        uri = "gs://bucket/vie-doc/outputs/jobs/job-1/result.json"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = open_state(root, asset, uri)
            destination = root / "archive"
            storage = FakeOcrOutputStorage()

            summary = OcrOutputSyncService(
                state,
                OcrStagingLocation(
                    "project", "bucket", "vie-doc/inputs", "vie-doc/outputs", "ocr"
                ),
                destination,
                root / "staging",
                storage,
            ).execute()

            self.assertEqual(
                summary.paths,
                (destination.resolve() / "ocr/jobs/job-1/result.json",),
            )


class FakeOcrOutputStorage:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.downloads: list[tuple[str, Path]] = []

    def list_outputs(self, project_id: str, output_prefixes: tuple[str, ...]):
        return {prefix: () for prefix in output_prefixes}

    def download(self, uri: str, destination: Path) -> None:
        self.downloads.append((uri, destination))
        if self.error:
            destination.write_bytes(b"partial")
            raise self.error
        destination.write_bytes(b'{"raw": true}')


def open_state(root: Path, asset: ImageAsset, output_uri: str) -> PipelineState:
    state = PipelineState.open(root / "state.jsonl", sample_config())
    state.record(source_discovered(asset))
    state.record(ocr_output_available([asset.key], output_uris=[output_uri])[0])
    return state


def sample_config() -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("pub", "Publication"),
        target=sample_target(),
        source=LocalPdfSource("."),
        explode=ExplodeParams(),
        ocr=OcrConfig(),
        config_toml="sync-test",
    )


def sample_target() -> GcsTarget:
    return GcsTarget("project", "bucket", "pdf", "images", "ocr")


def sample_staging() -> OcrStagingLocation:
    return OcrStagingLocation("project", "bucket", "ocr/inputs", "ocr", "ocr")


def sample_image_asset() -> ImageAsset:
    return ImageAsset(
        "pub", "issue", "001", "https://example.test/1.png", "images/1.png"
    )
