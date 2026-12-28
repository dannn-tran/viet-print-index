# Python workspace

This directory is the Python side of the repository's multi-language
workspace. It is being reshaped around independently usable capabilities and
reusable job templates, rather than around preserving every existing CLI
command.

## Intended use

- Capability packages own focused operations and the dependencies needed to
  perform them.
- A job template composes operations into a reusable plan. A job run owns its
  execution state, sequencing, resume behavior, and policy such as polling.
- User-facing entry points should expose useful job templates. The CLI surface
  is not settled and should be designed from those templates rather than
  copied from the current command tree.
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
durable archive is the user's local or external drive. The repo does not yet
implement bulk GCS-to-local transfer. The planned job uses
`gcloud storage rsync` for that separate step.

## Provisional job layout

The `vpi-jobs` project has callable web-page and Veridian download templates.
Veridian downloads record issue and page metadata in a local SQLite archive
catalogue. The existing Scala SQLite/FTS database remains a separate,
rebuildable OCR search index. Run-state and OCR template modules remain
scaffolding.

```text
packages/vpi-jobs/src/vpi_jobs/
  templates/
    download_only.py     # web-page PDF discovery → local download
    download_veridian.py # Veridian issue/page discovery → local archive + catalogue
    files_to_ocr.py       # discovery → preparation → OCR → output sync
  archive/
    catalogue.py          # local SQLite issue and archived-file metadata
  runs/
    models.py             # JobRun, StepRun, and status records
    service.py            # execute and resume a JobRun
    state.py              # state transitions, persistence model undecided
    store.py              # durable persistence boundary, if needed
  transfers/
    download.py           # explicit source URLs → local destination
    gcs_staging.py        # temporary Vision input/output staging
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

`run_download_veridian()` keeps issues grouped and writes pages under
`<destination>/<publication_id>/issues/<issue_id>/pages/<page_id>.jpg`. It
records issue and page metadata before downloading, then marks a page
available with its byte size after publication. Issue identity is optional for
general archive files; Veridian pages link to their issue because discovery
provides that metadata.

The job run will create and close concrete HTTP and Vision clients. The
durable-state design is still open: a persisted finite-state snapshot may be
enough; an event ledger needs a concrete history or replay requirement.

## Development checks

Run the focused OCR package checks from this directory:

```sh
uv run ruff check packages/vpi-ocr/src/vpi_ocr packages/vpi-ocr/tests
uv run --package vpi-ocr python -m unittest discover -s packages/vpi-ocr/tests -v
```
