package document.helper

import cats.effect.IO
import java.nio.file.Files
import java.nio.file.Path
import munit.CatsEffectSuite

final class FilesToOcrJobSpec extends CatsEffectSuite:
  test("workflow records submission intent before submitting and reports pending output"):
    val trace = scala.collection.mutable.ArrayBuffer.empty[String]
    val state = new FakePipelineState(
      Vector(ImageAsset("pub", "issue", "001", "https://example.test/001.png", "images/001.png")),
      trace,
    )
    val submitter = new FakeSubmitter(trace)
    for
      root <- IO.blocking(Files.createTempDirectory("vpi-ocr-input"))
      result <- (for
        _ <- IO.blocking {
          Files.createDirectories(root.resolve("images"))
          Files.write(root.resolve("images/001.png"), Array[Byte](1, 2, 3))
        }
        storage = new FakeOutputStorage(trace)
        job = new FilesToOcrJob(settings(root), state, submitter, storage)
        result <- job.execute()
      yield result).guarantee(IO.blocking {
        Files.deleteIfExists(root.resolve("images/001.png"))
        Files.deleteIfExists(root.resolve("images"))
        Files.deleteIfExists(root)
      })
    yield
      assertEquals(trace.toVector, Vector("upload", "started", "vision", "submitted"))
      assertEquals(
        submitter.batches.map(_._1),
        Vector(Vector("gs://archive/vpi-ocr/inputs/images/001.png")),
      )
      assertEquals(result.submission, OcrSubmissionSummary(1))
      assertEquals(result.status, OcrStatusSummary(completed = 0, pending = 1))
      assertEquals(result.outputSync, OcrOutputSyncSummary(0, 0, Vector.empty))

  test("uncertain prior submission requires reconciliation before another Vision call"):
    val trace = scala.collection.mutable.ArrayBuffer.empty[String]
    val state = new FakePipelineState(
      Vector(ImageAsset("pub", "issue", "001", "https://example.test/001.png", "images/001.png")),
      trace,
      uncertain = Vector("pub/issue/001"),
    )
    val submitter = new FakeSubmitter(trace)
    val job = new FilesToOcrJob(
      settings(Path.of("/tmp/vpi-ocr-input")),
      state,
      submitter,
      new FakeOutputStorage(trace),
    )

    job.execute().attempt.map { result =>
      assert(result.swap.toOption.exists(_.isInstanceOf[OcrSubmissionNeedsReconciliation]))
      assertEquals(submitter.batches, Vector.empty)
      assertEquals(trace.toVector, Vector.empty)
    }

  private def settings(inputRoot: Path) = FilesToOcrSettings(
    inputRoot = inputRoot,
    gcsStaging = GcsStagingConfig("archive"),
    ocr = OcrConfig(languageHints = Vector("vi")),
    destination = Path.of("/tmp/vpi-ocr-output"),
    stagingDirectory = Path.of("/tmp/vpi-ocr-staging"),
    inputBatchSize = 1,
  )

private final class FakePipelineState(
    images: Vector[ImageAsset],
    trace: scala.collection.mutable.ArrayBuffer[String],
    uncertain: Vector[String] = Vector.empty,
) extends PipelineState[IO]:
  private var pending = Vector.empty[(String, Vector[String])]
  private var completedUris = Vector.empty[String]

  override def recordImageNormalized(asset: ImageAsset): IO[Unit] = IO.unit
  override def normalizedImages: IO[Vector[ImageAsset]] = IO.pure(images)
  override def uncertainOcrAssetKeys: IO[Vector[String]] = IO.pure(uncertain)

  override def recordSubmissionStarted(
      assetKeys: Vector[String],
      submissionId: String,
      outputPrefix: String,
  ): IO[Unit] = IO {
    trace += "started"
  }

  override def recordJobSubmitted(
      assetKeys: Vector[String],
      operationName: String,
      outputPrefix: String,
  ): IO[Unit] = IO {
    trace += "submitted"
    pending = pending :+ (outputPrefix -> assetKeys)
  }

  override def pendingOcrOutputPrefixes: IO[Vector[(String, Vector[String])]] =
    IO.pure(pending)

  override def recordOcrOutputAvailable(assetKeys: Vector[String], outputUris: Vector[String]): IO[Unit] = IO {
    completedUris = completedUris ++ outputUris
    pending = pending.filterNot(_._2 == assetKeys)
  }

  override def completedOcrOutputUris: IO[Vector[String]] = IO.pure(completedUris)

private final class FakeSubmitter(trace: scala.collection.mutable.ArrayBuffer[String])
    extends OcrBatchSubmitter[IO]:
  private var submitted = Vector.empty[(Vector[String], String, Vector[String])]
  def batches: Vector[(Vector[String], String, Vector[String])] = submitted

  override def submit(
      imageUris: Vector[String],
      outputPrefix: String,
      languageHints: Vector[String],
  ): IO[String] = IO {
    trace += "vision"
    submitted = submitted :+ ((imageUris, outputPrefix, languageHints))
    "operations/op-1"
  }

private final class FakeOutputStorage(
    trace: scala.collection.mutable.ArrayBuffer[String]
) extends OcrOutputStorage[IO]:
  override def listOutputs(outputPrefixes: Vector[String]): IO[Map[String, Vector[String]]] =
    IO.pure(Map.empty)
  override def upload(source: Path, destinationUri: String): IO[Unit] = IO {
    trace += "upload"
  }
  override def download(uri: String, destination: Path): IO[Unit] = IO.unit
