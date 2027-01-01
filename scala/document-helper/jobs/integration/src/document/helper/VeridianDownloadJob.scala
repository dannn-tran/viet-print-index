package document.helper

import cats.effect.kernel.Async
import cats.effect.syntax.all.*
import cats.syntax.all.*
import fs2.Stream
import java.io.IOException
import java.nio.file.{FileAlreadyExistsException, Files, Path, StandardCopyOption}
import java.time.LocalDate
import sttp.client3.*
import sttp.model.Uri
import vpi.discovery.veridian.{
  VeridianDiscovery,
  VeridianDiscoveryError,
  VeridianIssue,
  VeridianPage,
}

final class VeridianDownloadJob[F[_]: Async](
    discovery: VeridianDiscovery[F],
    backend: SttpBackend[F, Any],
):
  def execute(
      publicationId: String,
      titleId: String,
      fromDate: LocalDate,
      toDate: LocalDate,
      destination: Path,
  ): Stream[F, Either[VeridianDiscoveryError, (VeridianIssue, Vector[Path])]] =
    Stream.eval(Async[F].blocking {
      validatePathComponent(publicationId, "publicationId")
      Files.createDirectories(destination)
      Files.createDirectories(destination.resolve(".vpi-staging"))
    }) >> discovery.enumerateIssues(titleId, fromDate, toDate).evalMap {
      case Left(error) => Async[F].pure(Left(error))
      case Right(issue) =>
        issue.pages.traverse(page => downloadPage(publicationId, issue.issueId, page, destination))
          .map(paths => Right(issue -> paths))
    }

  private def downloadPage(
      publicationId: String,
      issueId: String,
      page: VeridianPage,
      destination: Path,
  ): F[Path] =
    val relativePath = Path.of(publicationId, "issues", issueId, "pages", s"${page.pageId}.jpg")
    val target = destination.resolve(relativePath)
    val stagingDirectory = destination.resolve(".vpi-staging")
    for
      _ <- Async[F].blocking {
        validatePathComponent(issueId, "issueId")
        validatePathComponent(page.pageId, "pageId")
        Files.createDirectories(target.getParent)
      }
      present <- Async[F].blocking(Files.isRegularFile(target))
      _ <- if present then Async[F].unit else download(page.url, target, stagingDirectory)
    yield relativePath

  private def download(
      url: String,
      target: Path,
      stagingDirectory: Path,
  ): F[Unit] =
    Async[F].fromEither(
      Uri.parse(url).leftMap(error => IllegalArgumentException(s"Invalid asset URL '$url': $error"))
    ).flatMap { uri =>
      basicRequest.get(uri).response(asByteArray).send(backend).flatMap { response =>
        if !response.code.isSuccess then
          Async[F].raiseError(IOException(s"GET $url returned HTTP ${response.code.code}"))
        else response.body match
          case Left(error) => Async[F].raiseError(IOException(error))
          case Right(bytes) => publishBytes(bytes, target, stagingDirectory).void
      }
    }

  private def publishBytes(
      bytes: Array[Byte],
      target: Path,
      stagingDirectory: Path,
  ): F[Path] =
    Async[F].blocking(Files.createTempFile(stagingDirectory, s".${target.getFileName}.", ".part"))
      .flatMap { temporary =>
        Async[F].blocking(Files.write(temporary, bytes))
          .flatMap { _ =>
            Async[F].blocking {
              try
                Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE)
                target
              catch
                case _: FileAlreadyExistsException => target
            }
          }
          .guarantee(Async[F].blocking(Files.deleteIfExists(temporary)).void)
      }

private def validatePathComponent(value: String, name: String): Unit =
  val safe = value.nonEmpty && value != "." && value != ".." && value.forall { char =>
    char.isLetterOrDigit || char == '.' || char == '_' || char == '-'
  }
  require(safe, s"$name must be a safe path component: $value")
