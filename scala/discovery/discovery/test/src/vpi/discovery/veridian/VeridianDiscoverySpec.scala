package vpi.discovery.veridian

import cats.effect.IO
import cats.effect.unsafe.implicits.global
import java.time.LocalDate
import munit.FunSuite
import sttp.client3.*
import sttp.model.StatusCode

final class VeridianDiscoverySpec extends FunSuite:
  private val from = LocalDate.of(1951, 1, 1)
  private val to = LocalDate.of(1951, 2, 28)

  test("catalogue records yield typed issues and date errors in source order"):
    val client = FakeVeridianClient(
      catalogue = Right(
        """
          |<a href="?a=d&amp;d=WNyf19510201">February</a>
          |<a href="?a=d&amp;d=WNyf19510101">January</a>
          |<a href="?a=d&amp;d=WNyf19511301">invalid date</a>
          |<a href="?a=d&amp;d=Other19510103">other title</a>
          |<a href="?a=d&amp;d=WNyf19510201">duplicate</a>
          |""".stripMargin
      ),
      issuePages = Map(
        "WNyf19510201" -> Right(issueHtml("WNyf19510201", "1.1", "10", "20")),
        "WNyf19510101" -> Right(issueHtml("WNyf19510101", "1.1", "30", "40")),
      ),
    )

    val results = discovery(client).enumerateIssues("WNyf", from, to)
      .compile.toVector.unsafeRunSync()

    assertEquals(
      results,
      Vector(
        Right(
          VeridianIssue(
            "WNyf19510201",
            LocalDate.of(1951, 2, 1),
            Vector(
              VeridianPage(
                "001",
                "https://example.test/images?color=all&ext=jpg&oid=WNyf19510201.1.1&key=&width=10&crop=0,0,10,20",
                10,
                20,
              )
            ),
          )
        ),
        Right(
          VeridianIssue(
            "WNyf19510101",
            LocalDate.of(1951, 1, 1),
            Vector(
              VeridianPage(
                "001",
                "https://example.test/images?color=all&ext=jpg&oid=WNyf19510101.1.1&key=&width=30&crop=0,0,30,40",
                30,
                40,
              )
            ),
          )
        ),
        Left(InvalidVeridianIssueDate("WNyf19511301", "19511301")),
      ),
    )
    assertEquals(client.catalogueRequests, Vector("WNyf"))
    assertEquals(client.issueRequests, Vector("WNyf19510201", "WNyf19510101"))

  test("issue metadata mismatch yields a typed error"):
    val client = FakeVeridianClient(
      Right("<a href='?d=WNyf19510101'>issue</a>"),
      Map(
        "WNyf19510101" -> Right(issueHtml("WNyf19510102", "1.1", "10", "20"))
      ),
    )

    val result = discovery(client).enumerateIssues("WNyf", from, to)
      .compile.toVector.unsafeRunSync()

    assertEquals(
      result,
      Vector(Left(VeridianDocumentOidMismatch("WNyf19510101", "WNyf19510102"))),
    )

  test("missing collection metadata yields a typed error"):
    val client = FakeVeridianClient(
      Right("<a href='?d=WNyf19510101'>issue</a>"),
      Map("WNyf19510101" -> Right("var documentOID = 'WNyf19510101';")),
    )

    val result = discovery(client).enumerateIssues("WNyf", from, to)
      .compile.toVector.unsafeRunSync()

    assertEquals(
      result,
      Vector(Left(MissingVeridianPageCollectionMetadata("WNyf19510101"))),
    )

  test("catalogue HTTP failure is returned as a discovery error"):
    val client = FakeVeridianClient(
      Left("offline"),
      Map.empty,
      catalogueStatus = StatusCode.ServiceUnavailable,
    )

    val result = discovery(client).enumerateIssues("WNyf", from, to)
      .compile.toVector.unsafeRunSync()

    assertEquals(
      result,
      Vector(Left(VeridianRequestFailure("fetch catalogue for WNyf", 503, "offline"))),
    )

  test("issue pages are fetched as the stream is pulled"):
    val client = FakeVeridianClient(
      Right(
        "<a href='?d=WNyf19510101'>January</a>" +
          "<a href='?d=WNyf19510201'>February</a>"
      ),
      Map(
        "WNyf19510101" -> Right(issueHtml("WNyf19510101", "1.1", "10", "20")),
        "WNyf19510201" -> Right(issueHtml("WNyf19510201", "1.1", "10", "20")),
      ),
    )

    val results = discovery(client).enumerateIssues("WNyf", from, to)
    assertEquals(client.catalogueRequests, Vector.empty)
    val firstResult = results.take(1).compile.toVector.unsafeRunSync()
    assertEquals(firstResult.head.map(_.issueId), Right("WNyf19510101"))
    assertEquals(client.catalogueRequests, Vector("WNyf"))
    assertEquals(client.issueRequests, Vector("WNyf19510101"))

  test("base image URL query parameters are preserved"):
    val client = FakeVeridianClient(
      Right("<a href='?d=WNyf19510101'>issue</a>"),
      Map("WNyf19510101" -> Right(issueHtml("WNyf19510101", "1.1", "10", "20"))),
    )

    val result = new VeridianDiscovery(client, uri"https://example.test/images?lang=vi&key=")
      .enumerateIssues("WNyf", from, to)
      .take(1).compile.toVector.unsafeRunSync().head

    assertEquals(
      result.map(_.pages.head.url),
      Right(
        "https://example.test/images?lang=vi&key=&color=all&ext=jpg&" +
          "oid=WNyf19510101.1.1&key=&width=10&crop=0,0,10,20"
      ),
    )

  test("reversed date range is rejected at the input boundary"):
    val client = FakeVeridianClient(Right(""), Map.empty)

    intercept[IllegalArgumentException] {
      discovery(client).enumerateIssues("WNyf", to, from)
    }

  private def discovery(client: VeridianClient[IO]): VeridianDiscovery[IO] =
    new VeridianDiscovery(client, uri"https://example.test/images")

  private def issueHtml(
      documentOid: String,
      pageOid: String,
      width: String,
      height: String,
  ): String =
    s"var documentOID = '$documentOid'; var pageImageSizes = { '$pageOid':{'w':$width,'h':$height} };"

private final class FakeVeridianClient(
    catalogue: Either[String, String],
    issuePages: Map[String, Either[String, String]],
    catalogueStatus: StatusCode = StatusCode.Ok,
) extends VeridianClient[IO]:
  private var fetchedCatalogues = Vector.empty[String]
  private var fetchedIssues = Vector.empty[String]

  def catalogueRequests: Vector[String] = fetchedCatalogues
  def issueRequests: Vector[String] = fetchedIssues

  override def fetchCatalogueHtml(
      titleId: String
  ): IO[Response[Either[String, String]]] =
    IO {
      fetchedCatalogues = fetchedCatalogues :+ titleId
      Response(catalogue, catalogueStatus, "status")
    }

  override def fetchIssueHtml(
      issueId: String
  ): IO[Response[Either[String, String]]] =
    IO {
      fetchedIssues = fetchedIssues :+ issueId
      Response(issuePages(issueId), StatusCode.Ok, "OK")
    }
