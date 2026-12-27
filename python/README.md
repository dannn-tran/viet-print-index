# Python ingestion pipeline

Install the package and its workspace dependencies from the repository root:

```sh
uv sync --project python
```

Run commands from the repository root through `uv`:

For example:

```sh
uv run --project python vie-pipeline source discover sources/nlv-cuu-quoc.toml --max-items 10
uv run --project python vie-pipeline source fetch sources/nlv-cuu-quoc.toml --max-items 10
uv run --project python vie-pipeline images normalize sources/nlv-cuu-quoc.toml
uv run --project python vie-pipeline ocr submit-jobs sources/nlv-cuu-quoc.toml
uv run --project python vie-pipeline ocr check-status sources/nlv-cuu-quoc.toml
```

The complete architecture, configuration format, staged workflow, restart
semantics, and examples are documented in the repository [README](../README.md).

## Workspace projects

The `uv` workspace has a CLI host at `python/`, application services in
`packages/vie-doc-application`, shared records in `packages/vpi-contracts`,
and the independent OCR capability in `packages/vpi-ocr`. Each project declares
its own direct dependencies; `uv.lock` resolves workspace versions together.

`vpi-ocr` currently exposes `submit_batch()` and `get_operation_status()` as
free functions that receive a caller-owned Vision client. Vision writes raw
JSON to the supplied GCS prefix. Downloading or synchronizing that output to a
local or external drive is a separate workflow task, currently intended to use
`gcloud storage rsync`.

Run the OCR package tests from the workspace root:

```sh
cd python
uv run --package vpi-ocr python -m unittest discover -s packages/vpi-ocr/tests -v
```
