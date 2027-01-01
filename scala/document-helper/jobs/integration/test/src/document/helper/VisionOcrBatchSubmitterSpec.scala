package document.helper

import cats.effect.IO
import cats.effect.Ref
import com.google.cloud.vision.v1.AsyncBatchAnnotateImagesRequest
import com.google.longrunning.Operation
import munit.CatsEffectSuite
import vpi.ocr.VisionClient

final class VisionOcrBatchSubmitterSpec extends CatsEffectSuite:
  test("adapter delegates document OCR request to vpi-ocr"):
    for
      captured <- Ref.of[IO, Option[AsyncBatchAnnotateImagesRequest]](None)
      client = new FakeVisionClient(captured)
      submitter = new VisionOcrBatchSubmitter[IO](client)
      operationName <- submitter.submit(
        Vector("gs://archive/images/001.png"),
        "gs://archive/ocr/batch-1/",
        Vector("vi"),
      )
      request <- captured.get
    yield
      assertEquals(operationName, "operations/op-1")
      assertEquals(request.map(_.getRequestsCount), Some(1))
      assertEquals(
        request.map(_.getRequests(0).getFeatures(0).getType),
        Some(com.google.cloud.vision.v1.Feature.Type.DOCUMENT_TEXT_DETECTION),
      )

private final class FakeVisionClient(
    captured: Ref[IO, Option[AsyncBatchAnnotateImagesRequest]],
) extends VisionClient[IO]:
  override def submitBatch(request: AsyncBatchAnnotateImagesRequest): IO[String] =
    captured.set(Some(request)).as("operations/op-1")

  override def getOperation(operationName: String): IO[Operation] =
    IO.pure(Operation.newBuilder().build())
