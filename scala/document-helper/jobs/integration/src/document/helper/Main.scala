package document.helper

import cats.effect.{ExitCode, IO, IOApp, Resource}
import cats.syntax.all.*
import com.google.cloud.storage.StorageOptions
import com.google.cloud.vision.v1.ImageAnnotatorClient
import java.nio.file.{Files, Path, Paths}
import javax.imageio.ImageIO
import scala.jdk.CollectionConverters.*
import sttp.client3.asynchttpclient.cats.AsyncHttpClientCatsBackend
import vpi.discovery.veridian.{HttpVeridianClient, VeridianDiscovery}
import vpi.images.{ImageNormalizationJob, ImageNormalizationSettings, PdfRenderSettings}
import vpi.ocr.GoogleVisionClient
import vpi.validation.{GeometryExpectation, OcrImageCoverage, OcrImageCoverageSettings, UriIdentityRule}

private[helper] enum CliAction:
  case Run, Download, Normalize, Ocr, ValidateOcr

private[helper] final case class ValidationCommand(
    settings: OcrImageCoverageSettings,
    reportPath: Option[Path],
)

private[helper] final case class CliCommand(
    action: CliAction,
    configPath: Option[Path],
    maxItems: Option[Int],
    validation: Option[ValidationCommand] = None,
)

private[helper] object CliCommand:
  val usage: String =
    """Usage:
      |  document-helper run --config <file.toml> [--max-items <count>]
      |  document-helper download --config <file.toml>
      |  document-helper normalize --config <file.toml>
      |  document-helper ocr run --config <file.toml> [--max-items <count>]
      |  document-helper validate-ocr --images <root> --ocr <root> [--report <file>]
      |""".stripMargin

  def parse(args: List[String]): Either[String, CliCommand] =
    val (action, options) = args match
      case "ocr" :: "run" :: tail => (CliAction.Ocr, tail)
      case "validate-ocr" :: tail => return parseValidationOptions(tail)
      case "run" :: tail => (CliAction.Run, tail)
      case "download" :: tail => (CliAction.Download, tail)
      case "normalize" :: tail => (CliAction.Normalize, tail)
      case "--help" :: Nil | "-h" :: Nil => return Left(usage)
      case _ => return Left(usage)

    parseOptions(action, options)

  private def parseOptions(action: CliAction, options: List[String]): Either[String, CliCommand] =
    var configPath: Option[Path] = None
    var maxItems: Option[Int] = None
    var remaining = options
    while remaining.nonEmpty do
      remaining match
        case "--config" :: value :: tail if configPath.isEmpty =>
          configPath = Some(Paths.get(value))
          remaining = tail
        case "--max-items" :: value :: tail if maxItems.isEmpty =>
          value.toIntOption match
            case Some(count) if count >= 0 => maxItems = Some(count)
            case _ => return Left("--max-items must be a non-negative integer")
          remaining = tail
        case Nil => remaining = Nil
        case flag :: _ => return Left(s"Unexpected or repeated argument '$flag'\n$usage")
    for
      path <- configPath.toRight(s"--config is required\n$usage")
      _ <- Either.cond(
        maxItems.isEmpty || action == CliAction.Run || action == CliAction.Ocr,
        (),
        "--max-items is only supported by run and ocr run",
      )
    yield CliCommand(action, Some(path), maxItems)

  private def parseValidationOptions(options: List[String]): Either[String, CliCommand] =
    var imageRoot: Option[Path] = None
    var ocrRoot: Option[Path] = None
    var reportPath: Option[Path] = None
    var localIssueSegment = 2
    var uriIssueSegment = 2
    var uriFilenameSegment = 1
    var pageGeometry = true
    var wordGeometry = true
    var remaining = options
    while remaining.nonEmpty do
      remaining match
        case "--images" :: value :: tail if imageRoot.isEmpty =>
          imageRoot = Some(Paths.get(value))
          remaining = tail
        case "--ocr" :: value :: tail if ocrRoot.isEmpty =>
          ocrRoot = Some(Paths.get(value))
          remaining = tail
        case "--report" :: value :: tail if reportPath.isEmpty =>
          reportPath = Some(Paths.get(value))
          remaining = tail
        case "--local-issue-segment-from-end" :: value :: tail =>
          parsePositiveInt(value, "--local-issue-segment-from-end") match
            case Left(error) => return Left(error)
            case Right(number) => localIssueSegment = number
          remaining = tail
        case "--uri-issue-segment-from-end" :: value :: tail =>
          parsePositiveInt(value, "--uri-issue-segment-from-end") match
            case Left(error) => return Left(error)
            case Right(number) => uriIssueSegment = number
          remaining = tail
        case "--uri-filename-segment-from-end" :: value :: tail =>
          parsePositiveInt(value, "--uri-filename-segment-from-end") match
            case Left(error) => return Left(error)
            case Right(number) => uriFilenameSegment = number
          remaining = tail
        case "--no-page-geometry" :: tail =>
          pageGeometry = false
          remaining = tail
        case "--no-word-geometry" :: tail =>
          wordGeometry = false
          remaining = tail
        case Nil => remaining = Nil
        case flag :: _ => return Left(s"Unexpected or repeated argument '$flag'\n$usage")

    for
      images <- imageRoot.toRight(s"--images is required\n$usage")
      ocr <- ocrRoot.toRight(s"--ocr is required\n$usage")
      _ <- Either.cond(
        uriIssueSegment != uriFilenameSegment,
        (),
        "URI issue and filename segments must be different",
      )
    yield CliCommand(
      CliAction.ValidateOcr,
      None,
      None,
      Some(
        ValidationCommand(
          OcrImageCoverageSettings(
            imageRoot = images,
            ocrRoot = ocr,
            uriIdentityRule = UriIdentityRule(uriIssueSegment, uriFilenameSegment),
            localIssueSegmentFromEnd = localIssueSegment,
            geometryExpectation = GeometryExpectation(pageGeometry, wordGeometry),
          ),
          reportPath,
        )
      ),
    )

  private def parsePositiveInt(value: String, flag: String): Either[String, Int] =
    value.toIntOption.filter(_ > 0).toRight(s"$flag must be a positive integer")

object Main extends IOApp:
  override def run(args: List[String]): IO[ExitCode] =
    CliCommand.parse(args) match
      case Left(message) => IO.println(message).as(if message == CliCommand.usage then ExitCode.Success else ExitCode.Error)
      case Right(command) if command.action == CliAction.ValidateOcr =>
        validateOcr(command.validation.getOrElse(
          throw IllegalStateException("missing validation command settings")
        )).as(ExitCode.Success)
          .handleErrorWith { error =>
            IO.println(s"document-helper: ${error.getMessage}").as(ExitCode.Error)
          }
      case Right(command) =>
        IO.blocking(CliWorkflowConfig.load(command.configPath.get))
          .flatMap { config =>
            command.action match
              case CliAction.Run =>
                download(config) *> normalize(config) *> runOcr(config, command.maxItems)
              case CliAction.Download => download(config)
              case CliAction.Normalize => normalize(config)
              case CliAction.Ocr => runOcr(config, command.maxItems)
              case CliAction.ValidateOcr => IO.raiseError[Unit](IllegalStateException("missing validation command"))
          }
          .as(ExitCode.Success)
          .handleErrorWith { error =>
            IO.println(s"document-helper: ${error.getMessage}").as(ExitCode.Error)
          }

  private def download(config: CliWorkflowConfig): IO[Unit] =
    AsyncHttpClientCatsBackend.resource[IO]().use { backend =>
      val discovery = config.veridianEndpoints.map { endpoints =>
        val client = HttpVeridianClient[IO](endpoints.catalogue, backend)
        VeridianDiscovery[IO](client, endpoints.imageServer)
      }
      val job = DocumentDownloadJob[IO](discovery, backend)
      job.execute(config.source, config.downloadRoot).compile.toVector.flatMap { results =>
        val downloaded = results.collect { case Right(item) => item }
        val errors = results.collect { case Left(error) => error }
        downloaded.traverse_(item => IO.println(s"downloaded ${item.relativePath}")) *>
          errors.traverse_(error => IO.println(s"discovery error: $error")) *>
          (if errors.nonEmpty then
             IO.raiseError[Unit](IllegalStateException(s"${errors.size} discovery error(s)"))
           else IO.println(s"Download complete: ${downloaded.size} asset(s)"))
      }
    }

  private def validateOcr(command: ValidationCommand): IO[Unit] =
    for
      report <- IO.blocking(OcrImageCoverage.validate(command.settings))
      rendered = OcrImageCoverage.renderText(report)
      _ <- command.reportPath match
        case Some(path) =>
          IO.blocking {
            Option(path.toAbsolutePath.normalize().getParent).foreach(Files.createDirectories(_))
            Files.writeString(path, rendered)
          } *> IO.println(s"Wrote OCR coverage report to $path")
        case None => IO.println(rendered)
    yield ()

  private def normalize(config: CliWorkflowConfig): IO[Unit] =
    for
      summary <- IO.blocking {
        new ImageNormalizationJob().execute(
          ImageNormalizationSettings(
            inputRoot = config.downloadRoot,
            outputRoot = config.normalizedRoot,
            pdf = PdfRenderSettings(config.pdfDpi),
          )
        )
      }
      state <- JsonlPipelineState.open[IO](config.stateFile)
      assets <- IO.blocking(summary.files.map(file => toImageAsset(config, file)))
      _ <- assets.traverse_(state.recordImageNormalized)
      _ <- IO.println(
        s"Normalization complete: ${summary.imagesWritten} written, " +
          s"${summary.inverted} inverted, ${summary.needsReview} need review"
      )
    yield ()

  private def toImageAsset(
      config: CliWorkflowConfig,
      file: vpi.images.NormalizedImageFile,
  ): ImageAsset =
    val issueId = issueIdFromPath(file.relativePath)
    val fileName = file.relativePath.getFileName.toString
    val pageId = fileName.lastIndexOf('.') match
      case index if index > 0 => fileName.substring(0, index)
      case _ => fileName
    val normalizedPath = config.normalizedRoot.resolve(file.relativePath)
    val image = ImageIO.read(normalizedPath.toFile)
    ImageAsset(
      publicationId = config.publicationId,
      issueId = issueId,
      pageId = pageId,
      sourceUrl = config.downloadRoot.resolve(file.sourceRelativePath).toUri.toString,
      relativePath = file.relativePath.iterator().asScala.map(_.toString).mkString("/"),
      width = Option(image).map(_.getWidth),
      height = Option(image).map(_.getHeight),
      issueLabel = Some(issueId),
      inverted = file.inverted,
      needsReview = file.needsReview,
    )

  private def issueIdFromPath(path: Path): String =
    val parts = path.iterator().asScala.map(_.toString).toVector
    val issueIndex = parts.indexOf("issues")
    if issueIndex >= 0 && issueIndex + 1 < parts.size then parts(issueIndex + 1)
    else Option(path.getParent).map(_.toString.replace('\\', '/')).filter(_.nonEmpty).getOrElse("root")

  private def runOcr(config: CliWorkflowConfig, maxItems: Option[Int]): IO[Unit] =
    val stateResource = Resource.eval(JsonlPipelineState.open[IO](config.stateFile))
    val visionResource = Resource.make(IO.blocking(ImageAnnotatorClient.create()))(client =>
      IO.blocking(client.close()).void
    )
    val storageResource = Resource.make(IO.blocking(StorageOptions.getDefaultInstance.getService))(client =>
      IO.blocking(client.close()).void
    )

    (stateResource, visionResource, storageResource).tupled.use { case (state, vision, storage) =>
      val submitter = VisionOcrBatchSubmitter[IO](GoogleVisionClient[IO](vision))
      val outputStorage = GoogleCloudOcrStorage[IO](storage)
      val job = FilesToOcrJob(config.ocrSettings, state, submitter, outputStorage)
      job.execute(maxItems).flatMap { result =>
        IO.println(
          s"OCR pass complete: ${result.submission.submitted} submitted, " +
            s"${result.status.completed} completed, ${result.status.pending} pending, " +
            s"${result.outputSync.downloaded} output file(s) downloaded"
        )
      }
    }
