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
