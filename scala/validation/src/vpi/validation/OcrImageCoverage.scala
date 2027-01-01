package vpi.validation

import io.circe.Json
import io.circe.parser.parse
import java.net.URI
import java.nio.file.{Files, Path}
import scala.jdk.CollectionConverters.*

final case class ImageIdentity(issue: String, filename: String)

final case class UriIdentityRule(
    issueSegmentFromEnd: Int = 2,
    filenameSegmentFromEnd: Int = 1,
):
  require(issueSegmentFromEnd > 0, "issueSegmentFromEnd must be positive")
  require(filenameSegmentFromEnd > 0, "filenameSegmentFromEnd must be positive")
  require(issueSegmentFromEnd != filenameSegmentFromEnd, "issue and filename segments must differ")

final case class GeometryExpectation(
    page: Boolean = true,
    word: Boolean = true,
)

final case class OcrImageCoverageSettings(
    imageRoot: Path,
    ocrRoot: Path,
    uriIdentityRule: UriIdentityRule = UriIdentityRule(),
    localIssueSegmentFromEnd: Int = 2,
    geometryExpectation: GeometryExpectation = GeometryExpectation(),
    imageExtensions: Set[String] = Set("jpg", "jpeg", "png", "tif", "tiff"),
):
  require(localIssueSegmentFromEnd > 0, "localIssueSegmentFromEnd must be positive")
  require(imageExtensions.forall(ext => ext.nonEmpty && !ext.startsWith(".")))

enum TextStatus:
  case Usable, Empty, Missing

enum CoverageExceptionCode:
  case InvalidImagePath
  case DuplicateImageIdentity
  case InvalidJson
  case InvalidResponseDocument
  case MissingUri
  case InvalidUri
  case UnmatchedUri
  case MissingResponse
  case DuplicateResponse
  case EmptyRecognizedText
  case MissingRecognizedText
  case MissingPageGeometry
  case MissingWordGeometry

final case class CoverageException(
    code: CoverageExceptionCode,
    detail: String,
    identity: Option[ImageIdentity] = None,
    batch: Option[String] = None,
    jsonFile: Option[String] = None,
    responseIndexes: Vector[Int] = Vector.empty,
    uri: Option[String] = None,
    imagePaths: Vector[String] = Vector.empty,
)

final case class MatchedImageResponse(
    identity: ImageIdentity,
    imagePath: String,
    uri: String,
    batch: String,
    jsonFile: String,
    responseIndex: Int,
    textStatus: TextStatus,
    hasPageGeometry: Boolean,
    hasWordGeometry: Boolean,
)

final case class IssueCoverageSummary(
    issue: String,
    expectedImages: Int,
    imagesWithOneResponse: Int,
    imagesWithoutResponse: Int,
    imagesWithDuplicateResponses: Int,
    emptyTextResponses: Int,
    missingTextResponses: Int,
    missingPageGeometryResponses: Int,
    missingWordGeometryResponses: Int,
    exceptionCount: Int,
)

final case class BatchCoverageSummary(
    batch: String,
    responses: Int,
    matchedResponses: Int,
    unmatchedResponses: Int,
    duplicateResponses: Int,
    emptyTextResponses: Int,
    missingTextResponses: Int,
    missingPageGeometryResponses: Int,
    missingWordGeometryResponses: Int,
    exceptionCount: Int,
)

final case class OcrImageCoverageReport(
    expectedImages: Int,
    responseCount: Int,
    imagesWithOneResponse: Int,
    imagesWithoutResponse: Int,
    imagesWithDuplicateResponses: Int,
    unmatchedResponses: Int,
    emptyTextResponses: Int,
    missingTextResponses: Int,
    missingPageGeometryResponses: Int,
    missingWordGeometryResponses: Int,
    issues: Vector[IssueCoverageSummary],
    batches: Vector[BatchCoverageSummary],
    matchedPairs: Vector[MatchedImageResponse],
    exceptions: Vector[CoverageException],
)

/** Validate OCR response identity and coverage against a local page-image inventory. */
object OcrImageCoverage:
  def validate(settings: OcrImageCoverageSettings): OcrImageCoverageReport =
    val imageRoot = settings.imageRoot.toAbsolutePath.normalize()
    val ocrRoot = settings.ocrRoot.toAbsolutePath.normalize()
    require(Files.isDirectory(imageRoot), s"image root is not a directory: $imageRoot")
    require(Files.isDirectory(ocrRoot), s"OCR root is not a directory: $ocrRoot")

    val exceptions = Vector.newBuilder[CoverageException]
    val inventory = buildInventory(
      imageRoot,
      settings.imageExtensions,
      settings.localIssueSegmentFromEnd,
      exceptions,
    )
    val responses = readResponses(ocrRoot, settings.uriIdentityRule, exceptions)
    val responseByIdentity = responses.flatMap(response => response.identity.map(_ -> response)).groupMap(_._1)(_._2)

    val inventoryByIdentity = inventory.groupMap(_._1)(_._2)
    val uniqueInventory = inventoryByIdentity.filter(_._2.size == 1)
    inventoryByIdentity.foreach { case (identity, paths) =>
      if paths.size > 1 then
        exceptions += CoverageException(
          CoverageExceptionCode.DuplicateImageIdentity,
          s"${paths.size} local images share this issue and filename identity",
          identity = Some(identity),
          imagePaths = paths,
        )
    }

    uniqueInventory.keys.foreach { identity =>
      val matching = responseByIdentity.getOrElse(identity, Vector.empty)
      if matching.isEmpty then
        exceptions += CoverageException(
          CoverageExceptionCode.MissingResponse,
          "local image has no OCR response with a matching context.uri",
          identity = Some(identity),
          imagePaths = inventoryByIdentity.getOrElse(identity, Vector.empty),
        )
      else if matching.size > 1 then
        matching.groupBy(_.batch).foreach { case (batch, batchResponses) =>
          exceptions += CoverageException(
            CoverageExceptionCode.DuplicateResponse,
            s"${matching.size} OCR responses across ${matching.map(_.batch).distinct.size} batch(es) map to this local image",
            identity = Some(identity),
            batch = Some(batch),
            jsonFile = Some(batchResponses.map(_.jsonFile).distinct.mkString(", ")),
            responseIndexes = batchResponses.map(_.responseIndex),
            imagePaths = inventoryByIdentity.getOrElse(identity, Vector.empty),
          )
        }
      matching.foreach { response =>
        response.textStatus match
          case TextStatus.Empty =>
            exceptions += response.exception(CoverageExceptionCode.EmptyRecognizedText,
              "matched OCR response has empty or whitespace-only recognized text")
          case TextStatus.Missing =>
            exceptions += response.exception(CoverageExceptionCode.MissingRecognizedText,
              "matched OCR response has no fullTextAnnotation.text")
          case TextStatus.Usable => ()
        if settings.geometryExpectation.page && !response.hasPageGeometry then
          exceptions += response.exception(CoverageExceptionCode.MissingPageGeometry,
            "matched OCR response has no usable page dimensions")
        if settings.geometryExpectation.word && !response.hasWordGeometry then
          exceptions += response.exception(CoverageExceptionCode.MissingWordGeometry,
            "matched OCR response has no word with a usable four-point bounding polygon")
      }
    }

    responses.filter(_.identity.isEmpty).foreach { response =>
      response.unmatchedCode.foreach { code =>
        exceptions += response.exception(code, response.unmatchedDetail)
      }
    }
    responses.filter(r => r.identity.exists(identity => !uniqueInventory.contains(identity))).foreach { response =>
      exceptions += response.exception(
        CoverageExceptionCode.UnmatchedUri,
        s"context.uri does not map to a local image identity: ${response.uri.getOrElse("<missing>")}",
      )
    }

    val allExceptions = exceptions.result().map { exception =>
      exception.identity match
        case Some(identity) if exception.imagePaths.isEmpty =>
          exception.copy(imagePaths = inventoryByIdentity.getOrElse(identity, Vector.empty))
        case _ => exception
    }
    val issues = summarizeIssues(
      inventoryByIdentity,
      responseByIdentity,
      settings.geometryExpectation,
      allExceptions,
    )
    val batches = summarizeBatches(
      responses,
      responseByIdentity,
      uniqueInventory.keySet,
      settings.geometryExpectation,
      allExceptions,
    )
    OcrImageCoverageReport(
      expectedImages = inventory.size,
      responseCount = responses.size,
      imagesWithOneResponse = uniqueInventory.keys.count(id => responseByIdentity.getOrElse(id, Vector.empty).size == 1),
      imagesWithoutResponse = uniqueInventory.keys.count(id => responseByIdentity.getOrElse(id, Vector.empty).isEmpty),
      imagesWithDuplicateResponses = uniqueInventory.keys.count(id => responseByIdentity.getOrElse(id, Vector.empty).size > 1),
      unmatchedResponses = responses.count(response =>
        response.identity.isEmpty || response.identity.exists(identity => !uniqueInventory.contains(identity))),
      emptyTextResponses = responses.count(response => response.identity.exists(uniqueInventory.contains) && response.textStatus == TextStatus.Empty),
      missingTextResponses = responses.count(response => response.identity.exists(uniqueInventory.contains) && response.textStatus == TextStatus.Missing),
      missingPageGeometryResponses = if settings.geometryExpectation.page then
        responses.count(response => response.identity.exists(uniqueInventory.contains) && !response.hasPageGeometry)
      else 0,
      missingWordGeometryResponses = if settings.geometryExpectation.word then
        responses.count(response => response.identity.exists(uniqueInventory.contains) && !response.hasWordGeometry)
      else 0,
      issues = issues,
      batches = batches,
      matchedPairs = responses.flatMap { response =>
        response.identity.filter(uniqueInventory.contains).flatMap { identity =>
          response.uri.map { uri =>
            MatchedImageResponse(
              identity,
              uniqueInventory(identity).head,
              uri,
              response.batch,
              response.jsonFile,
              response.responseIndex,
              response.textStatus,
              response.hasPageGeometry,
              response.hasWordGeometry,
            )
          }
        }
      },
      exceptions = allExceptions,
    )

  private final case class ResponseRecord(
      identity: Option[ImageIdentity],
      uri: Option[String],
      textStatus: TextStatus,
      hasPageGeometry: Boolean,
      hasWordGeometry: Boolean,
      batch: String,
      jsonFile: String,
      responseIndex: Int,
      unmatchedCode: Option[CoverageExceptionCode],
      unmatchedDetail: String,
  ):
    def exception(code: CoverageExceptionCode, detail: String): CoverageException =
      CoverageException(
        code,
        detail,
        identity,
        Some(batch),
        Some(jsonFile),
        Vector(responseIndex),
        uri,
      )

  private def buildInventory(
      imageRoot: Path,
      extensions: Set[String],
      issueSegmentFromEnd: Int,
      exceptions: scala.collection.mutable.Builder[CoverageException, Vector[CoverageException]],
  ): Vector[(ImageIdentity, String)] =
    val walk = Files.walk(imageRoot)
    try
      walk.iterator().asScala
        .filter(Files.isRegularFile(_))
        .filter(path => extensions.contains(extension(path)))
        .toVector
        .sortBy(_.toString)
        .flatMap { path =>
          val relative = imageRoot.relativize(path)
          val parts = relative.iterator().asScala.map(_.toString).toVector
          if parts.size < issueSegmentFromEnd then
            exceptions += CoverageException(
              CoverageExceptionCode.InvalidImagePath,
              s"local image path has fewer than $issueSegmentFromEnd segments: $relative",
            )
            None
          else
            Some(ImageIdentity(parts(parts.size - issueSegmentFromEnd), parts.last) -> path.toString)
        }
    finally walk.close()

  private def readResponses(
      ocrRoot: Path,
      rule: UriIdentityRule,
      exceptions: scala.collection.mutable.Builder[CoverageException, Vector[CoverageException]],
  ): Vector[ResponseRecord] =
    val walk = Files.walk(ocrRoot)
    try
      walk.iterator().asScala
        .filter(Files.isRegularFile(_))
        .filter(path => extension(path) == "json")
        .toVector
        .sortBy(_.toString)
        .flatMap { path =>
          val fileName = ocrRoot.relativize(path).toString
          val batch = batchName(ocrRoot.relativize(path))
          val parsed = parse(Files.readString(path))
          parsed match
            case Left(error) =>
              exceptions += CoverageException(
                CoverageExceptionCode.InvalidJson,
                error.message,
                batch = Some(batch),
                jsonFile = Some(fileName),
              )
              Vector.empty
            case Right(json) =>
              responseValues(json) match
                case Left(detail) =>
                  exceptions += CoverageException(
                    CoverageExceptionCode.InvalidResponseDocument,
                    detail,
                    batch = Some(batch),
                    jsonFile = Some(fileName),
                  )
                  Vector.empty
                case Right(values) =>
                  values.zipWithIndex.map { case (response, index) =>
                    parseResponse(response, rule, batch, fileName, index)
                  }
        }
    finally walk.close()

  private def responseValues(json: Json): Either[String, Vector[Json]] =
    json.asObject.flatMap(_.apply("responses")) match
      case Some(responses) => responses.asArray.map(_.toVector).toRight("responses must be an array")
      case None if json.isObject => Right(Vector(json))
      case _ => Left("OCR JSON must be a response object or an object with a responses array")

  private def parseResponse(
      json: Json,
      rule: UriIdentityRule,
      batch: String,
      jsonFile: String,
      responseIndex: Int,
  ): ResponseRecord =
    val uri = json.hcursor.downField("context").get[String]("uri").toOption
    val parsedIdentity = uri.map(value => identityFromUri(value, rule))
    val (identity, unmatchedCode, unmatchedDetail) = parsedIdentity match
      case None => (None, Some(CoverageExceptionCode.MissingUri), "OCR response has no context.uri")
      case Some(Left(detail)) => (None, Some(CoverageExceptionCode.InvalidUri), detail)
      case Some(Right(value)) => (Some(value), None, "")
    val annotation = json.hcursor.downField("fullTextAnnotation")
    val textStatus = annotation.get[String]("text").toOption match
      case None => TextStatus.Missing
      case Some(text) if text.trim.isEmpty => TextStatus.Empty
      case Some(_) => TextStatus.Usable
    val pages = annotation.get[Vector[Json]]("pages").getOrElse(Vector.empty)
    val pageGeometry = pages.exists { page =>
      positiveInt(page, "width") && positiveInt(page, "height")
    }
    val wordGeometry = pages.exists { page =>
      page.hcursor.downField("blocks").focus.flatMap(_.asArray).exists { blocks =>
        blocks.exists { block =>
          block.hcursor.downField("paragraphs").focus.flatMap(_.asArray).exists { paragraphs =>
            paragraphs.exists { paragraph =>
              paragraph.hcursor.downField("words").focus.flatMap(_.asArray).exists { words =>
                words.exists { word =>
                  val wordCursor = word.hcursor
                  hasUsablePolygon(wordCursor.downField("boundingBox").focus)
                    || hasUsablePolygon(wordCursor.downField("boundingPoly").focus)
                }
              }
            }
          }
        }
      }
    }
    ResponseRecord(
      identity,
      uri,
      textStatus,
      pageGeometry,
      wordGeometry,
      batch,
      jsonFile,
      responseIndex,
      unmatchedCode,
      unmatchedDetail,
    )

  private def identityFromUri(uriText: String, rule: UriIdentityRule): Either[String, ImageIdentity] =
    // Some Vision context.uri values preserve spaces from object names instead
    // of percent-encoding them. Encode raw spaces before URI parsing; URI.getPath
    // then decodes %20 so identity comparison uses the original filename.
    val uri = try Right(URI.create(uriText.replace(" ", "%20")))
    catch case error: IllegalArgumentException => Left(error.getMessage)
    uri.flatMap { parsed =>
      val parts = Option(parsed.getPath).toVector.flatMap(_.split("/").filter(_.nonEmpty)).toVector
      val maxIndex = math.max(rule.issueSegmentFromEnd, rule.filenameSegmentFromEnd)
      if !Set("gs", "http", "https").contains(Option(parsed.getScheme).getOrElse("").toLowerCase(java.util.Locale.ROOT)) then
        Left(s"unsupported context.uri scheme: ${parsed.getScheme}")
      else if parts.size < maxIndex then Left(s"context.uri has too few path segments: $uriText")
      else
        val issue = parts(parts.size - rule.issueSegmentFromEnd)
        val filename = parts(parts.size - rule.filenameSegmentFromEnd)
        if issue.isEmpty || filename.isEmpty then Left(s"context.uri does not contain issue and filename: $uriText")
        else Right(ImageIdentity(issue, filename))
    }

  private def summarizeIssues(
      inventory: Map[ImageIdentity, Vector[String]],
      responses: Map[ImageIdentity, Vector[ResponseRecord]],
      geometry: GeometryExpectation,
      exceptions: Vector[CoverageException],
  ): Vector[IssueCoverageSummary] =
    (inventory.keys.toVector.map(_.issue) ++ exceptions.flatMap(_.identity.map(_.issue)))
      .distinct.sorted.map { issue =>
      val identities = inventory.keys.filter(_.issue == issue).toVector
      val matching = identities
        .filter(identity => inventory(identity).size == 1)
        .flatMap(identity => responses.getOrElse(identity, Vector.empty))
      IssueCoverageSummary(
        issue,
        identities.map(identity => inventory(identity).size).sum,
        identities.count(identity => inventory(identity).size == 1 && responses.getOrElse(identity, Vector.empty).size == 1),
        identities.count(identity => inventory(identity).size == 1 && responses.getOrElse(identity, Vector.empty).isEmpty),
        identities.count(identity => inventory(identity).size == 1 && responses.getOrElse(identity, Vector.empty).size > 1),
        matching.count(_.textStatus == TextStatus.Empty),
        matching.count(_.textStatus == TextStatus.Missing),
        if geometry.page then matching.count(response => !response.hasPageGeometry) else 0,
        if geometry.word then matching.count(response => !response.hasWordGeometry) else 0,
        exceptions.count(_.identity.exists(_.issue == issue)),
      )
    }

  private def summarizeBatches(
      allResponses: Vector[ResponseRecord],
      responsesByIdentity: Map[ImageIdentity, Vector[ResponseRecord]],
      inventoryIdentities: Set[ImageIdentity],
      geometry: GeometryExpectation,
      exceptions: Vector[CoverageException],
  ): Vector[BatchCoverageSummary] =
    val duplicateResponseKeys = responsesByIdentity.collect {
      case (identity, responses) if responses.size > 1 => identity
    }.toSet
    val batches = (allResponses.map(_.batch) ++ exceptions.flatMap(_.batch)).distinct.sorted
    batches.map { batch =>
      val responses = allResponses.filter(_.batch == batch)
      val matched = responses.filter(_.identity.exists(inventoryIdentities.contains))
      BatchCoverageSummary(
        batch,
        responses.size,
        matched.size,
        responses.size - matched.size,
        matched.count(response => response.identity.exists(duplicateResponseKeys.contains)),
        matched.count(_.textStatus == TextStatus.Empty),
        matched.count(_.textStatus == TextStatus.Missing),
        if geometry.page then matched.count(response => !response.hasPageGeometry) else 0,
        if geometry.word then matched.count(response => !response.hasWordGeometry) else 0,
        exceptions.count(_.batch.contains(batch)),
      )
    }

  def renderText(report: OcrImageCoverageReport): String =
    val lines = Vector.newBuilder[String]
    lines += s"OCR image coverage: ${report.expectedImages} expected images, ${report.responseCount} OCR responses"
    lines += s"  images with one response: ${report.imagesWithOneResponse}"
    lines += s"  images without response: ${report.imagesWithoutResponse}"
    lines += s"  images with duplicate responses: ${report.imagesWithDuplicateResponses}"
    lines += s"  unmatched responses: ${report.unmatchedResponses}"
    lines += s"  empty text responses: ${report.emptyTextResponses}; missing text responses: ${report.missingTextResponses}"
    lines += s"  missing page geometry: ${report.missingPageGeometryResponses}; missing word geometry: ${report.missingWordGeometryResponses}"
    lines += "Issues:"
    report.issues.foreach { issue =>
      lines += s"  ${issue.issue}: expected=${issue.expectedImages}, one_response=${issue.imagesWithOneResponse}, missing=${issue.imagesWithoutResponse}, duplicate=${issue.imagesWithDuplicateResponses}, exceptions=${issue.exceptionCount}"
    }
    lines += "Batches:"
    report.batches.foreach { batch =>
      lines += s"  ${batch.batch}: responses=${batch.responses}, matched=${batch.matchedResponses}, unmatched=${batch.unmatchedResponses}, duplicate=${batch.duplicateResponses}, exceptions=${batch.exceptionCount}"
    }
    lines += "Exceptions:"
    report.exceptions.foreach { error =>
      val subject = error.identity.fold(error.uri.getOrElse(error.jsonFile.getOrElse("unknown")))(id => s"${id.issue}/${id.filename}")
      val batch = error.batch.fold("")(value => s" [$value]")
      lines += s"  ${error.code}$batch $subject: ${error.detail}"
    }
    lines.result().mkString("\n")

  private def batchName(relative: Path): String =
    val parents = Option(relative.getParent).toVector.flatMap(_.iterator().asScala.map(_.toString))
    parents.headOption.getOrElse(removeExtension(relative.getFileName.toString))

  private def positiveInt(json: Json, field: String): Boolean =
    json.hcursor.get[Int](field).toOption.exists(_ > 0)

  private def hasUsablePolygon(json: Option[Json]): Boolean =
    json.flatMap(_.asObject).flatMap(_.apply("vertices")).flatMap(_.asArray)
      .exists(vertices => vertices.size >= 4 && vertices.forall { vertex =>
        val cursor = vertex.hcursor
        cursor.get[Option[Int]]("x").isRight && cursor.get[Option[Int]]("y").isRight &&
          (cursor.get[Option[Int]]("x").toOption.flatten.nonEmpty || cursor.get[Option[Int]]("y").toOption.flatten.nonEmpty)
      })

  private def extension(path: Path): String =
    val name = path.getFileName.toString
    val dot = name.lastIndexOf('.')
    if dot < 0 then "" else name.substring(dot + 1).toLowerCase(java.util.Locale.ROOT)

  private def removeExtension(name: String): String =
    val dot = name.lastIndexOf('.')
    if dot < 0 then name else name.substring(0, dot)
