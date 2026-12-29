# Vietnamese Print Index

Tools for discovering and downloading historical Vietnamese publication
assets, generating OCR, and developing a local searchable archive.

## Current scope

The Python workspace focuses on reusable source discovery, local downloads,
and OCR generation. It has no application CLI; applications and job runners
compose the package APIs directly. The catalogue and search system is a
separate architectural concern and should remain replaceable.

The repository also contains an experimental Scala indexing/search prototype.
It is not part of the Python source and OCR workflow.

See [python/README.md](python/README.md) for package boundaries, current
capabilities, and development commands.

## Python development

From the `python/` directory, run:

```sh
uv sync
uv run python -m unittest discover -s tests
uv run python -m unittest discover -s packages/vpi-discovery/tests
uv run python -m unittest discover -s packages/vpi-ocr/tests
uv run python -m unittest discover -s packages/vpi-contracts/tests
uv run ruff check packages tests
```
