# document-helper (Scala)

Scala implementation of the `files-to-ocr` workflow core from Python
`document-helper`. This first slice selects already-normalized image assets from a
local root, uploads them to GCS staging, and records submission intent before
calling Vision,
checks for output objects on a later pass, and safely publishes downloaded JSON
files to durable storage.

The integration source also contains `VeridianDownloadJob`, which composes the
concrete `VeridianDiscovery` workflow with an sttp backend. It streams one
discovery result at a time and downloads each issue's pages beneath
`<destination>/<publicationId>/issues/<issueId>/pages/`. Existing page files
are kept. Discovery errors are emitted as values; HTTP, transport, and local
filesystem failures use the effect error channel.

The workflow depends on three capabilities: `PipelineState`,
`OcrBatchSubmitter`, and `OcrOutputStorage`. `JsonlPipelineState` provides the
append-only event log and replayable projection. `VisionOcrBatchSubmitter` adapts
the `vpi-ocr` package, while `GoogleCloudOcrStorage` adapts the GCS Java client.
The application boundary owns construction and lifetime of both clients. This
package does not poll Vision or retry submissions. If a prior submission
started but its response was not recorded, a later pass raises
`OcrSubmissionNeedsReconciliation` before submitting more work.

## Build and test

From `scala/`, with JDK 11+ and Mill 1.1.6:

```sh
mill documentHelper.compile
mill documentHelper.test
```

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
