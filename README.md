# Document Helper

Tools for discovering and downloading documents, preparing page images, and
running batch OCR jobs.

## Current scope

The Scala workspace currently supports:

- **Download:** discover Veridian issue pages within a date range, or find PDF
  links on a web page, then download the resulting assets to a local
  destination. Both sources use the same download implementation.
- **Normalize:** inspect PNG/JPEG images and render PDF pages into PNG files.
  Very dark images are inverted; midtone images are kept and flagged for
  review. Output is written to a separate directory.
- **OCR:** select normalized image assets from persisted job state, stage them
  in GCS, submit batches to Vision, check once for available output, and copy
  available OCR JSON to a local destination.

Search and indexing live in an experimental Scala prototype and remain a
separate concern from document acquisition and OCR.

## CLI

The Scala CLI is currently run through Mill from `scala/`:

```sh
mill documentHelper.runMain document.helper.Main --help
```

The `run` command selects the predefined `download-normalize-ocr` template
from TOML. For example, `job.toml` can contain:

```toml
[workflow]
kind = "download-normalize-ocr"
publication_id = "doi-moi"

[source]
kind = "pdf-links"
page_url = "https://example.org/archive"
relative_directory = "pdfs"

# For Veridian instead, use kind = "veridian" and provide:
# title_id = "..."
# from = "1951-01-01"
# to = "1951-12-31"
# catalogue_url = "https://..."
# image_server_url = "https://..."

[download]
destination = "data/downloads"

[normalize]
output = "data/normalized"
pdf_dpi = 300

[ocr]
state_file = "data/state/events.jsonl"
gcs_bucket = "your-vision-staging-bucket"
gcs_prefix = "document-helper"
destination = "data/ocr-output"
staging_directory = "data/.ocr-staging"
output_prefix = "ocr"
input_batch_size = 100
language_hints = ["vi"]
```

Run the whole template or just one stage:

```sh
mill documentHelper.runMain document.helper.Main run --config job.toml
mill documentHelper.runMain document.helper.Main download --config job.toml
mill documentHelper.runMain document.helper.Main normalize --config job.toml
mill documentHelper.runMain document.helper.Main ocr run --config job.toml --max-items 100
```

Paths in the TOML file are resolved relative to that file. `run` downloads,
normalizes and registers the resulting image assets, then performs one OCR
pass. Vision is asynchronous, so later `ocr run` calls can check pending output
and sync results when available. The OCR pass uses Google Application Default
Credentials for Vision and GCS.

Coverage validation is a separate read-only command. It matches by OCR
`context.uri`, never response order:

```sh
mill documentHelper.runMain document.helper.Main validate-ocr \
  --images data/normalized \
  --ocr data/ocr-json \
  --report data/ocr-coverage.txt
```

The URI identity rule defaults to matching the final issue and filename path
segments. Use `--uri-issue-segment-from-end` and
`--uri-filename-segment-from-end` when the existing URI layout differs. Page
and word geometry are checked separately; either check can be disabled with
`--no-page-geometry` or `--no-word-geometry`.

See [scala/README.md](scala/README.md) for package boundaries and development
commands. Details of the current job behavior are in
[scala/document-helper/README.md](scala/document-helper/README.md).

## Local OCR utility

For selected images on macOS, the repo also includes a standalone Apple Vision
OCR script. It writes one JSONL result per image and does not use the Scala
workflow's batch/GCS output path:

```sh
swiftc tools/local-ocr/apple_vision_ocr.swift -o .local/bin/apple-vision-ocr
.local/bin/apple-vision-ocr --language vi-VT data/normalized/issue-001/001.png
```

See [tools/local-ocr/README.md](tools/local-ocr/README.md) for output fields and
the current boundary between this tool and the end-to-end workflow.
