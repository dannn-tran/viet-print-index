# document-helper (Scala)

Scala implementation of the document discovery, download, image preparation,
and OCR workflows. The OCR slice selects normalized image assets from a local
root, uploads them to GCS staging, and records submission intent before calling
Vision. A later pass checks for output objects and safely publishes downloaded
JSON files to durable storage.

`DocumentDownloadJob` accepts a typed source: a Veridian catalogue with a date
range, or a web page containing PDF links. Both discovery variants produce
relative paths and URLs consumed by the same staged download and publication
logic. Existing destination files are kept. Discovery errors are emitted as
values; HTTP, transport, and local filesystem failures use the effect error
channel.

PDF rendering, image brightness classification, and image inversion live in
the standalone `vpi.images` capability package. The document-helper-owned
`ImageNormalizationJob` composes those capabilities with local filesystem
selection and publishing, normalizing supported files from one root into a
separate output root. It renders and publishes PDF pages one at a time to avoid
retaining every rendered page in memory.

The workflow depends on three capabilities: `PipelineState`,
`OcrBatchSubmitter`, and `OcrOutputStorage`. `JsonlPipelineState` provides the
append-only event log and replayable projection. `VisionOcrBatchSubmitter` adapts
the `vpi-ocr` package, while `GoogleCloudOcrStorage` adapts the GCS Java client.
The application boundary owns construction and lifetime of both clients. This
package does not poll Vision or retry submissions. If a prior submission
started but its response was not recorded, a later pass raises
`OcrSubmissionNeedsReconciliation` before submitting more work.

The standalone Apple Vision command under `tools/local-ocr/` is not currently
integrated with this workflow. It emits flat text without Vision-compatible
page/word geometry; a future local provider would need a distinct result and
completion path owned by this workflow.

## Build and test

From `scala/`, with JDK 11+ and Mill 1.1.6:

```sh
mill documentHelper.compile
mill documentHelper.test
```

## CLI

The command-line application is `document.helper.Main`. Run it through the
shared Mill build from `scala/`:

```sh
mill documentHelper.runMain document.helper.Main --help
```

The `run` command executes the predefined `download-normalize-ocr` workflow
from a TOML profile. `download`, `normalize`, and `ocr run` invoke the same
stages independently. The repository root README has a complete profile and
command examples.

## Workflow

`FilesToOcrJob.execute` runs five sequential stages:

1. Select up to `maxItems` normalized images from the configured local root.
2. Upload those local images to the configured GCS input staging prefix.
3. Submit the staged GCS URIs to Vision in configured batches.
4. List output objects for submitted prefixes once and record available output.
5. Download available JSON to a temporary directory and atomically publish it
   under the configured durable OCR prefix. Existing files are kept.

Batch size defaults to 100 images. Vision output batch size is owned by the
`vpi-ocr` package. Durable output transfer and temporary GCS staging are
separate from OCR submission.
