package vpi.ocr

import cats.effect.Sync
import com.google.cloud.vision.v1.{AsyncBatchAnnotateImagesRequest, ImageAnnotatorClient}
import com.google.longrunning.Operation

trait VisionClient[F[_]]:
  def submitBatch(request: AsyncBatchAnnotateImagesRequest): F[String]
  def getOperation(operationName: String): F[Operation]

final class GoogleVisionClient[F[_]: Sync](client: ImageAnnotatorClient)
    extends VisionClient[F]:
  override def submitBatch(request: AsyncBatchAnnotateImagesRequest): F[String] =
    Sync[F].blocking(client.asyncBatchAnnotateImagesAsync(request).getName)

  override def getOperation(operationName: String): F[Operation] =
    Sync[F].blocking(client.getOperationsClient.getOperation(operationName))
