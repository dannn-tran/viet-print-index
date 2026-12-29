package vpi.discovery

import java.nio.charset.Charset
import cats.effect.Async
import sttp.client3.*
import sttp.model.Uri

private[discovery] object SttpHttp:
  /** Fetch text, keeping HTTP status and body handling in sttp's response type. */
  def fetchText[F[_]: Async](
      backend: SttpBackend[F, Any],
      uri: Uri,
      encoding: Charset,
      queryParams: Seq[(String, String)] = Seq.empty,
  ): F[Response[Either[String, String]]] =
    basicRequest
      .get(uri.addParams(queryParams*))
      .response(asString(encoding.name()))
      .send(backend)
