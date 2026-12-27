"""Submit and check asynchronous OCR jobs for image assets."""

from collections.abc import Generator
from itertools import batched, islice
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import uuid4

from google.cloud import storage

from gc_vision_adapter.ocr.run import RunBatchOcrCommand, submit_ocr_batches
from vie_doc_pipeline.ledger.events import (
    ocr_job_submitted,
    ocr_output_available,
    ocr_submission_started,
)
from vie_doc_pipeline.state import PipelineState
from vpi_contracts.assets import ImageAsset
from vie_doc_pipeline.common.models import GcsTarget
from vie_doc_pipeline.ocr.config import OcrStatusSettings, OcrSubmissionSettings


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

    def execute(self, max_items: int | None = None) -> OcrSubmissionSummary:
        target = _require_gcs_target(self.settings.target)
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

        command = RunBatchOcrCommand(
            input_bucket=target.bucket,
            input_file_prefix=target.images_prefix,
            output_bucket=target.bucket,
            output_prefix=target.ocr_output_prefix,
            language_hints=self.settings.ocr.language_hints,
        )
        uri_to_asset = {
            f"gs://{target.bucket}/{asset.target_path}": asset for asset in assets
        }
        asset_by_uri = uri_to_asset
        for chunk in batched(tuple(asset_by_uri), command.input_batch_size):
            submission_id = uuid4().hex
            output_prefix = f"gs://{target.bucket}/{command.output_prefix}/jobs/{submission_id}/batch_0/"
            asset_keys = [asset_by_uri[uri].key for uri in chunk]
            for event in ocr_submission_started(
                asset_keys,
                submission_id=submission_id,
                output_prefix=output_prefix,
            ):
                self.state.record(event)
            jobs = submit_ocr_batches(
                target.project,
                command,
                chunk,
                submission_ids=(submission_id,),
            )
            for job in jobs:
                for event in ocr_job_submitted(
                    [asset_by_uri[uri].key for uri in job.input_uris],
                    operation_name=job.operation_name,
                    output_prefix=job.output_prefix,
                ):
                    self.state.record(event)
        return OcrSubmissionSummary(submitted=len(assets))


@dataclass(frozen=True)
class OcrStatusService:
    """Check durable storage for completed OCR results."""

    state: PipelineState
    settings: OcrStatusSettings

    def execute(self) -> OcrStatusSummary:
        """Check for OCR results in GCS and return completed and pending image counts."""
        target = _require_gcs_target(self.settings.target)
        with _open_ocr_status_session(self.state, target) as session:
            return session.check()


@dataclass
class _OcrStatusSession:
    state: PipelineState
    client: storage.Client

    def check(self) -> OcrStatusSummary:
        by_job: dict[tuple[str, str], list[str]] = {}
        for state in self.state.asset_states():
            identifier = state.operation_name or state.submission_id
            if (
                state.event in {"ocr_submission_started", "ocr_job_submitted"}
                and identifier
                and state.output_prefix
                and state.asset is not None
            ):
                by_job.setdefault((identifier, state.output_prefix), []).append(
                    state.asset.key
                )
        completed = pending = 0
        for (_, output_prefix), asset_keys in by_job.items():
            output_uris = self._output_uris(output_prefix)
            if output_uris:
                for event in ocr_output_available(asset_keys, output_uris=output_uris):
                    self.state.record(event)
                completed += len(asset_keys)
            else:
                pending += len(asset_keys)
        return OcrStatusSummary(completed, pending)

    def _output_uris(self, output_prefix: str) -> list[str]:
        bucket_name, object_prefix = _parse_gs_uri(output_prefix)
        return [
            f"gs://{bucket_name}/{blob.name}"
            for blob in self.client.list_blobs(bucket_name, prefix=object_prefix)
        ]


@contextmanager
def _open_ocr_status_session(
    state: PipelineState,
    target: GcsTarget,
) -> Generator[_OcrStatusSession, None, None]:
    client = storage.Client(project=target.project)
    try:
        yield _OcrStatusSession(state, client)
    finally:
        client.close()


def _parse_gs_uri(uri: str) -> tuple[str, str]:
    if not uri.startswith("gs://"):
        raise ValueError(f"Expected GCS URI, got {uri!r}")
    bucket, _, prefix = uri[5:].partition("/")
    return bucket, prefix


def _require_gcs_target(target: object) -> GcsTarget:
    if not isinstance(target, GcsTarget):
        raise ValueError("OCR requires target.type = 'gcs'")
    return target
