"""Reusable job templates for supported source and OCR flows."""

from vpi_jobs.templates.files_to_ocr import (
    FilesToOcrJobResult,
    FilesToOcrJobTemplate,
    run_files_to_ocr,
)

__all__ = ["FilesToOcrJobResult", "FilesToOcrJobTemplate", "run_files_to_ocr"]
