package vpi.jobs

import cats.effect.kernel.Async
import cats.effect.syntax.all.*
import cats.syntax.all.*
import fs2.Stream
import java.nio.file.{Files, Path, StandardCopyOption}
import java.net.URI
import java.util.UUID
import scala.util.Try

final class FilesToOcrJob[F[_]: Async](
    settings: FilesToOcrSettings,
    state: PipelineState[F],
    submitter: OcrBatchSubmitter[F],
    storage: OcrOutputStorage[F],
):
  require(settings.inputBatchSize > 0, "inputBatchSize must be positive")
  private val staging = resolveStagingLocation(settings.target, settings.ocr)
    .fold(throw _, identity)

  def execute(maxItems: Option[Int] = None): F[FilesToOcrJobResult] =
    maxItems.foreach(limit => require(limit >= 0, "maxItems must not be negative"))
    for
      submission <- submitNormalizedImages(maxItems)
      status <- checkOutputs
      outputSync <- syncOutputs
    yield FilesToOcrJobResult(submission, status, outputSync)

  private def submitNormalizedImages(maxItems: Option[Int]): F[OcrSubmissionSummary] =
    for
      uncertain <- state.uncertainOcrAssetKeys
      _ <- if uncertain.nonEmpty then
        Async[F].raiseError[Unit](OcrSubmissionNeedsReconciliation(uncertain))
      else Async[F].unit
      images <- state.normalizedImages
      selected = maxItems.fold(images)(images.take)
      staged <- Stream.emits(selected).covary[F].evalMap(imageInput).compile.toVector
      distinct = staged.distinctBy(_._1)
      _ <- Stream.emits(distinct.grouped(settings.inputBatchSize).toVector)
        .covary[F]
        .evalMap(submitBatch)
        .compile
        .drain
    yield OcrSubmissionSummary(selected.size)

  private def imageInput(asset: ImageAsset): F[(String, ImageAsset)] =
    settings.target match
      case GcsTarget(_, bucket, _) =>
        Async[F].pure(s"gs://$bucket/${asset.targetPath}" -> asset)
      case LocalTarget(root, _) =>
        val objectName = s"${staging.inputPrefix}/${asset.targetPath}"
        val uri = s"gs://${staging.bucket}/$objectName"
        Async[F].blocking(resolveLocalPath(root, asset.targetPath))
          .flatMap(source => storage.upload(source, uri).as(uri -> asset))

  private def submitBatch(batch: Vector[(String, ImageAsset)]): F[Unit] =
    val submissionId = UUID.randomUUID().toString.replace("-", "")
    val assetKeys = batch.map(_._2.key)
    val prefix = s"gs://${staging.bucket}/${staging.outputPrefix}/jobs/$submissionId/batch_0/"
    for
      _ <- state.recordSubmissionStarted(assetKeys, submissionId, prefix)
      operationName <- submitter.submit(batch.map(_._1), prefix, settings.ocr.languageHints)
      _ <- state.recordJobSubmitted(assetKeys, operationName, prefix)
    yield ()

  private def checkOutputs: F[OcrStatusSummary] =
    state.pendingOcrOutputPrefixes.flatMap { pending =>
      if pending.isEmpty then Async[F].pure(OcrStatusSummary(0, 0))
      else
        val prefixes = pending.map(_._1)
        storage.listOutputs(prefixes).flatMap { outputs =>
          pending.traverse { case (prefix, assetKeys) =>
            outputs.getOrElse(prefix, Vector.empty) match
              case outputUris if outputUris.nonEmpty =>
                state.recordOcrOutputAvailable(assetKeys, outputUris)
                  .as(OcrStatusSummary(completed = assetKeys.size, pending = 0))
              case _ => Async[F].pure(OcrStatusSummary(completed = 0, pending = assetKeys.size))
          }.map(_.foldLeft(OcrStatusSummary(0, 0)) { (total, current) =>
            OcrStatusSummary(
              total.completed + current.completed,
              total.pending + current.pending,
            )
          })
        }
    }

  private def syncOutputs: F[OcrOutputSyncSummary] =
    for
      outputUris <- state.completedOcrOutputUris
      roots <- validateSyncRoots
      result <- Stream.emits(outputUris.distinct).covary[F]
        .evalMap(uri => syncOneOutput(uri, roots._1, roots._2))
        .compile
        .fold(OcrOutputSyncSummary(0, 0, Vector.empty)) { (summary, next) =>
          summary.copy(
            downloaded = summary.downloaded + next.downloaded,
            alreadyPresent = summary.alreadyPresent + next.alreadyPresent,
            paths = summary.paths ++ next.paths,
          )
        }
    yield result

  private def validateSyncRoots: F[(Path, Path)] = Async[F].blocking {
    val destination = settings.destination.toAbsolutePath.normalize()
    val staging = settings.stagingDirectory.toAbsolutePath.normalize()
    require(
      destination != staging && !destination.startsWith(staging) && !staging.startsWith(destination),
      "stagingDirectory must be separate from destination",
    )
    destination -> staging
  }

  private def syncOneOutput(uri: String, destinationRoot: Path, stagingRoot: Path)
      : F[OcrOutputSyncSummary] =
    Async[F].fromEither(outputPath(uri)).flatMap { relative =>
      val destination = relative.parts.foldLeft(destinationRoot) { (path, part) =>
        path.resolve(part)
      }
      Async[F].blocking(Files.exists(destination)).flatMap {
        case true => Async[F].pure(OcrOutputSyncSummary(0, 1, Vector(destination)))
        case false =>
          for
            _ <- Async[F].blocking {
              Files.createDirectories(destination.getParent)
              Files.createDirectories(stagingRoot)
            }
            tempDirectory <- Async[F].blocking(Files.createTempDirectory(stagingRoot, "ocr-"))
            staged = tempDirectory.resolve(relative.fileName)
            _ <- (storage.download(uri, staged) *> publish(staged, destination))
              .guarantee(Async[F].blocking {
                Files.deleteIfExists(staged)
                Files.deleteIfExists(tempDirectory)
              })
          yield OcrOutputSyncSummary(1, 0, Vector(destination))
      }
    }

  private def publish(staged: Path, destination: Path): F[Unit] = Async[F].blocking {
    val temporary = Files.createTempFile(destination.getParent, s".${destination.getFileName}.", ".partial")
    try
      Files.copy(staged, temporary, StandardCopyOption.REPLACE_EXISTING)
      Files.move(
        temporary,
        destination,
        StandardCopyOption.ATOMIC_MOVE,
        StandardCopyOption.REPLACE_EXISTING,
      )
    finally Files.deleteIfExists(temporary)
  }

  private def outputPath(uri: String): Either[IllegalArgumentException, RelativeOutputPath] =
    Try(new URI(uri)).toEither.leftMap(error => IllegalArgumentException(error.getMessage))
      .flatMap { value =>
        val prefix = staging.outputPrefix.stripSuffix("/") + "/"
        val objectPath = Option(value.getPath).getOrElse("").stripPrefix("/")
        val durablePrefix = staging.durableOutputPrefix.replaceAll("^/+|/+$", "")
        val relative = objectPath.stripPrefix(prefix)
        val allParts = (durablePrefix + "/" + relative).split("/", -1).toVector
        for
          _ <- Either.cond(
            value.getScheme == "gs" && value.getHost == staging.bucket,
            (),
            IllegalArgumentException(s"OCR output URI has an unexpected bucket: $uri"),
          )
          _ <- Either.cond(
            objectPath.startsWith(prefix),
            (),
            IllegalArgumentException(s"OCR output URI is outside the configured prefix: $uri"),
          )
          _ <- Either.cond(
            allParts.nonEmpty && allParts.forall(safePathPart),
            (),
            IllegalArgumentException(s"OCR output URI has an unsafe object path: $uri"),
          )
        yield RelativeOutputPath(allParts)
      }

private final case class RelativeOutputPath(parts: Vector[String]):
  def fileName: String = parts.last

private final case class StagingDetails(
    bucket: String,
    inputPrefix: String,
    outputPrefix: String,
    durableOutputPrefix: String,
)

private def resolveStagingLocation(
    target: TargetStorage,
    config: OcrConfig,
): Either[IllegalArgumentException, StagingDetails] = target match
  case GcsTarget(_, bucket, outputPrefix) =>
    if bucket.nonEmpty && safeRelative(outputPrefix) then
      Right(StagingDetails(bucket, s"$outputPrefix/inputs", outputPrefix, outputPrefix))
    else Left(IllegalArgumentException("GCS bucket and OCR output prefix must be non-empty safe values"))
  case LocalTarget(_, outputPrefix) =>
    for
      bucket <- config.stagingBucket.filter(_.nonEmpty)
        .toRight(IllegalArgumentException("ocr.stagingBucket is required for a local target"))
      _ <- config.stagingProject.filter(_.nonEmpty)
        .toRight(IllegalArgumentException("ocr.stagingProject is required for a local target"))
      _ <- Either.cond(
        safeRelative(outputPrefix),
        (),
        IllegalArgumentException("local OCR output prefix must be a safe relative path"),
      )
      prefix = config.stagingPrefix.replaceAll("^/+|/+$", "")
      _ <- Either.cond(
        prefix.nonEmpty && safeRelative(prefix),
        (),
        IllegalArgumentException("ocr.stagingPrefix must be a safe relative path"),
      )
    yield StagingDetails(bucket, s"$prefix/inputs", s"$prefix/outputs", outputPrefix)

private def resolveLocalPath(root: Path, relative: String): Path =
  val parts = relative.split("/", -1).toVector
  require(parts.nonEmpty && parts.forall(p => p.nonEmpty && p != "." && p != ".."),
    s"OCR image path is unsafe: $relative")
  val base = root.toRealPath()
  val resolved = parts.foldLeft(base) { (path, part) => path.resolve(part) }.toRealPath()
  require(resolved.startsWith(base), s"OCR image path escapes local target: $relative")
  resolved

private def safeRelative(value: String): Boolean =
  value.nonEmpty && value.split("/", -1).forall(safePathPart)

private def safePathPart(value: String): Boolean =
  value.nonEmpty && value != "." && value != ".."
