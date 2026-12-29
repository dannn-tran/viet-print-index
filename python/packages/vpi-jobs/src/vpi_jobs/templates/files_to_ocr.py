"""Submit normalized local images to Vision and sync completed raw output."""

from dataclasses import dataclass
from pathlib import Path

from vpi_jobs.ocr.config import OcrSubmissionSettings, resolve_staging_location
from vpi_jobs.ocr.ports import (
    OcrBatchSubmitter,
    OcrInputStager,
    OcrOutputDownloader,
    OcrOutputReader,
)
from vpi_jobs.ocr.service import (
    OcrJobSubmissionService,
    OcrStatusService,
    OcrStatusSummary,
    OcrSubmissionSummary,
)
from vpi_jobs.ocr.sync import OcrOutputSyncService, OcrOutputSyncSummary
from vpi_jobs.state import PipelineState


@dataclass(frozen=True)
class FilesToOcrJobTemplate:
    """Inputs and local destinations for one OCR workflow pass."""

    settings: OcrSubmissionSettings
    destination: Path
    staging_directory: Path


@dataclass(frozen=True)
class FilesToOcrJobResult:
    submission: OcrSubmissionSummary
    status: OcrStatusSummary
    output_sync: OcrOutputSyncSummary


def run_files_to_ocr(
    template: FilesToOcrJobTemplate,
    state: PipelineState,
    *,
    submitter: OcrBatchSubmitter,
    output_reader: OcrOutputReader,
    output_downloader: OcrOutputDownloader,
    input_stager: OcrInputStager | None = None,
) -> FilesToOcrJobResult:
    """Submit normalized images, check once, then sync outputs already complete.

    The caller owns the injected Vision and GCS capabilities. A pass does not
    wait for pending Vision operations; call again later to check their output.
    """
    submission = OcrJobSubmissionService(
        state,
        template.settings,
        submitter,
        input_stager,
    ).execute()
    status = OcrStatusService(state, output_reader).execute()
    staging = resolve_staging_location(
        template.settings.target, template.settings.ocr
    )
    output_sync = OcrOutputSyncService(
        state,
        staging,
        template.destination,
        template.staging_directory,
        output_downloader,
    ).execute()
    return FilesToOcrJobResult(submission, status, output_sync)
