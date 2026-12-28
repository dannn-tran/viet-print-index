"""Temporary Google Cloud Storage access for Vision OCR input and output."""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
import subprocess
from typing import Protocol
from urllib.parse import urlparse

from google.cloud import storage


class OcrOutputStorage(Protocol):
    """GCS operations needed to find and download raw OCR output objects."""

    def list_outputs(
        self, project_id: str, output_prefixes: Sequence[str]
    ) -> Mapping[str, Sequence[str]]: ...

    def download(self, uri: str, destination: Path) -> None: ...


class GoogleCloudOcrStorage:
    """List outputs with the GCS client and transfer files with the CLI."""

    def __init__(self, project_id: str) -> None:
        self._project_id = project_id
        self._client = storage.Client(project=project_id)

    def list_outputs(
        self, project_id: str, output_prefixes: Sequence[str]
    ) -> Mapping[str, Sequence[str]]:
        del project_id  # The client was created for the configured project.
        outputs: dict[str, tuple[str, ...]] = {}
        for prefix in output_prefixes:
            bucket_name, object_prefix = _parse_gcs_uri(prefix)
            blobs = self._client.list_blobs(bucket_name, prefix=object_prefix)
            outputs[prefix] = tuple(f"gs://{bucket_name}/{blob.name}" for blob in blobs)
        return outputs

    def download(self, uri: str, destination: Path) -> None:
        subprocess.run(
            [
                "gcloud",
                "--project",
                self._project_id,
                "storage",
                "cp",
                uri,
                str(destination),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def upload(self, source: Path, destination_uri: str) -> None:
        subprocess.run(
            [
                "gcloud",
                "--project",
                self._project_id,
                "storage",
                "cp",
                str(source),
                destination_uri,
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def close(self) -> None:
        self._client.close()


@contextmanager
def open_gcs_ocr_storage(
    project_id: str,
) -> Iterator[GoogleCloudOcrStorage]:
    """Provide the CLI-backed GCS capability at a workflow boundary."""
    storage_client = GoogleCloudOcrStorage(project_id)
    try:
        yield storage_client
    finally:
        storage_client.close()


def _parse_gcs_uri(uri: str) -> tuple[str, str]:
    parsed = urlparse(uri)
    if parsed.scheme != "gs" or not parsed.netloc:
        raise ValueError(f"Expected a GCS URI, got {uri!r}")
    return parsed.netloc, parsed.path.lstrip("/")
