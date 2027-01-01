package document.helper

import cats.effect.IO
import java.nio.file.Files
import munit.CatsEffectSuite

final class PipelineStateSpec extends CatsEffectSuite:
  test("JSONL state replays submission and output events after reopening"):
    for
      directory <- IO.blocking(Files.createTempDirectory("document-helper-state-"))
      path = directory.resolve("events.jsonl")
      state <- JsonlPipelineState.open[IO](path)
      asset = ImageAsset(
        "pub",
        "issue",
        "001",
        "https://example.test/001.png",
        "images/001.png",
        width = Some(100),
        height = Some(200),
      )
      _ <- state.recordImageNormalized(asset)
      initialImages <- state.normalizedImages
      _ <- state.recordSubmissionStarted(
        Vector(asset.key),
        "submission-1",
        "gs://staging/outputs/jobs/submission-1/",
      )
      reopened <- JsonlPipelineState.open[IO](path)
      uncertain <- reopened.uncertainOcrAssetKeys
      _ <- reopened.recordJobSubmitted(
        Vector(asset.key),
        "operations/op-1",
        "gs://staging/outputs/jobs/submission-1/",
      )
      pending <- reopened.pendingOcrOutputPrefixes
      _ <- reopened.recordOcrOutputAvailable(
        Vector(asset.key),
        Vector("gs://staging/outputs/jobs/submission-1/result.json"),
      )
      afterOutput <- JsonlPipelineState.open[IO](path)
      outputUris <- afterOutput.completedOcrOutputUris
      stillPending <- afterOutput.pendingOcrOutputPrefixes
    yield
      assertEquals(initialImages, Vector(asset))
      assertEquals(uncertain, Vector(asset.key))
      assertEquals(pending, Vector("gs://staging/outputs/jobs/submission-1/" -> Vector(asset.key)))
      assertEquals(outputUris, Vector("gs://staging/outputs/jobs/submission-1/result.json"))
      assertEquals(stillPending, Vector.empty)

  test("recording the same normalized asset does not make a submitted image eligible again"):
    for
      directory <- IO.blocking(Files.createTempDirectory("pipeline-state-normalized-"))
      state <- JsonlPipelineState.open[IO](directory.resolve("events.jsonl"))
      asset = ImageAsset("pub", "issue", "001", "file:///scan.png", "issue/001.png")
      _ <- state.recordImageNormalized(asset)
      _ <- state.recordSubmissionStarted(Vector(asset.key), "submission-1", "gs://staging/out-1")
      _ <- state.recordJobSubmitted(Vector(asset.key), "operations/1", "gs://staging/out-1")
      _ <- state.recordImageNormalized(asset)
      eligible <- state.normalizedImages
      pending <- state.pendingOcrOutputPrefixes
    yield
      assertEquals(eligible, Vector.empty)
      assertEquals(pending, Vector("gs://staging/out-1" -> Vector(asset.key)))
