package vpi.discovery

import cats.effect.IO
import cats.effect.unsafe.implicits.global
import munit.FunSuite
import sttp.client3.*
import sttp.client3.testing.SttpBackendStub
import sttp.client3.impl.cats.implicits.*
import sttp.model.StatusCode

final class WebPagePdfLinksSpec extends FunSuite:
  test("relative PDF links are resolved and deduplicated in page order"):
    val html = """
      |<a href="scan/one.PDF">one</a>
      |<a href="/scan/two.pdf?download=1">two</a>
      |<a href="scan/one.PDF">duplicate</a>
      |<a href="notes.html">not a PDF</a>
      |""".stripMargin
    val backend = SttpBackendStub[IO, Any](implicitly[sttp.monad.MonadError[IO]])
      .whenAnyRequest.thenRespond(html)

    val result = WebPagePdfLinks.enumerate(
      uri"https://example.test/archive/index.html",
      backend,
    ).unsafeRunSync()

    assertEquals(
      result.body,
      Right(
        Vector(
          "https://example.test/archive/scan/one.PDF",
          "https://example.test/scan/two.pdf?download=1",
        )
      ),
    )

  test("HTTP status failure is returned to the caller"):
    val backend = SttpBackendStub[IO, Any](implicitly[sttp.monad.MonadError[IO]])
      .whenAnyRequest
      .thenRespond(Response("offline", StatusCode.InternalServerError, "Server Error"))

    val result = WebPagePdfLinks.enumerate(uri"https://example.test/index", backend)
      .unsafeRunSync()

    assertEquals(result.code.code, StatusCode.InternalServerError.code)
    assertEquals(result.body, Left("offline"))
