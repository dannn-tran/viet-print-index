package vpi.discovery.veridian

import cats.syntax.all.*
import cats.effect.Async
import fs2.Stream
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeParseException
import sttp.model.Uri
import vpi.discovery.SttpHttp

final class VeridianDiscovery[F[_]: Async](client: VeridianClient[F], imageServerUri: Uri):

  def enumerateIssues(
      titleId: String,
      fromDate: LocalDate,
      toDate: LocalDate,
  ): Stream[F, Either[VeridianDiscoveryError, VeridianIssue]] =
    require(titleId.trim.nonEmpty, "titleId must not be empty")
    require(!fromDate.isAfter(toDate), "fromDate must not be after toDate")

    Stream.eval(client.fetchCatalogueHtml(titleId)).flatMap { response =>
      response.body match
        case Left(error) =>
          Stream.emit(
            Left(
              VeridianRequestFailure(
                s"fetch catalogue for $titleId",
                response.code.code,
                error,
              )
            )
          ).covary[F]
        case Right(catalogueHtml) =>
          Stream.fromIterator[F](
            IssueId.findAllMatchIn(HtmlAmpersand.replaceAllIn(catalogueHtml, _ => "&"))
              .map(_.group(1)),
            chunkSize = 64,
          )
            .mapAccumulate(Set.empty[String]) { (seen, issueId) =>
              if seen.contains(issueId) then (seen, None)
              else (seen + issueId, Some(issueId))
            }
            .collect { case (_, Some(issueId)) => issueId }
            .evalMap(processIssueId(titleId, fromDate, toDate))
            .unNone
    }

  private def processIssueId(
      titleId: String,
      fromDate: LocalDate,
      toDate: LocalDate,
  )(issueId: String): F[Option[Either[VeridianDiscoveryError, VeridianIssue]]] =
    if !issueId.startsWith(titleId) then Async[F].pure(None)
    else
      parseIssueDate(issueId) match
        case Left(error) => Async[F].pure(Some(Left(error)))
        case Right(publishedOn) if !publishedOn.isBefore(fromDate) &&
            !publishedOn.isAfter(toDate) =>
          fetchIssuePages(issueId).map { result =>
            Some(result.map(pages => VeridianIssue(issueId, publishedOn, pages)))
          }
        case Right(_) => Async[F].pure(None)


  private def parseIssueDate(
      issueId: String,
  ): Either[VeridianDiscoveryError, LocalDate] =
    val encodedDate = issueId.takeRight(8)
    try Right(LocalDate.parse(encodedDate, DateTimeFormatter.BASIC_ISO_DATE))
    catch
      case _: DateTimeParseException =>
        Left(InvalidVeridianIssueDate(issueId, encodedDate))

  private def fetchIssuePages(
      issueId: String,
  ): F[Either[VeridianDiscoveryError, Vector[VeridianPage]]] =
    client.fetchIssueHtml(issueId)
      .map { response =>
        response.body
          .leftMap(error =>
            VeridianRequestFailure(s"fetch issue $issueId", response.code.code, error)
          )
          .flatMap(parseIssueHtml(issueId))
      }

  private def parseIssueHtml(
      issueId: String,
  )(issueHtml: String): Either[VeridianDiscoveryError, Vector[VeridianPage]] =
    val documentOid = DocumentOid.findFirstMatchIn(issueHtml)
    if documentOid.isEmpty then Left(MissingVeridianDocumentOid(issueId))
    else if documentOid.get.group(1) != issueId then
      Left(VeridianDocumentOidMismatch(issueId, documentOid.get.group(1)))
    else
      val pageSizes = PageSize.findAllMatchIn(issueHtml)
        .map(m => (m.group(1), m.group(2), m.group(3)))
        .toVector
      if pageSizes.isEmpty then Left(MissingVeridianPageCollectionMetadata(issueId))
      else pageSizes.traverse(pageFromCollectionEntry(issueId))

  private def pageFromCollectionEntry(
      issueId: String,
  )(entry: (String, String, String)): Either[VeridianIssuePageError, VeridianPage] =
    val (pageOid, widthText, heightText) = entry
    val pageNumber = pageOid.split("\\.", -1).lastOption.flatMap(_.toIntOption)
    val width = widthText.toIntOption
    val height = heightText.toIntOption

    (pageNumber, width, height) match
      case (Some(number), Some(pageWidth), Some(pageHeight)) =>
        val query = Seq(
          "color" -> "all",
          "ext" -> "jpg",
          "oid" -> s"$issueId.$pageOid",
          "key" -> "",
          "width" -> pageWidth.toString,
          "crop" -> s"0,0,$pageWidth,$pageHeight",
        )
        Right(
          VeridianPage(
            f"$number%03d",
            imageServerUri.addParams(query*).toString,
            pageWidth,
            pageHeight,
          )
        )
      case _ => Left(InvalidVeridianPageCollectionEntry(issueId, pageOid))

  private val IssueId = raw"[?&]d=([A-Za-z0-9]+\d{8})".r
  private val HtmlAmpersand = raw"(?i)&(?:amp|#0*38|#x0*26);".r
  private val DocumentOid = raw"var\s+documentOID\s*=\s*['\"]([^'\"]+)['\"]\s*;".r
  private val PageSize =
    raw"['\"]?(\d+\.\d+)['\"]?\s*:\s*\{\s*['\"]?w['\"]?\s*:\s*(\d+)\s*,\s*['\"]?h['\"]?\s*:\s*(\d+)\s*\}".r
