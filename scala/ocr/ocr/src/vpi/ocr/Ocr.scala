package vpi.ocr

import cats.syntax.all.*
import com.google.cloud.vision.v1.{
  AnnotateImageRequest,
  AsyncBatchAnnotateImagesRequest,
  Feature,
  GcsDestination,
  Image,
  ImageContext,
  ImageSource,
  OutputConfig,
}
import scala.jdk.CollectionConverters.*

object Ocr:
  val DefaultOutputBatchSize = 20

  def submitBatch[F[_]](
      imageUris: Seq[String],
      gcsOutputPrefix: String,
      languageHints: Seq[String] = Seq.empty,
      client: VisionClient[F],
  )(using cats.Functor[F]): F[OcrBatchSubmission] =
    require(imageUris.nonEmpty, "imageUris must contain at least one URI")
    require(gcsOutputPrefix.nonEmpty, "gcsOutputPrefix must not be empty")

    val requests = imageUris.map { imageUri =>
      AnnotateImageRequest.newBuilder()
        .setImage(
          Image.newBuilder()
            .setSource(ImageSource.newBuilder().setImageUri(imageUri).build())
            .build()
        )
        .addFeatures(
          Feature.newBuilder().setType(Feature.Type.DOCUMENT_TEXT_DETECTION).build()
        )
        .setImageContext(ImageContext.newBuilder().addAllLanguageHints(languageHints.asJava).build())
        .build()
    }
    val outputConfig = OutputConfig.newBuilder()
      .setGcsDestination(GcsDestination.newBuilder().setUri(gcsOutputPrefix).build())
      .setBatchSize(DefaultOutputBatchSize)
      .build()
    val request = AsyncBatchAnnotateImagesRequest.newBuilder()
      .addAllRequests(requests.asJava)
      .setOutputConfig(outputConfig)
      .build()

    client.submitBatch(request).map(OcrBatchSubmission.apply)

  def getOperationStatus[F[_]](
      operationName: String,
      client: VisionClient[F],
  )(using cats.Functor[F]): F[OperationStatus] =
    require(operationName.nonEmpty, "operationName must not be empty")

    client.getOperation(operationName).map { operation =>
      if !operation.getDone then OperationPending(operationName)
      else if operation.hasError then
        OperationFailed(
          operationName,
          operation.getError.getCode,
          operation.getError.getMessage,
        )
      else OperationCompleted(operationName)
    }
