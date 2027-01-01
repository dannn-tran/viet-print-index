package document.helper

import java.nio.file.{Path, Paths}
import java.time.LocalDate
import java.time.format.DateTimeParseException
import org.tomlj.{Toml, TomlParseResult, TomlTable}
import scala.jdk.CollectionConverters.*
import sttp.model.Uri

final case class VeridianEndpoints(catalogue: Uri, imageServer: Uri)

final case class CliWorkflowConfig(
    publicationId: String,
    source: DownloadSource,
    veridianEndpoints: Option[VeridianEndpoints],
    downloadRoot: Path,
    normalizedRoot: Path,
    pdfDpi: Int,
    stateFile: Path,
    ocrSettings: FilesToOcrSettings,
)

object CliWorkflowConfig:
  private val WorkflowKind = "download-normalize-ocr"

  /** Parse the supported TOML workflow variant and resolve its paths beside the config file. */
  def load(configPath: Path): CliWorkflowConfig =
    val absoluteConfig = configPath.toAbsolutePath.normalize()
    val document = Toml.parse(java.nio.file.Files.readString(absoluteConfig))
    if document.hasErrors then
      val messages = document.errors().asScala.map(_.toString).mkString("\n")
      throw IllegalArgumentException(s"Invalid TOML in $absoluteConfig:\n$messages")
    fromDocument(document, Option(absoluteConfig.getParent).getOrElse(Path.of(".")))

  private def fromDocument(document: TomlParseResult, baseDirectory: Path): CliWorkflowConfig =
    val workflow = requiredTable(document, "workflow")
    val kind = requiredString(workflow, "kind")
    require(kind == WorkflowKind, s"workflow.kind must be '$WorkflowKind', got '$kind'")
    val publicationId = requiredString(workflow, "publication_id")
    val sourceTable = requiredTable(document, "source")
    val (source, endpoints) = parseSource(sourceTable, publicationId, baseDirectory)

    val download = requiredTable(document, "download")
    val normalize = requiredTable(document, "normalize")
    val ocr = requiredTable(document, "ocr")
    val downloadRoot = pathValue(download, "destination", baseDirectory)
    val normalizedRoot = pathValue(normalize, "output", baseDirectory)
    val pdfDpi = optionalInt(normalize, "pdf_dpi", 300)
    require(pdfDpi > 0, "normalize.pdf_dpi must be positive")

    val stateFile = pathValue(ocr, "state_file", baseDirectory)
    val destination = pathValue(ocr, "destination", baseDirectory)
    val stagingDirectory = pathValue(ocr, "staging_directory", baseDirectory)
    val inputBatchSize = optionalInt(ocr, "input_batch_size", 100)
    require(inputBatchSize > 0, "ocr.input_batch_size must be positive")
    val languageHints = optionalStringArray(ocr, "language_hints")
    val bucket = requiredString(ocr, "gcs_bucket")
    val gcsPrefix = optionalString(ocr, "gcs_prefix").getOrElse("document-helper")
    val outputPrefix = optionalString(ocr, "output_prefix").getOrElse("ocr")

    CliWorkflowConfig(
      publicationId,
      source,
      endpoints,
      downloadRoot,
      normalizedRoot,
      pdfDpi,
      stateFile,
      FilesToOcrSettings(
        inputRoot = normalizedRoot,
        gcsStaging = GcsStagingConfig(bucket, gcsPrefix),
        ocr = OcrConfig(languageHints),
        destination = destination,
        stagingDirectory = stagingDirectory,
        ocrOutputPrefix = outputPrefix,
        inputBatchSize = inputBatchSize,
      ),
    )

  private def parseSource(
      table: TomlTable,
      publicationId: String,
      baseDirectory: Path,
  ): (DownloadSource, Option[VeridianEndpoints]) =
    requiredString(table, "kind") match
      case "veridian" =>
        val catalogue = requiredUri(table, "catalogue_url")
        val imageServer = requiredUri(table, "image_server_url")
        val titleId = requiredString(table, "title_id")
        val fromDate = dateValue(table, "from")
        val toDate = dateValue(table, "to")
        require(!fromDate.isAfter(toDate), "source.from must not be after source.to")
        (
          DownloadSource.Veridian(publicationId, titleId, fromDate, toDate),
          Some(VeridianEndpoints(catalogue, imageServer)),
        )
      case "pdf-links" =>
        val pageUrl = requiredUri(table, "page_url")
        val relativeDirectory = optionalString(table, "relative_directory")
          .map(Path.of(_)).getOrElse(Path.of("pdfs"))
        require(!relativeDirectory.isAbsolute, "source.relative_directory must be relative")
        require(
          !relativeDirectory.iterator().asScala.exists(_.toString == ".."),
          "source.relative_directory may not contain '..'",
        )
        (DownloadSource.WebPagePdfLinks(pageUrl, relativeDirectory), None)
      case other =>
        throw IllegalArgumentException(
          s"Unsupported source.kind '$other'; expected 'veridian' or 'pdf-links'"
        )

  private def requiredTable(document: TomlParseResult, name: String): TomlTable =
    Option(document.getTable(name)).getOrElse(throw IllegalArgumentException(s"Missing [$name] table"))

  private def requiredString(table: TomlTable, key: String): String =
    optionalString(table, key).filter(_.trim.nonEmpty)
      .getOrElse(throw IllegalArgumentException(s"Missing or empty required field '$key'"))

  private def optionalString(table: TomlTable, key: String): Option[String] =
    if !table.contains(key) then None
    else Option(table.getString(key)).orElse(
      throw IllegalArgumentException(s"'$key' must be a string")
    )

  private def requiredUri(table: TomlTable, key: String): Uri =
    val value = requiredString(table, key)
    val uri = Uri.parse(value).fold(
      error => throw IllegalArgumentException(s"Invalid '$key' value '$value': $error"),
      identity,
    )
    val scheme = Option(java.net.URI.create(value).getScheme).getOrElse("").toLowerCase(java.util.Locale.ROOT)
    require(scheme == "http" || scheme == "https", s"'$key' must use HTTP or HTTPS")
    uri

  private def dateValue(table: TomlTable, key: String): LocalDate =
    val value = requiredString(table, key)
    try LocalDate.parse(value)
    catch
      case _: DateTimeParseException =>
        throw IllegalArgumentException(s"'$key' must be an ISO date: '$value'")

  private def pathValue(table: TomlTable, key: String, baseDirectory: Path): Path =
    val path = Paths.get(requiredString(table, key))
    if path.isAbsolute then path.normalize() else baseDirectory.resolve(path).normalize()

  private def optionalInt(table: TomlTable, key: String, default: Int): Int =
    if !table.contains(key) then default
    else Option(table.getLong(key)).map { value =>
      require(
        value >= Int.MinValue && value <= Int.MaxValue,
        s"'$key' is outside the supported integer range",
      )
      value.toInt
    }.getOrElse(throw IllegalArgumentException(s"'$key' must be an integer"))

  private def optionalStringArray(table: TomlTable, key: String): Vector[String] =
    if !table.contains(key) then Vector.empty
    else Option(table.getArray(key)) match
      case None => throw IllegalArgumentException(s"'$key' must be an array of strings")
      case Some(values) =>
        (0 until values.size()).map { index =>
          Option(values.getString(index)).getOrElse(
            throw IllegalArgumentException(s"'$key' entries must be strings")
          )
        }.toVector
