package vpi.jobs

import java.nio.file.Path

final case class ImageAsset(
    publicationId: String,
    issueId: String,
    pageId: String,
    sourceUrl: String,
    targetPath: String,
    width: Option[Int] = None,
    height: Option[Int] = None,
    issueLabel: Option[String] = None,
    inverted: Boolean = false,
    needsReview: Boolean = false,
):
  def key: String = s"$publicationId/$issueId/$pageId"

sealed trait TargetStorage
final case class LocalTarget(root: Path, ocrOutputPrefix: String = "ocr")
    extends TargetStorage
final case class GcsTarget(
    project: String,
    bucket: String,
    ocrOutputPrefix: String,
) extends TargetStorage

final case class OcrConfig(
    languageHints: Vector[String] = Vector.empty,
    stagingProject: Option[String] = None,
    stagingBucket: Option[String] = None,
    stagingPrefix: String = "vpi-ocr",
)

final case class FilesToOcrSettings(
    target: TargetStorage,
    ocr: OcrConfig,
    destination: Path,
    stagingDirectory: Path,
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
