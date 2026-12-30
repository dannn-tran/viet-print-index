package vpi.ocr

import cats.effect.IO
import cats.effect.Ref
import com.google.cloud.vision.v1.AsyncBatchAnnotateImagesRequest
import com.google.longrunning.Operation
import com.google.rpc.Status
import munit.CatsEffectSuite

final class OcrSpec extends CatsEffectSuite:
  test("submitting a batch builds a document OCR request and returns operation name"):
    for
      requests <- Ref.of[IO, Vector[AsyncBatchAnnotateImagesRequest]](Vector.empty)
      client = new RecordingVisionClient(
        requests,
        "projects/p/operations/op-1",
        Operation.newBuilder().build(),
      )
      result <- Ocr.submitBatch(
        Seq("gs://bucket/images/page-1.png", "gs://bucket/images/page-2.png"),
        "gs://bucket/ocr/run-1/batch-0/",
        Seq("vi"),
        client,
      )
      submitted <- requests.get
    yield
      assertEquals(result, OcrBatchSubmission("projects/p/operations/op-1"))
      assertEquals(submitted.size, 1)
      val request = submitted.head
      assertEquals(request.getRequestsCount, 2)
      assertEquals(request.getRequests(0).getImage.getSource.getImageUri,
        "gs://bucket/images/page-1.png")
      assertEquals(request.getRequests(0).getFeatures(0).getType,
        com.google.cloud.vision.v1.Feature.Type.DOCUMENT_TEXT_DETECTION)
      assertEquals(request.getRequests(0).getImageContext.getLanguageHintsList,
        java.util.List.of("vi"))
      assertEquals(request.getOutputConfig.getGcsDestination.getUri,
        "gs://bucket/ocr/run-1/batch-0/")
      assertEquals(request.getOutputConfig.getBatchSize, 20)

  test("empty image batch is rejected before calling Vision"):
    val client = new RecordingVisionClient(
      Ref.unsafe[IO, Vector[AsyncBatchAnnotateImagesRequest]](Vector.empty),
      "unused",
      Operation.newBuilder().build(),
    )

    intercept[IllegalArgumentException] {
      Ocr.submitBatch(Seq.empty, "gs://bucket/output/", client = client)
    }

  test("operation status distinguishes pending, completed, and failed"):
    val pending = Operation.newBuilder().setName("op-pending").build()
    val completed = Operation.newBuilder().setName("op-complete").setDone(true).build()
    val failed = Operation.newBuilder()
      .setName("op-failed")
      .setDone(true)
      .setError(Status.newBuilder().setCode(13).setMessage("provider failure"))
      .build()

    for
      pendingClient <- RecordingVisionClient.create(pending)
      completedClient <- RecordingVisionClient.create(completed)
      failedClient <- RecordingVisionClient.create(failed)
      pendingStatus <- Ocr.getOperationStatus("op-pending", pendingClient)
      completedStatus <- Ocr.getOperationStatus("op-complete", completedClient)
      failedStatus <- Ocr.getOperationStatus("op-failed", failedClient)
    yield
      assertEquals(pendingStatus, OperationPending("op-pending"))
      assertEquals(completedStatus, OperationCompleted("op-complete"))
      assertEquals(failedStatus, OperationFailed("op-failed", 13, "provider failure"))

  test("empty operation name is rejected before checking status"):
    val client = new RecordingVisionClient(
      Ref.unsafe[IO, Vector[AsyncBatchAnnotateImagesRequest]](Vector.empty),
      "unused",
      Operation.newBuilder().build(),
    )

    intercept[IllegalArgumentException] {
      Ocr.getOperationStatus("", client)
    }

private final class RecordingVisionClient(
    requests: Ref[IO, Vector[AsyncBatchAnnotateImagesRequest]],
    submissionName: String,
    operation: Operation,
) extends VisionClient[IO]:
  override def submitBatch(request: AsyncBatchAnnotateImagesRequest): IO[String] =
    requests.update(_ :+ request).as(submissionName)

  override def getOperation(operationName: String): IO[Operation] = IO.pure(operation)

private object RecordingVisionClient:
  def create(operation: Operation): IO[RecordingVisionClient] =
    Ref.of[IO, Vector[AsyncBatchAnnotateImagesRequest]](Vector.empty)
      .map(new RecordingVisionClient(_, "unused", operation))
