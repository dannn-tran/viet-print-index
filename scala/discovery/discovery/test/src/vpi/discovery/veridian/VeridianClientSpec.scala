package vpi.discovery.veridian

import cats.effect.IO
import cats.effect.unsafe.implicits.global
import munit.FunSuite
import sttp.client3.*
import sttp.client3.testing.*
import sttp.client3.impl.cats.implicits.*
import sttp.model.Method
import sttp.model.StatusCode

final class VeridianClientSpec extends FunSuite:
  test("catalogue request uses source query parameters and Latin-1 decoding"):
    var requestedUri = ""
    var requestedMethod: Method = Method.GET
    val bytes = Array[Byte](0x63, 0x61, 0x66, 0xe9.toByte)
    val backend = SttpBackendStub[IO, Any](implicitly[sttp.monad.MonadError[IO]])
      .whenRequestMatchesPartial {
      case request =>
        requestedUri = request.uri.toString
        requestedMethod = request.method
        Response.ok(bytes)
    }
    val client = HttpVeridianClient[IO](
      uri"https://example.test/catalogue?lang=vi",
      backend,
    )

    val result = client.fetchCatalogueHtml("W Nyf&").unsafeRunSync()

    assertEquals(result.body, Right("café"))
    assertEquals(requestedMethod, Method.GET)
    assertEquals(
      requestedUri,
      "https://example.test/catalogue?lang=vi&a=cl&cl=CL1&sp=W+Nyf%26&ai=1",
    )

  test("issue request uses issue identifier query parameters"):
    var requestedUri = ""
    val backend = SttpBackendStub[IO, Any](implicitly[sttp.monad.MonadError[IO]])
      .whenRequestMatchesPartial {
      case request =>
        requestedUri = request.uri.toString
        Response.ok("issue html")
    }
    val client = HttpVeridianClient[IO](uri"https://example.test/catalogue", backend)

    val result = client.fetchIssueHtml("WNyf19510101").unsafeRunSync()

    assertEquals(result.body, Right("issue html"))
    assertEquals(
      requestedUri,
      "https://example.test/catalogue?a=d&d=WNyf19510101",
    )

  test("non-success response is returned as a typed HTTP failure"):
    val backend = SttpBackendStub[IO, Any](implicitly[sttp.monad.MonadError[IO]])
      .whenAnyRequest
      .thenRespond(Response("not found", StatusCode.NotFound, "Not Found"))
    val client = HttpVeridianClient[IO](uri"https://example.test/catalogue", backend)

    val result = client.fetchIssueHtml("WNyf19510101").unsafeRunSync()

    assertEquals(result.code.code, 404)
    assertEquals(result.body, Left("not found"))

  test("sttp transport exception remains in the effect error channel"):
    val request = basicRequest.get(uri"https://example.test/catalogue")
    val transportError = SttpClientException.ConnectException(
      request,
      RuntimeException("offline"),
    )
    val backend = SttpBackendStub[IO, Any](implicitly[sttp.monad.MonadError[IO]])
      .whenAnyRequest
      .thenRespond(throw transportError)
    val client = HttpVeridianClient[IO](uri"https://example.test/catalogue", backend)

    val result = client.fetchIssueHtml("WNyf19510101").attempt.unsafeRunSync()

    assertEquals(result, Left(transportError))
