# vpi-ocr (Scala)

Scala 3 implementation of the OCR submission and status operations from the
Python `vpi-ocr` package. It submits Google Cloud Vision document text detection
batches to a GCS output prefix and checks one operation status at a time.
Downloading or parsing output, polling cadence, workflow state, retries, and
client lifetime belong to the caller.

## Build and test

From this directory, with JDK 11+ and Mill 1.1.6:

```sh
mill __.compile
mill __.test
```

## API

`Ocr.submitBatch` accepts image GCS URIs, an output prefix, optional language
hints, and a caller-owned `VisionClient[F]`. It submits one asynchronous Vision
operation and returns its operation name as soon as Vision accepts it. Vision
splits output into JSON objects with a batch size of 20. Submission is not
idempotent; the caller owns reconciliation after an uncertain response.

`Ocr.getOperationStatus` checks a previously saved operation name once. It
returns `OperationPending`, `OperationCompleted`, or `OperationFailed`; it does
not poll or retry.

`GoogleVisionClient` adapts a caller-owned Google `ImageAnnotatorClient` to the
effectful capability. SDK calls run in `Sync[F].blocking`. The application
should own the client lifetime, for example with a Cats Effect `Resource`.

```scala
import cats.effect.IO
import cats.effect.Resource
import com.google.cloud.vision.v1.ImageAnnotatorClient
import vpi.ocr.{GoogleVisionClient, Ocr}

Resource
  .make(IO.blocking(ImageAnnotatorClient.create()))(client => IO.blocking(client.close()))
  .use { client =>
    val vision = new GoogleVisionClient[IO](client)
    Ocr.submitBatch(
      Seq("gs://archive/images/001/000.png"),
      "gs://archive/ocr/run-1/batch-0/",
      Seq("vi"),
      vision,
    )
  }
```
