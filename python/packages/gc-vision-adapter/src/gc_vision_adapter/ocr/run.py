import itertools
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from google.api_core.client_options import ClientOptions
from google.api_core import exceptions as google_exceptions
from google.api_core import operation
from google.cloud import storage
from google.cloud import vision


logger = logging.getLogger(__name__)


DEFAULT_OCR_INPUT_EXTENSIONS = ("png", "jpg", "jpeg", "tiff", "tif")
DEFAULT_OCR_INPUT_BATCH_SIZE = 100
DEFAULT_OCR_OUTPUT_BATCH_SIZE = 20
DEFAULT_OCR_BATCH_PROCESS_TIMEOUT_SECONDS = 900


@dataclass(frozen=True)
class RunBatchOcrCommand:
    input_bucket: str
    input_file_prefix: str
    output_bucket: str
    output_prefix: str
    input_file_extensions: tuple[str, ...] = DEFAULT_OCR_INPUT_EXTENSIONS
    input_batch_size: int = DEFAULT_OCR_INPUT_BATCH_SIZE
    output_batch_size: int = DEFAULT_OCR_OUTPUT_BATCH_SIZE
    language_hints: tuple[str, ...] = ()
    batch_process_timeout_seconds: int = DEFAULT_OCR_BATCH_PROCESS_TIMEOUT_SECONDS

    def __post_init__(self) -> None:
        if not self.input_bucket:
            raise ValueError("input_bucket must not be empty")
        if not self.output_bucket:
            raise ValueError("output_bucket must not be empty")
        if not self.output_prefix:
            raise ValueError("output_prefix must not be empty")
        if self.input_batch_size < 1:
            raise ValueError("input_batch_size must be at least one")
        if self.output_batch_size < 1:
            raise ValueError("output_batch_size must be at least one")
        if self.batch_process_timeout_seconds < 1:
            raise ValueError("batch_process_timeout_seconds must be at least one")


@dataclass(frozen=True)
class SubmittedOcrBatch:
    submission_id: str
    operation_name: str
    input_uris: tuple[str, ...]
    output_prefix: str


def batch_ocr(project_id: str, cmd: RunBatchOcrCommand) -> None:
    storage_client = storage.Client(project=project_id)
    try:
        image_uris = tuple(
            f"gs://{cmd.input_bucket}/{blob.name}"
            for blob in storage_client.list_blobs(
                cmd.input_bucket, prefix=cmd.input_file_prefix
            )
            if not cmd.input_file_extensions
            or blob.name.lower().endswith(cmd.input_file_extensions)
        )
    finally:
        storage_client.close()

    vision_client = vision.ImageAnnotatorClient(
        client_options=ClientOptions(quota_project_id=project_id)
    )
    try:
        output_uri = f"gs://{cmd.output_bucket}/{cmd.output_prefix}".rstrip("/")
        ocr_ops: list[tuple[int, operation.Operation]] = [
            (
                i,
                _submit_ocr_batch(
                    vision_client,
                    i,
                    chunk,
                    output_uri,
                    cmd.output_batch_size,
                    cmd.language_hints,
                ),
            )
            for i, chunk in enumerate(
                itertools.batched(image_uris, cmd.input_batch_size)
            )
        ]
        logger.info(
            "All %s batches submitted (%s images total). Waiting...",
            len(ocr_ops),
            len(image_uris),
        )

        failed_batches: list[int] = []
        for i, ocr_op in ocr_ops:
            try:
                ocr_op.result(timeout=cmd.batch_process_timeout_seconds)
                logger.info("Batch %s completed", i)
            except (google_exceptions.GoogleAPIError, TimeoutError) as error:
                logger.error("Batch %s failed: %s", i, error)
                failed_batches.append(i)

        if failed_batches:
            logger.warning("Done with errors. Failed batches: %s", failed_batches)
        else:
            logger.info("All batches completed successfully.")
    finally:
        vision_client.close()


def submit_ocr_batches(
    project_id: str,
    cmd: RunBatchOcrCommand,
    image_uris: Sequence[str],
    *,
    submission_ids: Sequence[str] | None = None,
) -> list[SubmittedOcrBatch]:
    """Submit OCR operations without blocking for completion.

    Callers persist the returned job IDs and output prefixes, then reconcile
    completion later. A unique output directory prevents concurrent runs from
    overwriting or confusing each other's results.
    """
    chunks = list(itertools.batched(tuple(image_uris), cmd.input_batch_size))
    if submission_ids is not None and len(submission_ids) != len(chunks):
        raise ValueError("submission_ids must contain one id for each OCR batch")
    vision_client = vision.ImageAnnotatorClient(
        client_options=ClientOptions(quota_project_id=project_id)
    )
    try:
        base_output_uri = f"gs://{cmd.output_bucket}/{cmd.output_prefix}".rstrip("/")
        submitted: list[SubmittedOcrBatch] = []
        for batch_id, chunk in enumerate(chunks):
            submission_id = (
                submission_ids[batch_id]
                if submission_ids is not None
                else uuid.uuid4().hex
            )
            output_prefix = f"{base_output_uri}/jobs/{submission_id}/batch_{batch_id}/"
            operation_resource = _submit_ocr_batch(
                vision_client,
                batch_id,
                chunk,
                output_prefix.removesuffix(f"/batch_{batch_id}/"),
                cmd.output_batch_size,
                cmd.language_hints,
            )
            operation_name = operation_resource.name
            logger.info(
                "Submitted OCR operation %s (%s images) → %s",
                operation_name,
                len(chunk),
                output_prefix,
            )
            submitted.append(
                SubmittedOcrBatch(submission_id, operation_name, chunk, output_prefix)
            )
        return submitted
    finally:
        vision_client.close()


def _submit_ocr_batch(
    vision_client: vision.ImageAnnotatorClient,
    batch_id: int,
    input_uris: tuple[str, ...],
    output_uri: str,
    output_batch_size: int,
    language_hints: tuple[str, ...],
) -> operation.Operation:
    batch_output_uri = f"{output_uri}/batch_{batch_id}/"
    op = vision_client.async_batch_annotate_images(
        requests=[
            vision.AnnotateImageRequest(
                image=vision.Image(source=vision.ImageSource(image_uri=uri)),
                features=[
                    vision.Feature(type=vision.Feature.Type.DOCUMENT_TEXT_DETECTION)
                ],
                image_context=vision.ImageContext(language_hints=language_hints),
            )
            for uri in input_uris
        ],
        output_config=vision.OutputConfig(
            gcs_destination=vision.GcsDestination(uri=batch_output_uri),
            batch_size=output_batch_size,
        ),
    )

    logger.info(
        "Submitted batch %s (%s images) → %s",
        batch_id,
        len(input_uris),
        batch_output_uri,
    )

    return op
