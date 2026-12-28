"""Configuration values owned by OCR submission and result checking."""

from dataclasses import dataclass
from pathlib import PurePosixPath

from vpi_jobs.common.models import GcsTarget, LocalTarget, TargetStorage


DEFAULT_OCR_INPUT_BATCH_SIZE = 100


@dataclass(frozen=True)
class OcrConfig:
    language_hints: tuple[str, ...] = ()
    staging_project: str | None = None
    staging_bucket: str | None = None
    staging_prefix: str = "vpi-ocr"


@dataclass(frozen=True)
class OcrStagingLocation:
    project: str
    bucket: str
    input_prefix: str
    output_prefix: str
    durable_output_prefix: str


def resolve_staging_location(
    target: TargetStorage, ocr: OcrConfig
) -> OcrStagingLocation:
    """Resolve temporary Vision storage from the selected target variant."""
    match target:
        case GcsTarget():
            return OcrStagingLocation(
                project=target.project,
                bucket=target.bucket,
                input_prefix=f"{target.ocr_output_prefix}/inputs",
                output_prefix=target.ocr_output_prefix,
                durable_output_prefix=target.ocr_output_prefix,
            )
        case LocalTarget():
            if not ocr.staging_project:
                raise ValueError("ocr.staging_project is required for a local target")
            if not ocr.staging_bucket:
                raise ValueError("ocr.staging_bucket is required for a local target")
            if not ocr.staging_prefix:
                raise ValueError("ocr.staging_prefix must not be empty")
            prefix = ocr.staging_prefix.strip("/")
            prefix_path = PurePosixPath(prefix)
            if not prefix or any(part in {".", ".."} for part in prefix_path.parts):
                raise ValueError("ocr.staging_prefix must be a safe relative path")
            return OcrStagingLocation(
                project=ocr.staging_project,
                bucket=ocr.staging_bucket,
                input_prefix=f"{prefix}/inputs",
                output_prefix=f"{prefix}/outputs",
                durable_output_prefix=target.ocr_output_prefix,
            )


@dataclass(frozen=True)
class OcrSubmissionSettings:
    """Target and language policy required to submit OCR work."""

    target: TargetStorage
    ocr: OcrConfig


@dataclass(frozen=True)
class OcrStatusSettings:
    """Target required to look for completed OCR output."""

    target: TargetStorage
    ocr: OcrConfig
