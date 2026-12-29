"""Synchronize completed raw OCR output from temporary GCS staging."""

from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath
import shutil
from tempfile import TemporaryDirectory, mkstemp

from vpi_jobs.ocr.config import OcrStagingLocation
from vpi_jobs.ocr.ports import OcrOutputDownloader
from vpi_jobs.state import PipelineState


@dataclass(frozen=True)
class OcrOutputSyncSummary:
    downloaded: int
    already_present: int
    paths: tuple[Path, ...]


@dataclass(frozen=True)
class OcrOutputSyncService:
    """Copy completed raw JSON files to local durable storage."""

    state: PipelineState
    staging: OcrStagingLocation
    destination: Path
    staging_directory: Path
    downloader: OcrOutputDownloader

    def execute(self) -> OcrOutputSyncSummary:
        destination_root = self.destination.expanduser().resolve()
        staging_root = self.staging_directory.expanduser().resolve()
        if (
            destination_root == staging_root
            or destination_root in staging_root.parents
            or staging_root in destination_root.parents
        ):
            raise ValueError("staging_directory must be separate from destination")
        output_uris = tuple(
            dict.fromkeys(
                uri
                for asset_state in self.state.asset_states_with_event(
                    "ocr_output_available"
                )
                for uri in asset_state.output_uris
            )
        )
        paths: list[Path] = []
        downloaded = already_present = 0
        for uri in output_uris:
            relative_path = _output_path(uri, self.staging)
            destination = destination_root / Path(*relative_path.parts)
            if destination.exists():
                already_present += 1
                paths.append(destination)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            staging_root.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=staging_root) as temporary_directory:
                staged_path = Path(temporary_directory) / relative_path.name
                self.downloader.download(uri, staged_path)
                _publish(staged_path, destination)
            downloaded += 1
            paths.append(destination)
        return OcrOutputSyncSummary(downloaded, already_present, tuple(paths))


def _output_path(uri: str, staging: OcrStagingLocation) -> PurePosixPath:
    from urllib.parse import urlparse

    parsed = urlparse(uri)
    if parsed.scheme != "gs" or parsed.netloc != staging.bucket:
        raise ValueError(f"OCR output URI must use bucket {staging.bucket!r}: {uri!r}")
    object_path = PurePosixPath(parsed.path.lstrip("/"))
    output_prefix = PurePosixPath(staging.output_prefix)
    if not object_path.is_relative_to(output_prefix):
        raise ValueError(
            f"OCR output URI is outside the configured output prefix: {uri!r}"
        )
    relative_path = object_path.relative_to(output_prefix)
    if not relative_path.parts or any(
        part in {".", ".."} for part in relative_path.parts
    ):
        raise ValueError(f"OCR output URI has an unsafe object path: {uri!r}")
    durable_prefix = PurePosixPath(staging.durable_output_prefix)
    if durable_prefix.is_absolute() or any(
        part in {".", ".."} for part in durable_prefix.parts
    ):
        raise ValueError("durable OCR output prefix must be a safe relative path")
    return PurePosixPath(*durable_prefix.parts, *relative_path.parts)


def _publish(staged_path: Path, destination: Path) -> None:
    """Publish a complete staged file, using atomic replace on the target volume."""
    descriptor, temporary_name = mkstemp(
        prefix=f".{destination.name}.", suffix=".partial", dir=destination.parent
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        shutil.copyfile(staged_path, temporary_path)
        os.replace(temporary_path, destination)
    finally:
        temporary_path.unlink(missing_ok=True)
