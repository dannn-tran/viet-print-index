"""Values returned by the public OCR operations."""

from dataclasses import dataclass
from typing import TypeAlias


@dataclass(frozen=True)
class OcrBatchSubmission:
    """The Vision operation identifier returned after batch acceptance."""

    operation_name: str


@dataclass(frozen=True)
class OperationPending:
    """The Vision operation has not finished."""

    operation_name: str


@dataclass(frozen=True)
class OperationCompleted:
    """The Vision operation finished successfully."""

    operation_name: str


@dataclass(frozen=True)
class OperationFailed:
    """The Vision operation finished with an error."""

    operation_name: str
    error_code: int
    error_message: str


OperationStatus: TypeAlias = OperationPending | OperationCompleted | OperationFailed
