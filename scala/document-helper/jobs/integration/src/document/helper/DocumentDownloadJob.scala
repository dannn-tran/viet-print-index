package document.helper

import cats.effect.kernel.Async
import cats.effect.syntax.all.*
import cats.syntax.all.*
import fs2.Stream
import java.io.IOException
import java.net.URI
import java.nio.file.{FileAlreadyExistsException, Files, Path, StandardCopyOption}
import java.time.LocalDate
import scala.jdk.CollectionConverters.*
import sttp.client3.*
import sttp.model.Uri
import vpi.discovery.WebPagePdfLinks
import vpi.discovery.veridian.{VeridianDiscovery, VeridianDiscoveryError}

enum DownloadSource:
  case Veridian(
      publicationId: String,
      titleId: String,
      fromDate: LocalDate,
      toDate: LocalDate,
  )
  case WebPagePdfLinks(pageUrl: Uri, relativeDirectory: Path = Path.of("pdfs"))

sealed trait DocumentDownloadError
final case class VeridianDownloadDiscoveryError(error: VeridianDiscoveryError)
    extends DocumentDownloadError
final case class PdfLinkDiscoveryError(statusCode: Int, detail: String)
    extends DocumentDownloadError

final case class DownloadedDocument(relativePath: Path, sourceUrl: String)

private final case class DiscoveredDocument(relativePath: Path, url: String)

final class DocumentDownloadJob[F[_]: Async](
    veridianDiscovery: Option[VeridianDiscovery[F]],
    backend: SttpBackend[F, Any],
):
  /** Discover source assets and download each using the same staged file transfer. */
  def execute(
      source: DownloadSource,
      destination: Path,
  ): Stream[F, Either[DocumentDownloadError, DownloadedDocument]] =
    val root = destination.toAbsolutePath.normalize()
    Stream.eval(Async[F].blocking {
      Files.createDirectories(root)
      Files.createDirectories(stagingDirectory(root))
    }) >> discover(source).evalMap {
      case Left(error) => Async[F].pure(Left(error))
      case Right(asset) => download(asset, root).map(Right(_))
    }

  private def discover(
      source: DownloadSource,
  ): Stream[F, Either[DocumentDownloadError, DiscoveredDocument]] =
    source match
      case DownloadSource.Veridian(publicationId, titleId, fromDate, toDate) =>
        validatePathComponent(publicationId, "publicationId")
        val discovery = veridianDiscovery.getOrElse(
          throw IllegalStateException("Veridian source requires Veridian discovery configuration")
        )
        discovery.enumerateIssues(titleId, fromDate, toDate).flatMap {
          case Left(error) =>
            Stream.emit(Left(VeridianDownloadDiscoveryError(error))).covary[F]
          case Right(issue) =>
            Stream.emits(issue.pages).covary[F].map { page =>
              Right(
                DiscoveredDocument(
                  Path.of(publicationId, "issues", issue.issueId, "pages", s"${page.pageId}.jpg"),
                  page.url,
                )
              )
            }
        }
      case DownloadSource.WebPagePdfLinks(pageUrl, relativeDirectory) =>
        requireSafeRelativeDirectory(relativeDirectory)
        Stream.eval(WebPagePdfLinks.enumerate(pageUrl, backend)).flatMap { response =>
          if !response.code.isSuccess then
            Stream.emit(
              Left(
                PdfLinkDiscoveryError(
                  response.code.code,
                  response.body.fold(identity, _.mkString("\n")),
                )
              )
            ).covary[F]
          else response.body match
            case Left(detail) =>
              Stream.emit(Left(PdfLinkDiscoveryError(response.code.code, detail))).covary[F]
            case Right(urls) =>
              Stream.emits(urls.zipWithIndex).covary[F].map { (url, index) =>
                val filename = filenameFromUrl(url)
                Right(
                  DiscoveredDocument(
                    relativeDirectory.resolve(f"${index + 1}%03d-$filename"),
                    url,
                  )
                )
              }
        }

  private def download(
      asset: DiscoveredDocument,
      destination: Path,
  ): F[DownloadedDocument] =
    val target = destination.resolve(asset.relativePath).normalize()
    require(target.startsWith(destination.toAbsolutePath.normalize()), "download path escapes destination")
    val staging = stagingDirectory(destination)
    for
      _ <- Async[F].blocking(Files.createDirectories(target.getParent))
      present <- Async[F].blocking(Files.isRegularFile(target))
      _ <- if present then Async[F].unit else downloadBytes(asset.url, target, staging)
    yield DownloadedDocument(asset.relativePath, asset.url)

  private def downloadBytes(url: String, target: Path, staging: Path): F[Unit] =
    Async[F].fromEither(
      Uri.parse(url).leftMap(error => IllegalArgumentException(s"Invalid asset URL '$url': $error"))
    ).flatMap { uri =>
      basicRequest.get(uri).response(asByteArray).send(backend).flatMap { response =>
        if !response.code.isSuccess then
          Async[F].raiseError(IOException(s"GET $url returned HTTP ${response.code.code}"))
        else response.body match
          case Left(error) => Async[F].raiseError(IOException(error))
          case Right(bytes) => publishBytes(bytes, target, staging).void
      }
    }

  private def publishBytes(bytes: Array[Byte], target: Path, staging: Path): F[Path] =
    Async[F].blocking(Files.createTempFile(staging, s".${target.getFileName}.", ".part"))
      .flatMap { temporary =>
        Async[F].blocking(Files.write(temporary, bytes))
          .flatMap { _ =>
            Async[F].blocking {
              try
                Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE)
                target
              catch case _: FileAlreadyExistsException => target
            }
          }
          .guarantee(Async[F].blocking(Files.deleteIfExists(temporary)).void)
      }

  private def stagingDirectory(destination: Path): Path = destination.resolve(".document-helper-staging")

private def filenameFromUrl(value: String): String =
  val filename = Option(URI.create(value).getPath)
    .map(path => Path.of(path).getFileName)
    .flatMap(Option(_))
    .map(_.toString)
    .filter(_.nonEmpty)
    .getOrElse(throw IllegalArgumentException(s"PDF URL has no filename: $value"))
  validatePathComponent(filename, "PDF filename")
  filename

private def requireSafeRelativeDirectory(path: Path): Unit =
  require(!path.isAbsolute, s"download directory must be relative: $path")
  require(!path.iterator().asScala.exists(_.toString == ".."), s"download directory may not contain '..': $path")

private def validatePathComponent(value: String, name: String): Unit =
  val safe = value.nonEmpty && value != "." && value != ".." && value.forall { char =>
    char.isLetterOrDigit || char == '.' || char == '_' || char == '-'
  }
  require(safe, s"$name must be a safe path component: $value")
