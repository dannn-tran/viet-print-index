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
- A task should work on explicit inputs where practical. Downloading and image
  preparation are separate operations that a job template may compose.

## Current focus

```text
python/
  pyproject.toml
  uv.lock
  packages/vpi-discovery/      # site-specific source asset URL enumeration
  packages/document-helper/  # document download and image preparation
```

`vpi-discovery` provides two explicit discovery flows: enumerating PDF links
from a web page and enumerating page images from a Veridian catalogue.
Downloading is a separate capability outside this package. The first
`document-helper` vertical slice now composes web-page PDF discovery with local
downloads. The Python workspace uses `uv` with one shared lockfile. The full
set of project boundaries and dependency relationships is still being
redesigned; the rest of the current code layout should not be read as a
settled target.

The OCR workflow is implemented in Scala under `scala/document-helper` and `scala/ocr`.

## Provisional job layout

This workspace is focused on source discovery and download.
Catalogue management and search indexing are a separate architectural concern
and should be independently replaceable. `document-helper` returns typed source and
page metadata with download outcomes; it does not persist to an archive
catalogue or depend on a search backend. Run-state orchestration remains
scaffolding.

```text
packages/document-helper/src/document_helper/
  templates/
    download_only.py     # web-page PDF discovery → local download
    download_veridian.py # Veridian issue/page discovery → local download
  runs/
    models.py             # JobRun, StepRun, and status records
    service.py            # execute and resume a JobRun
    state.py              # state transitions, persistence model undecided
    store.py              # durable persistence boundary, if needed
  transfers/
    download.py           # explicit source URLs → local destination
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

The job run will create and close concrete HTTP clients. The
durable-state design is still open: a persisted finite-state snapshot may be
enough; an event ledger needs a concrete history or replay requirement.

## Development checks

Run the Python test suites from this directory:

```sh
uv run python -m unittest discover -s tests
uv run python -m unittest discover -s packages/vpi-discovery/tests
uv run python -m unittest discover -s packages/vpi-contracts/tests
uv run ruff check packages tests
```
