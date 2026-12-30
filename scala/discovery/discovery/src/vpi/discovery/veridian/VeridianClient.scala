package vpi.discovery.veridian

import java.nio.charset.StandardCharsets
import cats.effect.Async
import sttp.client3.*
import sttp.model.Uri
import vpi.discovery.SttpHttp

trait VeridianClient[F[_]]:
  def fetchCatalogueHtml(titleId: String): F[Response[Either[String, String]]]
  def fetchIssueHtml(issueId: String): F[Response[Either[String, String]]]

final class HttpVeridianClient[F[_]: Async](
    baseUrl: Uri,
    backend: SttpBackend[F, Any],
) extends VeridianClient[F]:
  override def fetchCatalogueHtml(titleId: String): F[Response[Either[String, String]]] =
    SttpHttp.fetchText(
      backend,
      baseUrl,
      StandardCharsets.ISO_8859_1,
      Seq("a" -> "cl", "cl" -> "CL1", "sp" -> titleId, "ai" -> "1"),
    )

  override def fetchIssueHtml(issueId: String): F[Response[Either[String, String]]] =
    SttpHttp.fetchText(
      backend,
      baseUrl,
      StandardCharsets.ISO_8859_1,
      Seq("a" -> "d", "d" -> issueId),
    )
