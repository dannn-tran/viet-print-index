# Python workspace

This directory is the Python side of the repository's multi-language
workspace. It is organized around independently usable capabilities and
reusable job templates. It has no application CLI; callers compose the package
APIs in their own job runner or application.

## Intended use

- Capability packages own focused operations and the dependencies needed to
  perform them.
- A job template composes operations into a reusable plan. A job run owns its
  execution state, sequencing, resume behavior, and policy such as polling.
- A task should work on explicit inputs where practical. Downloading, preparing
  files, OCR submission/status, and synchronizing raw outputs are separate
  operations that a job template may compose.

## Current focus

```text
python/
  pyproject.toml
  uv.lock
  packages/vpi-discovery/      # site-specific source asset URL enumeration
  packages/vpi-ocr/             # Vision batch submission and status capability
  packages/vpi-jobs/            # job templates/runs and transitional code
```

`vpi-discovery` provides two explicit discovery flows: enumerating PDF links
from a web page and enumerating page images from a Veridian catalogue.
Downloading is a separate capability outside this package. The first
`vpi-jobs` vertical slice now composes web-page PDF discovery with local
downloads. The Python workspace uses `uv` with one shared lockfile. The full
set of project boundaries and dependency relationships is still being
redesigned; the rest of the current code layout should not be read as a
settled target.

`vpi-ocr` currently exposes `submit_batch()` and `get_operation_status()` as
free functions that receive a caller-owned Vision client. Vision writes raw
JSON to the supplied GCS prefix. GCS is intended as temporary staging; the
durable archive is the user's local or external drive. `OcrOutputSyncService`
copies completed JSON objects with `gcloud storage cp`, downloads
them under a separate temporary staging directory, and publishes completed
files under the durable OCR prefix in the requested local destination. For a
local target, `[ocr] staging_project`, `staging_bucket`, and `staging_prefix`
configure temporary Vision input and output. Existing local output files are
skipped. GCS object cleanup is not automatic.

## Provisional job layout

This workspace is focused on source discovery/download and OCR generation.
Catalogue management and search indexing are a separate architectural concern
and should be independently replaceable. `vpi-jobs` returns typed source and
page metadata with download outcomes; it does not persist to an archive
catalogue or depend on a search backend. The files-to-OCR template composes
local image staging, Vision submission, one status check, and output sync.
Run-state orchestration remains scaffolding.

```text
packages/vpi-jobs/src/vpi_jobs/
  templates/
    download_only.py     # web-page PDF discovery → local download
    download_veridian.py # Veridian issue/page discovery → local download
    files_to_ocr.py       # discovery → preparation → OCR → output sync
  runs/
    models.py             # JobRun, StepRun, and status records
    service.py            # execute and resume a JobRun
    state.py              # state transitions, persistence model undecided
    store.py              # durable persistence boundary, if needed
  transfers/
    download.py           # explicit source URLs → local destination
    gcs_staging.py        # temporary Vision input/output staging
  ocr/
    output_storage.py    # GCS listing and gcloud upload/download for OCR staging
    sync.py              # staged publication to local storage
```

`run_download_only()` takes a source-page URL, destination directory, and
caller-owned HTTP client. It returns the discovered URLs and one typed outcome
per asset. Existing files are skipped, duplicate destination filenames are
rejected before transfer, and known HTTP or local I/O errors are reported per
asset. Index pages are read as text; each asset response streams into a
temporary file under `<destination>/.vpi-staging/` rather than being buffered
as one full in-memory bytes value. After success, an atomic same-filesystem
rename publishes it under the final name. The staging directory is removed
when empty; interruption may leave a `.part` file there. Retry policy stays
with the HTTP client, which clears partial temporary-file content before
retrying. A concurrent writer may create the same final path between the last
existence check and the rename.

`run_download_veridian()` keeps issues grouped in its typed result and writes
pages under `<destination>/<publication_id>/issues/<issue_id>/pages/<page_id>.jpg`.
The durable catalogue and search system will own persistence and indexing of
that metadata. The handoff format between the producer and catalogue is not
settled yet.

The job run will create and close concrete HTTP and Vision clients. The
durable-state design is still open: a persisted finite-state snapshot may be
enough; an event ledger needs a concrete history or replay requirement.

## Development checks

Run the Python test suites from this directory:

```sh
uv run python -m unittest discover -s tests
uv run python -m unittest discover -s packages/vpi-discovery/tests
uv run python -m unittest discover -s packages/vpi-ocr/tests
uv run python -m unittest discover -s packages/vpi-contracts/tests
uv run ruff check packages tests
```
