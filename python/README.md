# Python workspace

This directory is the Python side of the repository's multi-language
workspace. It is being reshaped around independently usable capabilities and
reusable workflow composition, rather than around preserving every existing
CLI command.

## Intended use

- Capability packages own focused operations and the dependencies needed to
  perform them.
- A workflow layer will compose those operations into reusable task templates
  and own run state, sequencing, resume behavior, and policy such as polling.
- User-facing entry points should expose useful workflows. The set of CLI
  commands is not settled and should be designed from those workflows rather
  than copied from the current command tree.
- A task should work on explicit inputs where practical. Downloading, preparing
  files, OCR submission/status, and synchronizing raw outputs are separate
  operations that a workflow may compose.

## Current focus

```text
python/
  pyproject.toml
  uv.lock
  packages/vpi-discovery/      # site-specific source asset URL enumeration
  packages/vpi-ocr/               # Vision batch submission and status capability
```

`vpi-discovery` provides two explicit discovery flows: enumerating PDF links
from a web page and enumerating page images from a Veridian catalogue.
Downloading is a separate capability outside this package. The Python
workspace uses `uv` with one shared lockfile. The full set of project
boundaries and dependency relationships is still being redesigned; the rest
of the current code layout should not be read as a settled target.

`vpi-ocr` currently exposes `submit_batch()` and `get_operation_status()` as
free functions that receive a caller-owned Vision client. Vision writes raw
JSON to the supplied GCS prefix. Moving that output to a local or external
drive is a separate workflow task; the current preference is to use
`gcloud storage rsync` rather than implement another downloader in Python.

## Development checks

Run the focused OCR package checks from this directory:

```sh
uv run ruff check packages/vpi-ocr/src/vpi_ocr packages/vpi-ocr/tests
uv run --package vpi-ocr python -m unittest discover -s packages/vpi-ocr/tests -v
```
