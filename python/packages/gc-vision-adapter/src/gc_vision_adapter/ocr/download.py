import json
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import repeat
from pathlib import Path, PurePosixPath

from google.cloud import storage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DownloadOcrResultToLocalCommand:
    source_bucket: str
    source_prefix: str
    destination_dir: str
    max_workers: int = 4

    def __post_init__(self) -> None:
        if self.max_workers < 1:
            raise ValueError("max_workers must be at least one")


def download_ocr(project_id: str, cmd: DownloadOcrResultToLocalCommand) -> None:
    storage_client = storage.Client(project=project_id)
    try:
        destination_dir = Path(cmd.destination_dir)
        blobs = storage_client.list_blobs(cmd.source_bucket, prefix=cmd.source_prefix)
        if cmd.max_workers < 2:
            for blob in blobs:
                _download_one(blob, destination_dir)
            return
        with ThreadPoolExecutor(max_workers=cmd.max_workers) as executor:
            for _ in executor.map(_download_one, blobs, repeat(destination_dir)):
                continue
    finally:
        storage_client.close()


def _download_one(blob: storage.Blob, destination_dir: Path) -> None:
    if not blob.name.endswith(".json"):
        return
    for uri, resp in _explode(blob):
        p = PurePosixPath(uri)
        dirpath = destination_dir / p.parent.name
        dirpath.mkdir(parents=True, exist_ok=True)
        dst = dirpath / f"{p.stem}.json"
        with dst.open("w", encoding="utf-8") as f:
            json.dump(resp, f)
        logger.info("Written %s.", dst)


def _explode(blob: storage.Blob) -> Iterator[tuple[str, dict[str, object]]]:
    logger.info("Download starting - %s...", blob.name)
    raw = blob.download_as_bytes()
    logger.info("Download finished - %s.", blob.name)

    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError(f"OCR result {blob.name} must contain a JSON object")
    responses = payload.get("responses", [])
    if not isinstance(responses, list):
        raise ValueError(f"OCR result {blob.name} has a non-list responses field")
    if not responses:
        logger.info("No responses in %s", blob.name)

    for i, resp in enumerate(responses):
        if not isinstance(resp, dict):
            logger.warning("Skipping non-object response at index %s of %s", i, blob.name)
            continue
        context = resp.get("context", {})
        if not isinstance(context, dict):
            logger.warning("Skipping response with invalid context at index %s of %s", i, blob.name)
            continue
        uri = context.get("uri")
        if not isinstance(uri, str) or not uri:
            logger.warning("No URI found for response at index %s of %s", i, blob.name)
            continue
        yield uri, resp
