# Vietnamese Print Publication Index

Full-text search and browse over historical Vietnamese periodicals, powered by Google Cloud Vision OCR and SQLite FTS5.

---

## Architecture

```
[sources/]          [vie-pipeline]                   [target storage]
  *.toml  ──────►  source discover/fetch     ─────► original assets
  (per-pub config) images normalize          ─────► image assets
                    OCR submit/check          ─────► OCR JSON
                                                           │
                                            [vpi CLI]      │
                                            index gcs ◄────┘
                                                 │
                                            SQLite FTS5
                                            (data/index.db)
                                                 │
                                            vpi search
                                            vpi get
                                            vpi context
                                            vpi view ──► local cache ──► open image
```

Two toolchains, one contract. The current commands still treat the configured
target as durable storage and commonly use GCS. The redesign direction is to
keep original assets, prepared images, and OCR output on the user's local or
external drive. GCS is temporary staging required by batch Vision; completed
raw OCR output should be synchronized back to the selected local destination.

The Python workspace is being redesigned around focused capabilities, job
templates, and job runs; its final project boundaries and command surface are
not settled. Existing `vie-pipeline` commands retain legacy pipeline/workflow
terminology. The current `vpi-ocr` package provides free functions to submit
Vision batches and retrieve operation status. The job run owns clients, durable
state, and polling cadence. Vision writes raw JSON to the selected GCS
prefix. `ocr sync-output` copies completed raw JSON objects from that temporary
prefix to an explicitly selected local destination. It downloads into a
separate staging directory and publishes complete files under the configured
durable OCR prefix. The transfer uses the installed `gcloud storage` CLI.

The target responsibility boundary is narrower: this workspace handles source
acquisition and OCR generation. Durable archive cataloguing and search/indexing
will be designed as an independent, replaceable system. The existing Scala
indexer remains here during the transition, but new `vpi-jobs` code should not
depend on its SQLite/FTS implementation.

| Toolchain | Responsibilities |
|-----------|-----------------|
| **Python** (`vie-pipeline`) | Acquire source assets, normalize durable presentation/OCR images, manage GCV OCR jobs |
| **Scala** (`vpi`) | Stream OCR JSON → SQLite FTS5, keyword search, full-text retrieval, browse |

Source code is grouped by language under `python/` and `scala/`. Publication
configurations and shared research data remain at the repository root.

---

## Quick Start

### Prerequisites

- Python 3.13+ with [uv](https://docs.astral.sh/uv/) (`brew install uv`)
- JDK 11+ and [Mill](https://mill-build.org) (`brew install mill`)
- Google Cloud project with Vision API and GCS enabled
- Application Default Credentials: `gcloud auth application-default login`

### Setup

```sh
uv sync --project python   # install Python dependencies
cd scala/search && mill __.compile   # compile Scala
```

---

## Publications

Each pipeline configuration has a file in `sources/<id>.toml`. Current configurations:

| Config ID | Publication |
|----|------|
| `thanh-nghi` | Thanh Nghi |
| `doi-moi` | Doi Moi |
| `tbtvcn` | Trung Bac Tan Van Chu Nhat |
| `ngay-nay` | Tuan Bao Ngay Nay |
| `bachkhoa` | Bach Khoa |
| `van-hoa-nguet-san` | Van Hoa Nguet San |
| `nam-phong-tap-chi` | Nam Phong Tap Chi |
| `nlv-cuu-quoc` | Cứu Quốc (National Library of Vietnam) |

### Adding a new pipeline configuration

1. Create `sources/<id>.toml` (copy an existing one as a template)
2. Calibrate PDF extraction: `uv run --project python vie-pipeline images calibrate <config-path> --pdf <sample.pdf>`
3. Review `calibrate/<id>/` variants, update `[explode]` section in TOML
4. Run the pipeline (see below)

---

## Pipeline

All commands run from the repo root. Replace `<config-path>` with an exact TOML path such as `sources/nlv-cuu-quoc.toml`.

### Preferred staged workflow

All source types use the same resumable workflow, backed by an append-only
JSONL event store at `.pipeline-state/v2/<config-name>.jsonl` by default:

```sh
uv run --project python vie-pipeline source discover <config-path>  # enumerate original source records
uv run --project python vie-pipeline source fetch <config-path>     # fetch originals into target storage
uv run --project python vie-pipeline images normalize <config-path> # create presentation/OCR image assets
uv run --project python vie-pipeline ocr submit-jobs <config-path>  # start asynchronous OCR jobs
uv run --project python vie-pipeline ocr check-status <config-path> # report completed/pending OCR output
uv run --project python vie-pipeline ocr sync-output <config-path> --destination <local-dir> # copy completed raw JSON locally
```

### Workflow contracts

- Source adapters only enumerate source items. They do not apply CLI batch
  limits, write the event store, or create target objects.
- Each workflow stage applies `--max-items` once, immediately after selecting its
  candidate assets and before performing external work.
- TOML is decoded into a validated source variant before discovery. A Veridian
  source, a PDF index page, a URL sequence, a URL list, and a local directory
  therefore cannot be confused at runtime.
- The event store is the durable, human-inspectable event history; Python
  replays it into typed in-memory pipeline state for workflow decisions.
- Each command replays its event store once and passes the resulting pipeline
  state through the workflow; stages update that state through `state.record()`.
- A command owns one pipeline state path during execution. Its worker threads
  receive distinct assets and return events; only the orchestrator records those
  events. The event-store lock protects atomic appends, not task claiming across
  independently launched commands, so concurrent runs must partition their
  inputs or use separate state paths.
- The first event records the exact TOML configuration. A different
  configuration cannot silently mix state, and historical settings remain
  reconstructible even if the source TOML later changes.
- Appends are fsynced. If a process is interrupted during the final JSONL
  record, the next replay removes only that incomplete tail and replays the
  preceding complete history.
- Discovery, source fetch, and image normalization are restart-safe through
  durable target inspection and event replay. OCR submission is at-least-once:
  a crash after Google accepts a job but before its event is recorded can cause
  a duplicate submission, so check existing OCR output before manually retrying.
- Workflows return typed summaries. The CLI alone prints human-facing output.
- Pass `--state-path` when a run should use a state file outside the default
  `.pipeline-state/v2/<config-name>.jsonl` location.

### HTTP request policy

Configure bounded concurrency, pacing, and retries for external HTTP work per
configuration:

```toml
[http_requests]
max_concurrent_requests = 2
min_interval_seconds = 1.0
max_attempts = 5
backoff_factor = 1.0
backoff_max_seconds = 30.0
backoff_jitter_seconds = 0.5
```

The interval applies to every initial request and retry across worker
threads. Temporary network failures and HTTP `429`, `500`, `502`, `503`, and
`504` retry with backoff and respect `Retry-After`; other HTTP 4xx responses
are recorded as permanent failures. Each completed fetch is immediately
written to the event store. Re-running `source fetch` resumes eligible work,
skips target objects already present, and leaves permanent failures untouched.
Within one command, the orchestrator assigns each asset to one worker and
records results centrally. The event-store lock protects atomic appends; it is
not a cross-process task-claiming mechanism. Concurrent commands must partition
their inputs or use separate state paths.

### Current target storage configuration

The `[target]` section selects where source and prepared image files live. Use
local storage for durable assets. For local OCR inputs, `[ocr]` selects the
temporary GCS bucket that Vision can read and write:

```toml
[target]
type = "local"
root = "out/cuu-quoc"
pdf_prefix = "pdf"
images_prefix = "images"
ocr_output_prefix = "ocr"

[ocr]
staging_project = "my-project"
staging_bucket = "temporary-vision-staging"
staging_prefix = "vie-doc"
language_hints = ["vi", "fr"]
```

For the transitional GCS target, use `type = "gcs"` with `project`, `bucket`,
and the three prefixes. With a local target, `ocr submit-jobs` uploads prepared
images to the temporary input prefix, submits Vision, and writes outputs to a
separate temporary prefix. `ocr sync-output --destination <local-dir>` copies
completed raw JSON files under the configured local OCR prefix. GCS cleanup
remains explicit; the command does not delete staged objects.

An `ImageAsset` may be a page, spread, cover, or other scanned unit. Native
images that need no correction remain at their original durable object; PDF
sources produce derived images. These image assets are the shared coordinate
canvas for presentation and OCR overlays.

`images normalize` checks every image for likely inverted colours. Ambiguous
images are retained unchanged and listed by `images review`; use `--inverted`
for an issue/PDF or a specific image when correction is needed:

```sh
uv run --project python vie-pipeline images review <config-path>
uv run --project python vie-pipeline images normalize <config-path> --source-id <issue-or-pdf-id> --inverted
uv run --project python vie-pipeline images normalize <config-path> --image-id <event-store-image-key> --inverted
```

### Index OCR → SQLite

Streams OCR JSON blobs from GCS into a local SQLite FTS5 database. Resumable: interrupted runs pick up from the last committed blob.

```sh
# Run from scala/search/
mill cli.run index gcs \
  --db ../../data/index.db \
  --bucket vie-doc \
  --prefix <config-name>/ocr/
```

### Check status at any stage

```sh
uv run --project python vie-pipeline status <config-path>
```

### National Library of Vietnam / Veridian sources

Some sources use the National Library of Vietnam's Veridian viewer rather
than PDFs. It is an image-native source and therefore follows the same staged
workflow as every other source. A native full-page JPEG that does not need
normalization is registered in place, without a duplicate target object.

```sh
# Discover full-page source assets into an inspectable event store
uv run --project python vie-pipeline source discover sources/nlv-cuu-quoc.toml --max-items 10

# Fetch only discovered-but-not-yet-fetched originals.
uv run --project python vie-pipeline source fetch sources/nlv-cuu-quoc.toml --max-items 10

# Inspect and register native images for presentation and OCR.
uv run --project python vie-pipeline images normalize sources/nlv-cuu-quoc.toml

# Submit quickly, then check later. Neither command waits for long OCR work.
uv run --project python vie-pipeline ocr submit-jobs sources/nlv-cuu-quoc.toml
uv run --project python vie-pipeline ocr check-status sources/nlv-cuu-quoc.toml
uv run --project python vie-pipeline ocr sync-output sources/nlv-cuu-quoc.toml --destination "/Volumes/Archive/doi-moi"

# Inspect projected lifecycle and image-review state.
uv run --project python vie-pipeline status sources/nlv-cuu-quoc.toml
```

The source config must provide `type = "veridian"`, `veridian_base_url`,
`image_server_url`, the NLV `title_id`, and an inclusive `from_date`/`to_date`.
`source discover` requests Veridian's complete issue catalogue (`ai=1`), filters
the direct issue links to the configured date range, records each source image in
`.pipeline-state/v2/<config-name>.jsonl`, and
`source fetch` requests each complete page as one JPEG. Review collection terms and
retain a conservative request delay before widening a run.

### Calibrate extraction params

Before normalizing a PDF collection, inspect image derivation variants:

```sh
uv run --project python vie-pipeline images calibrate <config-path> --pdf <path/to/sample.pdf>
```

Outputs 5 image variants to `calibrate/<config-name>/<stem>/`:

| Variant | Description |
|---------|-------------|
| `raw/` | Extract embedded images as-is |
| `render/` | Rasterise pages at configured DPI |
| `render+negate/` | Rasterise + invert colours |
| `render+no-text/` | Rasterise with digital text layer removed |
| `render+no-text+negate/` | Both of the above |

Also prints heuristic suggestions for PDF rendering options (detected text layers and rotated pages). Update `[explode]` in the publication TOML based on what looks best; per-image inversion is handled by `images normalize`.

---

## Search & Browse

All commands run from `scala/search/`.

### Interactive search (REPL)

```sh
mill cli.run search --db ../../data/index.db
```

```
Enter query (Ctrl-D to exit)
> hội nghị
  1  gs://vie-doc/thanh-nghi/images/001/003.png   ...>>>hoi nghi<<< Yalta...
  2  gs://vie-doc/thanh-nghi/images/042/011.png   ...Paris >>>hoi nghi<<<...
(2 results)
> :1          ← type :N to open that image (fetched from GCS, cached locally)
> /clear      ← clear screen
> ^D
```

Queries accept full Vietnamese or diacritic-stripped form. Trigram tokenizer matches substrings.

### One-shot search (for scripts / agents)

```sh
mill cli.run search --db ../../data/index.db [--pub <id>] [--limit N] [--offset N] [--json] <query>
```

```sh
# JSON output for agent consumption
mill cli.run search --db ../../data/index.db --json "hội nghị"
# → [{"imageUri":"gs://...","snippet":"...","publicationId":"thanh-nghi"}, ...]
```

### Retrieve full page text

```sh
mill cli.run get --db ../../data/index.db --uri <image_uri> [--json]
```

### Retrieve surrounding pages (context window)

```sh
mill cli.run context --db ../../data/index.db --uri <image_uri> --window 2 [--json]
```

Returns up to `2×window + 1` pages centred on the given URI, in page order.

### Open a page image

```sh
mill cli.run view --uri <image_uri>
```

Fetches the image from GCS to `~/.vpi/cache/`, then opens it with the system viewer.

---

## Schema

```sql
pages (
  image_uri      TEXT PRIMARY KEY,   -- gs://bucket/pub/images/issue/NNN.png
  text           TEXT,               -- raw OCR text
  text_norm      TEXT,               -- diacritic-stripped lowercase (FTS target)
  publication_id TEXT                -- e.g. "thanh-nghi"
)
pages_fts  -- FTS5 virtual table over text_norm, trigram tokenizer
gcs_blobs  -- GCS ingestion checkpoint (blob_name, indexed_at)
```

`image_uri` encodes publication, issue, and page. Page order within an issue is lexicographic on the filename (`001.png < 002.png < ...`), which the `context` command exploits.

---

## Source config format

```toml
[publication]
id   = "thanh-nghi"
name = "Thanh Nghi"

[target]
type              = "gcs"
project           = "vie-ocr"
bucket            = "vie-doc"
pdf_prefix        = "thanh-nghi/pdf"
images_prefix     = "thanh-nghi/images"
ocr_output_prefix = "thanh-nghi/ocr"

[source]
# type options: web_page | url_sequence | url_list | local_dir | veridian
type     = "url_sequence"
base_url = "https://www.namkyluctinh.org/eBooks/Tap%20Chi/Thanh%20Nghi"
pattern  = "{:03d}.pdf"
range    = [1, 120]

# web_page:    page_url = "http://..."   (scrape PDF hrefs from HTML page)
# url_list:    urls = ["http://...", ...]
# url_sequence can also include urls = [...] for combined/irregular issues
# local_dir:   path = "data/mypub/pdf"

[explode]
preserve_crop        = true
negate_png           = false
preserve_orientation = true
no_text              = false
dpi                  = 300

[ocr]
language_hints = ["vi"]

[http_requests]
max_concurrent_requests = 2
min_interval_seconds = 1.0
max_attempts = 5
backoff_factor = 1.0
backoff_max_seconds = 30.0
backoff_jitter_seconds = 0.5
```

---

## For AI agents

The `vpi` CLI is designed for programmatic use. Recommended tool set for a research agent:

| Tool | Command | Use |
|------|---------|-----|
| Search | `vpi search --db <db> --json <query>` | Find pages matching a keyword |
| Filter by pub | `vpi search --db <db> --pub <id> --json <query>` | Narrow to one publication |
| Paginate | `--limit N --offset N` | Walk through large result sets |
| Full text | `vpi get --db <db> --uri <uri> --json` | Read complete OCR text for a page |
| Context | `vpi context --db <db> --uri <uri> --window 2 --json` | Read surrounding pages for context |
| Browse | `vpi view --uri <uri>` | Open the source image (human step) |

All `--json` outputs use the structure:

```json
// search
[{"imageUri": "gs://...", "snippet": "...match...", "publicationId": "thanh-nghi"}]

// get / context
[{"imageUri": "gs://...", "text": "full page text...", "publicationId": "thanh-nghi"}]
```

Typical agent flow:
1. `search` → get a list of `imageUri` candidates
2. `get` each URI to read the full page text
3. `context` on interesting pages to read surrounding pages
4. Synthesise answer from retrieved text

Run the fat jar for a self-contained binary (no Mill required):

```sh
# from scala/search/
mill cli.assembly
java -jar out/cli/assembly.dest/out.jar search --db ../../data/index.db --json "hội nghị"
```
