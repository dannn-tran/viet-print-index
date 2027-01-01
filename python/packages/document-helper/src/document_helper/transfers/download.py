"""Download explicit asset URLs to a caller-selected local directory."""

from __future__ import annotations

import tempfile
import urllib.parse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Protocol, TypeAlias

from document_helper.http import HttpStatusError, TransientHttpError


class AssetDownloadClient(Protocol):
    """Caller-owned HTTP capability required for asset transfers."""

    def fetch_to(self, url: str, output: BinaryIO) -> int:
        """Stream a complete asset into output using the caller's request policy."""
        ...


@dataclass(frozen=True)
class DownloadedAsset:
    url: str
    path: Path
    size_bytes: int


@dataclass(frozen=True)
class ExistingAsset:
    url: str
    path: Path


@dataclass(frozen=True)
class AssetDownloadFailure:
    url: str
    path: Path
    error: str


DownloadOutcome: TypeAlias = DownloadedAsset | ExistingAsset | AssetDownloadFailure


def download_assets(
    asset_urls: Sequence[str],
    destination: Path,
    *,
    client: AssetDownloadClient,
) -> tuple[DownloadOutcome, ...]:
    """Download assets without overwriting files already in the destination.

    URLs must be absolute HTTP(S) URLs and must map to distinct leaf filenames.
    Existing files are returned as ``ExistingAsset``. Known request and local
    I/O failures are returned per item; later assets are still attempted.
    Retry policy belongs to the supplied client.
    """
    planned_downloads = tuple((url, _local_filename(url)) for url in asset_urls)
    _reject_filename_collisions(planned_downloads)
    if not planned_downloads:
        return ()

    destination.mkdir(parents=True, exist_ok=True)
    outcomes: list[DownloadOutcome] = []
    for url, filename in planned_downloads:
        path = destination / filename
        outcome = download_asset(
            url,
            path,
            staging_directory=destination / ".vpi-staging",
            client=client,
        )
        outcomes.append(outcome)
    return tuple(outcomes)


def download_asset(
    url: str,
    destination_path: Path,
    *,
    staging_directory: Path,
    client: AssetDownloadClient,
) -> DownloadOutcome:
    """Stream one URL to an explicit path, then publish it by atomic rename."""
    _validate_asset_url(url)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    return _download_one(url, destination_path, staging_directory, client)


def _local_filename(url: str) -> str:
    _validate_asset_url(url)
    parts = urllib.parse.urlsplit(url)
    filename = urllib.parse.unquote(PurePosixPath(parts.path).name)
    if filename in {"", ".", ".."} or "/" in filename or "\\" in filename:
        raise ValueError(f"asset URL has no safe filename: {url!r}")
    return filename


def _validate_asset_url(url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError(f"asset URL must be an absolute HTTP(S) URL: {url!r}")


def _reject_filename_collisions(planned_downloads: tuple[tuple[str, str], ...]) -> None:
    filenames: set[str] = set()
    for url, filename in planned_downloads:
        collision_key = filename.casefold()
        if collision_key in filenames:
            raise ValueError(
                f"asset URLs map to a duplicate destination filename {filename!r}: {url!r}"
            )
        filenames.add(collision_key)


def _download_one(
    url: str,
    path: Path,
    staging_directory: Path,
    client: AssetDownloadClient,
) -> DownloadOutcome:
    if path.exists():
        return _existing_path_outcome(url, path)

    temporary_path: Path | None = None
    try:
        staging_directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w+b",
            dir=staging_directory,
            prefix=f".{path.name}.",
            suffix=".part",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            size_bytes = client.fetch_to(url, handle)

        if path.exists():
            return _existing_path_outcome(url, path)
        temporary_path.replace(path)
        return DownloadedAsset(url, path, size_bytes)
    except (HttpStatusError, TransientHttpError, OSError) as error:
        return AssetDownloadFailure(url, path, str(error))
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            staging_directory.rmdir()
        except OSError:
            pass


def _existing_path_outcome(url: str, path: Path) -> DownloadOutcome:
    if path.is_file():
        return ExistingAsset(url, path)
    return AssetDownloadFailure(url, path, "destination path exists and is not a file")
