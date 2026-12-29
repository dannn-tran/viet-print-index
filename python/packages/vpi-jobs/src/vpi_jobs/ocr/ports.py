"""Application-owned ports for OCR infrastructure."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol


class OcrBatchSubmissionResult(Protocol):
    """Remote operation identity returned after submitting an OCR batch."""

    @property
    def operation_name(self) -> str: ...


class OcrBatchSubmitter(Protocol):
    """Capability for submitting OCR batches and returning their identity."""

    def submit(
        self,
        image_uris: Sequence[str],
        *,
        output_prefix: str,
        language_hints: Sequence[str],
    ) -> OcrBatchSubmissionResult: ...


class OcrOutputReader(Protocol):
    """Capability for finding output objects for a set of GCS prefixes."""

    def list_outputs(
        self, output_prefixes: Sequence[str]
    ) -> Mapping[str, Sequence[str]]: ...


class OcrOutputDownloader(Protocol):
    """Capability for downloading one completed OCR output object."""

    def download(self, uri: str, destination: Path) -> None: ...


class OcrInputStager(Protocol):
    """Capability for temporarily uploading a local OCR input image."""

    def upload(self, source: Path, destination_uri: str) -> None: ...
