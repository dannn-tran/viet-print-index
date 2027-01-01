package document.helper

import java.nio.file.Path

final case class ImageAsset(
    publicationId: String,
    issueId: String,
    pageId: String,
    sourceUrl: String,
    relativePath: String,
    width: Option[Int] = None,
    height: Option[Int] = None,
    issueLabel: Option[String] = None,
    inverted: Boolean = false,
    needsReview: Boolean = false,
):
  def key: String = s"$publicationId/$issueId/$pageId"

final case class OcrConfig(languageHints: Vector[String] = Vector.empty)

final case class GcsStagingConfig(bucket: String, prefix: String = "vpi-ocr")

final case class FilesToOcrSettings(
    inputRoot: Path,
    gcsStaging: GcsStagingConfig,
    ocr: OcrConfig,
    destination: Path,
    stagingDirectory: Path,
    ocrOutputPrefix: String = "ocr",
    inputBatchSize: Int = 100,
)

final case class OcrSubmissionSummary(submitted: Int)
final case class OcrStatusSummary(completed: Int, pending: Int)
final case class OcrOutputSyncSummary(
    downloaded: Int,
    alreadyPresent: Int,
    paths: Vector[Path],
)
final case class FilesToOcrJobResult(
    submission: OcrSubmissionSummary,
    status: OcrStatusSummary,
    outputSync: OcrOutputSyncSummary,
)

final class OcrSubmissionNeedsReconciliation(val assetKeys: Vector[String])
    extends RuntimeException(
      "OCR submission outcome is unknown for assets: " + assetKeys.mkString(", ")
    )

final case class EventRecord(event: String, assetKey: String, at: String, data: io.circe.Json)
