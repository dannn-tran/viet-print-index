"""Command-line interface for the source-to-OCR workflow."""

from collections import Counter
from pathlib import Path
from tempfile import gettempdir
from typing import Annotated, Optional

import typer
from google.cloud import vision

from vpi_jobs.common.logging import configure_logging
from vpi_jobs.common.models import LocalTarget
from vpi_jobs.ledger.events import image_inverted, source_inverted
from vpi_jobs.state import PipelineState
from vpi_contracts.assets import ImageAsset
from vpi_jobs.common.config import load_config
from vpi_jobs.images.calibration import run_image_calibration
from vpi_jobs.sources.discover import SourceAssetDiscoveryService
from vpi_jobs.sources.fetch import SourceAssetFetchService
from vpi_jobs.sources.factory import SourceItemProviderFactory
from vpi_jobs.http import HttpClientFactory
from vpi_jobs.images.normalize import (
    AllNormalizationCandidates,
    ImageNormalizationService,
    ImageNormalizationCandidates,
    SourceNormalizationCandidates,
    NormalizationSelection,
)
from vpi_jobs.ocr.service import OcrJobSubmissionService, OcrStatusService
from vpi_jobs.ocr.output_storage import open_gcs_ocr_storage
from vpi_jobs.ocr.config import resolve_staging_location
from vpi_jobs.ocr.sync import OcrOutputSyncService
from vpi_jobs.ocr.vision import VisionOcrBatchSubmitter

configure_logging()
app = typer.Typer(help="Viet Print Index source-to-OCR pipeline")
source_app = typer.Typer(help="Discover and fetch original source assets")
images_app = typer.Typer(help="Create durable image assets for presentation and OCR")
ocr_app = typer.Typer(help="Submit and check asynchronous OCR jobs")
app.add_typer(source_app, name="source")
app.add_typer(images_app, name="images")
app.add_typer(ocr_app, name="ocr")

_ConfigPath = Annotated[Path, typer.Argument(help="Pipeline TOML configuration path")]
_MaxItems = Annotated[
    Optional[int], typer.Option("--max-items", help="Process at most N items")
]
_StatePath = Annotated[
    Optional[Path], typer.Option("--state-path", help="Event-store state path")
]


def _resolve_state_path(config_path: Path, state_path: Path | None) -> Path:
    """Resolve the CLI's state-file override or its derived default."""
    if state_path is not None:
        return state_path
    return Path(".pipeline-state") / "v2" / f"{config_path.stem}.jsonl"


def _open_run(config_path: Path, state_path: Path | None) -> tuple[PipelineState, Path]:
    """Load configuration and open one command's event-backed pipeline state."""
    config = load_config(config_path)
    resolved_state_path = _resolve_state_path(config_path, state_path)
    return PipelineState.open(resolved_state_path, config), resolved_state_path


@app.command()
def status(
    config_path: _ConfigPath,
    state_path: _StatePath = None,
) -> None:
    """Summarise current workflow lifecycle and review states."""
    state, state_path = _open_run(config_path, state_path)
    assets = state.asset_states()
    counts = Counter(item.event or "untracked" for item in assets)
    review = sum(1 for item in assets if item.asset and item.asset.needs_review)
    print(f"Assets      : {len(assets)}")
    for event, count in sorted(counts.items()):
        print(f"  {event:<22} {count:>6}")
    print(f"Needs review: {review}")


@source_app.command("discover")
def source_discover(
    config_path: _ConfigPath,
    max_items: _MaxItems = None,
    state_path: _StatePath = None,
) -> None:
    """Discover external source records into the event store."""
    state, state_path = _open_run(config_path, state_path)
    config = state.configuration
    with HttpClientFactory(config.http_requests) as http_client_factory:
        provider_factory = SourceItemProviderFactory(config.source, http_client_factory)
        assets = SourceAssetDiscoveryService(
            state, config.source_discovery, provider_factory
        ).execute(max_items=max_items)
    print(f"Discovered  : {len(assets)}")
    print(f"State file  : {state_path}")


@source_app.command("fetch")
def source_fetch(
    config_path: _ConfigPath,
    max_items: _MaxItems = None,
    state_path: _StatePath = None,
) -> None:
    """Fetch discovered original source assets into target storage."""
    state, state_path = _open_run(config_path, state_path)
    with HttpClientFactory(state.configuration.http_requests) as http_client_factory:
        summary = SourceAssetFetchService(
            state,
            state.configuration.source_fetch,
            http_client_factory,
        ).execute(max_items=max_items)
    print(f"Fetched     : {summary.fetched}")
    print(f"Already present: {summary.already_present}")
    print(f"Failed      : {summary.failed}")
    print(f"State file  : {state_path}")


@images_app.command("normalize")
def images_normalize(
    config_path: _ConfigPath,
    max_items: _MaxItems = None,
    state_path: _StatePath = None,
    source_id: Annotated[
        Optional[str], typer.Option(help="Issue or PDF identifier to normalize")
    ] = None,
    image_id: Annotated[
        Optional[str], typer.Option(help="Event-store image asset key to normalize")
    ] = None,
    inverted: Annotated[
        bool,
        typer.Option(help="Invert this source or image before OCR and presentation"),
    ] = False,
) -> None:
    """Create or designate durable presentation and OCR image assets."""
    state, state_path = _open_run(config_path, state_path)
    selection = _normalization_selection(source_id, image_id)
    if inverted:
        match selection:
            case SourceNormalizationCandidates():
                state.record(source_inverted(selection.source_id))
            case ImageNormalizationCandidates():
                state.record(image_inverted(selection.image_key))
            case AllNormalizationCandidates():
                raise typer.BadParameter(
                    "--inverted requires --source-id or --image-id"
                )
    summary = ImageNormalizationService(
        state, state.configuration.image_normalization
    ).execute(
        max_items=max_items,
        selection=selection,
    )
    print(f"Images created: {summary.created}")
    print(f"Native images : {summary.native_registered} (registered without copying)")
    print(f"Failed        : {summary.failed}")
    print(f"State file  : {state_path}")


def _normalization_selection(
    source_id: str | None, image_id: str | None
) -> NormalizationSelection:
    if source_id and image_id:
        raise typer.BadParameter("Specify at most one of --source-id or --image-id")
    if source_id:
        return SourceNormalizationCandidates(source_id)
    if image_id:
        return ImageNormalizationCandidates(image_id)
    return AllNormalizationCandidates()


@images_app.command("review")
def images_review(
    config_path: _ConfigPath,
    state_path: _StatePath = None,
) -> None:
    """List normalized images that were retained unchanged for manual review."""
    state, state_path = _open_run(config_path, state_path)
    flagged = [
        (item.asset.key, item)
        for item in state.asset_states()
        if item.asset and item.asset.needs_review
    ]
    if not flagged:
        print("No images need review.")
        return
    for key, item in flagged:
        source_id = item.asset.issue_id if isinstance(item.asset, ImageAsset) else ""
        print(
            f"{key}\n  uv run --project python vie-pipeline images normalize "
            f"{config_path} --source-id {source_id} --inverted"
        )


@images_app.command("calibrate")
def images_calibrate(
    config_path: _ConfigPath,
    pdf: Annotated[Path, typer.Option(help="PDF file to use for calibration")],
    out_dir: Annotated[Optional[Path], typer.Option(help="Output directory")] = None,
) -> None:
    """Inspect PDF-to-image variants for a representative source asset."""
    summary = run_image_calibration(
        load_config(config_path).image_calibration, pdf, out_dir
    )
    for variant in summary.variants:
        print(f"  {variant.name}: {variant.image_count} images → {variant.output_dir}")
    print(
        "\nHeuristic suggestions for [explode] in your TOML:"
        if summary.hints
        else "\nNo heuristic hints. Try render variants."
    )
    for hint in summary.hints:
        print(f"  {hint}")


@ocr_app.command("submit-jobs")
def ocr_submit_jobs(
    config_path: _ConfigPath,
    max_items: _MaxItems = None,
    state_path: _StatePath = None,
) -> None:
    """Submit OCR jobs for normalized image assets without waiting."""
    state, state_path = _open_run(config_path, state_path)
    config = state.configuration
    staging = resolve_staging_location(config.target, config.ocr)
    client = vision.ImageAnnotatorClient()
    try:
        if isinstance(config.target, LocalTarget):
            with open_gcs_ocr_storage(staging.project) as input_stager:
                summary = OcrJobSubmissionService(
                    state,
                    config.ocr_submission,
                    VisionOcrBatchSubmitter(client),
                    input_stager,
                ).execute(max_items=max_items)
        else:
            summary = OcrJobSubmissionService(
                state,
                config.ocr_submission,
                VisionOcrBatchSubmitter(client),
            ).execute(max_items=max_items)
    finally:
        client.transport.close()
    print(f"Submitted   : {summary.submitted} images")
    print(f"State file  : {state_path}")


@ocr_app.command("check-status")
def ocr_check_status(
    config_path: _ConfigPath,
    state_path: _StatePath = None,
) -> None:
    """Report whether submitted OCR jobs have result files in GCS."""
    state, state_path = _open_run(config_path, state_path)
    staging = resolve_staging_location(
        state.configuration.target, state.configuration.ocr
    )
    with open_gcs_ocr_storage(staging.project) as storage:
        summary = OcrStatusService(
            state, state.configuration.ocr_status, storage
        ).execute()
    print(f"Completed   : {summary.completed} images")
    print(f"Pending     : {summary.pending} images")
    print(f"State file  : {state_path}")


@ocr_app.command("sync-output")
def ocr_sync_output(
    config_path: _ConfigPath,
    destination: Annotated[
        Path, typer.Option(help="Local directory for raw OCR output JSON files")
    ],
    staging_directory: Annotated[
        Path,
        typer.Option(
            help="Separate temporary directory used while downloading OCR output"
        ),
    ] = Path(gettempdir()) / "vpi-ocr-staging",
    state_path: _StatePath = None,
) -> None:
    """Copy completed raw OCR output from temporary GCS staging to local storage."""
    state, state_path = _open_run(config_path, state_path)
    staging = resolve_staging_location(
        state.configuration.target, state.configuration.ocr
    )
    with open_gcs_ocr_storage(staging.project) as storage:
        summary = OcrOutputSyncService(
            state,
            staging,
            destination,
            staging_directory,
            storage,
        ).execute()
    print(f"Downloaded  : {summary.downloaded} raw OCR files")
    print(f"Already present: {summary.already_present} raw OCR files")
    print(f"Destination : {destination}")
    print(f"State file  : {state_path}")
