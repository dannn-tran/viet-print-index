"""Application adapter for the standalone Vision OCR capability."""

from collections.abc import Sequence
from dataclasses import dataclass

from google.cloud import vision
from vpi_ocr import submit_batch
from vpi_ocr.models import OcrBatchSubmission


@dataclass(frozen=True)
class VisionOcrBatchSubmitter:
    """Adapt the package-level Vision function to the job service contract."""

    client: vision.ImageAnnotatorClient

    def submit(
        self,
        image_uris: Sequence[str],
        *,
        output_prefix: str,
        language_hints: Sequence[str],
    ) -> OcrBatchSubmission:
        return submit_batch(
            image_uris,
            gcs_output_prefix=output_prefix,
            language_hints=language_hints,
            client=self.client,
        )
