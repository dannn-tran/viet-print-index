package document.helper

import cats.effect.IO
import cats.effect.unsafe.implicits.global
import java.nio.file.Files
import java.time.LocalDate
import munit.FunSuite
import sttp.client3.*
import sttp.client3.impl.cats.implicits.*
import sttp.client3.testing.SttpBackendStub
import sttp.model.StatusCode
import vpi.discovery.veridian.{VeridianClient, VeridianDiscovery}

final class VeridianDownloadJobSpec extends FunSuite:
  test("downloads discovered pages under publication issue paths"):
    val destination = Files.createTempDirectory("veridian-download-job-")
    val imageBytes = Array[Byte](1, 2, 3, 4)
    val backend = SttpBackendStub[IO, Any](implicitly[sttp.monad.MonadError[IO]])
      .whenAnyRequest
      .thenRespond(imageBytes)
    val client = new FakeVeridianClient
    val discovery = VeridianDiscovery[IO](client, uri"https://images.example.test")
    val job = VeridianDownloadJob[IO](discovery, backend)

    val result = job.execute(
      publicationId = "pub-1",
      titleId = "WNyf",
      fromDate = LocalDate.parse("1951-01-01"),
      toDate = LocalDate.parse("1951-01-01"),
      destination = destination,
    ).compile.toVector.unsafeRunSync()

    val downloaded = destination.resolve("pub-1/issues/WNyf19510101/pages/001.jpg")
    assertEquals(result.size, 1)
    assert(result.head.isRight)
    assertEquals(Files.readAllBytes(downloaded).toVector, imageBytes.toVector)

private final class FakeVeridianClient extends VeridianClient[IO]:
  override def fetchCatalogueHtml(titleId: String): IO[Response[Either[String, String]]] =
    IO.pure(Response(Right("<a href='?d=WNyf19510101'>issue</a>"), StatusCode.Ok, "OK"))

  override def fetchIssueHtml(issueId: String): IO[Response[Either[String, String]]] =
    IO.pure(
      Response(
        Right("var documentOID = 'WNyf19510101'; var pageImageSizes = { '0.1':{'w':10,'h':20} }"),
        StatusCode.Ok,
        "OK",
      )
    )
