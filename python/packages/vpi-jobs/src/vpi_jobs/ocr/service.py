"""Submit and check asynchronous OCR jobs for image assets."""

from dataclasses import dataclass
from itertools import batched, islice
from pathlib import Path, PurePosixPath
from uuid import uuid4

from vpi_jobs.common.models import GcsTarget, LocalTarget
from vpi_jobs.ledger.events import (
    ocr_job_submitted,
    ocr_output_available,
    ocr_submission_started,
)
from vpi_jobs.ocr.config import (
    DEFAULT_OCR_INPUT_BATCH_SIZE,
    OcrStatusSettings,
    OcrSubmissionSettings,
    resolve_staging_location,
)
from vpi_jobs.ocr.ports import OcrBatchSubmitter, OcrInputStager, OcrOutputReader
from vpi_jobs.state import PipelineState
from vpi_contracts.assets import ImageAsset


@dataclass(frozen=True)
class OcrStatusSummary:
    completed: int = 0
    pending: int = 0


@dataclass(frozen=True)
class OcrSubmissionSummary:
    submitted: int = 0


class OcrSubmissionNeedsReconciliation(RuntimeError):
    """A prior submission may have reached Vision but has no confirmed response."""

    def __init__(self, asset_keys: tuple[str, ...]) -> None:
        super().__init__(
            "OCR submission outcome is unknown for assets: " + ", ".join(asset_keys)
        )
        self.asset_keys = asset_keys


@dataclass(frozen=True)
class OcrJobSubmissionService:
    """Submit OCR jobs for normalized image assets."""

    state: PipelineState
    settings: OcrSubmissionSettings
    submitter: OcrBatchSubmitter
    input_stager: OcrInputStager | None = None

    def execute(self, max_items: int | None = None) -> OcrSubmissionSummary:
        staging = resolve_staging_location(self.settings.target, self.settings.ocr)
        uncertain = tuple(
            item.asset.key
            for item in self.state.asset_states_with_event("ocr_submission_started")
            if isinstance(item.asset, ImageAsset)
        )
        if uncertain:
            raise OcrSubmissionNeedsReconciliation(uncertain)
        assets = list(
            islice(
                (
                    item.asset
                    for item in self.state.asset_states_with_event("image_normalized")
                    if isinstance(item.asset, ImageAsset)
                ),
                max_items,
            )
        )
        if not assets:
            return OcrSubmissionSummary()

        uri_to_asset: dict[str, ImageAsset] = {}
        for asset in assets:
            if isinstance(self.settings.target, GcsTarget):
                image_uri = f"gs://{staging.bucket}/{asset.target_path}"
            else:
                if self.input_stager is None:
                    raise ValueError("local OCR inputs require an input stager")
                source = _local_image_path(self.settings.target, asset.target_path)
                object_name = f"{staging.input_prefix}/{asset.target_path}"
                image_uri = f"gs://{staging.bucket}/{object_name}"
                self.input_stager.upload(source, image_uri)
            uri_to_asset[image_uri] = asset
        asset_by_uri = uri_to_asset
        for chunk in batched(tuple(asset_by_uri), DEFAULT_OCR_INPUT_BATCH_SIZE):
            submission_id = uuid4().hex
            output_prefix = f"gs://{staging.bucket}/{staging.output_prefix}/jobs/{submission_id}/batch_0/"
            asset_keys = [asset_by_uri[uri].key for uri in chunk]
            for event in ocr_submission_started(
                asset_keys,
                submission_id=submission_id,
                output_prefix=output_prefix,
            ):
                self.state.record(event)
            submission = self.submitter.submit(
                chunk,
                output_prefix=output_prefix,
                language_hints=self.settings.ocr.language_hints,
            )
            for event in ocr_job_submitted(
                asset_keys,
                operation_name=submission.operation_name,
                output_prefix=output_prefix,
            ):
                self.state.record(event)
        return OcrSubmissionSummary(submitted=len(assets))


@dataclass(frozen=True)
class OcrStatusService:
    """Check durable storage for completed OCR results."""

    state: PipelineState
    settings: OcrStatusSettings
    output_reader: OcrOutputReader

    def execute(self) -> OcrStatusSummary:
        """Check for OCR results in GCS and return completed and pending image counts."""
        staging = resolve_staging_location(self.settings.target, self.settings.ocr)
        by_output_prefix: dict[str, list[str]] = {}
        for state in self.state.asset_states():
            identifier = state.operation_name or state.submission_id
            if (
                state.event in {"ocr_submission_started", "ocr_job_submitted"}
                and identifier
                and state.output_prefix
                and state.asset is not None
            ):
                by_output_prefix.setdefault(state.output_prefix, []).append(
                    state.asset.key
                )
        if not by_output_prefix:
            return OcrStatusSummary()
        outputs_by_prefix = self.output_reader.list_outputs(
            staging.project, tuple(by_output_prefix)
        )
        completed = pending = 0
        for output_prefix, asset_keys in by_output_prefix.items():
            output_uris = outputs_by_prefix.get(output_prefix, ())
            if output_uris:
                for event in ocr_output_available(
                    asset_keys, output_uris=list(output_uris)
                ):
                    self.state.record(event)
                completed += len(asset_keys)
            else:
                pending += len(asset_keys)
        return OcrStatusSummary(completed, pending)


def _local_image_path(target: LocalTarget, target_path: str) -> Path:
    relative_path = PurePosixPath(target_path)
    if not relative_path.parts or any(
        part in {"", ".", ".."} for part in relative_path.parts
    ):
        raise ValueError(f"OCR image path is unsafe: {target_path!r}")
    root = Path(target.root).expanduser().resolve()
    image_path = (root / Path(*relative_path.parts)).resolve()
    if image_path != root and root not in image_path.parents:
        raise ValueError(f"OCR image path escapes local target: {target_path!r}")
    return image_path
