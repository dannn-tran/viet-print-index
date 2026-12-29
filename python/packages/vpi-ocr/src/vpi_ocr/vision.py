"""Google Cloud Vision batch submission and status operations."""

import logging
from collections.abc import Sequence

from google.cloud import vision

from vpi_ocr.models import (
    OcrBatchSubmission,
    OperationCompleted,
    OperationFailed,
    OperationPending,
    OperationStatus,
)

logger = logging.getLogger(__name__)

DEFAULT_OUTPUT_BATCH_SIZE = 20


def submit_batch(
    image_uris: Sequence[str],
    *,
    gcs_output_prefix: str,
    language_hints: Sequence[str] = (),
    client: vision.ImageAnnotatorClient,
) -> OcrBatchSubmission:
    """Submit one batch and return its remote operation name when accepted."""
    if not image_uris:
        raise ValueError("image_uris must contain at least one URI")
    if not gcs_output_prefix:
        raise ValueError("gcs_output_prefix must not be empty")

    requests = tuple(
        vision.AnnotateImageRequest(
            image=vision.Image(source=vision.ImageSource(image_uri=image_uri)),
            features=[vision.Feature(type=vision.Feature.Type.DOCUMENT_TEXT_DETECTION)],
            image_context=vision.ImageContext(language_hints=language_hints),
        )
        for image_uri in image_uris
    )
    operation = client.async_batch_annotate_images(
        requests=requests,
        output_config=vision.OutputConfig(
            gcs_destination=vision.GcsDestination(uri=gcs_output_prefix),
            batch_size=DEFAULT_OUTPUT_BATCH_SIZE,
        ),
        # Submission is not idempotent. The caller must reconcile an ambiguous
        # outcome before attempting another submission.
        retry=None,
    )
    logger.info(
        "Submitted OCR operation %s (%s images) to %s",
        operation.name,
        len(image_uris),
        gcs_output_prefix,
    )
    return OcrBatchSubmission(operation.name)


def get_operation_status(
    operation_name: str,
    *,
    client: vision.ImageAnnotatorClient,
) -> OperationStatus:
    """Fetch the current status of a previously submitted Vision operation."""
    if not operation_name:
        raise ValueError("operation_name must not be empty")

    operation = client.get_operation(request={"name": operation_name}, retry=None)
    if not operation.done:
        return OperationPending(operation_name)
    if operation.HasField("error"):
        return OperationFailed(
            operation_name,
            error_code=operation.error.code,
            error_message=operation.error.message,
        )
    return OperationCompleted(operation_name)
