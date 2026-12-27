"""Configuration values owned by OCR submission and result checking."""

from dataclasses import dataclass

from vie_doc_pipeline.common.models import TargetStorage


DEFAULT_OCR_INPUT_BATCH_SIZE = 100


@dataclass(frozen=True)
class OcrConfig:
    language_hints: tuple[str, ...] = ()


@dataclass(frozen=True)
class OcrSubmissionSettings:
    """Target and language policy required to submit OCR work."""

    target: TargetStorage
    ocr: OcrConfig


@dataclass(frozen=True)
class OcrStatusSettings:
    """Target required to look for completed OCR output."""

    target: TargetStorage
