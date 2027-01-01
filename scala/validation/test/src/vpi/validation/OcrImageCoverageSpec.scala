package vpi.validation

import java.nio.file.Files
import munit.FunSuite

final class OcrImageCoverageSpec extends FunSuite:
  test("matches by context URI and reports missing, duplicate, orphan, and empty text"):
    val root = Files.createTempDirectory("ocr-image-coverage-")
    val images = root.resolve("images")
    val ocr = root.resolve("ocr")
    Files.createDirectories(images.resolve("issue-a"))
    Files.createDirectories(images.resolve("issue-b"))
    Files.createDirectories(ocr.resolve("batch-01"))
    Files.write(images.resolve("issue-a/001.jpg"), Array[Byte](1))
    Files.write(images.resolve("issue-a/002.jpg"), Array[Byte](1))
    Files.write(images.resolve("issue-b/001.jpg"), Array[Byte](1))
    Files.writeString(
      ocr.resolve("batch-01/response.json"),
      """{"responses":[
        {"context":{"uri":"gs://bucket/issue-a/001.jpg"},"fullTextAnnotation":{"text":"first article","pages":[{"width":100,"height":200,"blocks":[{"paragraphs":[{"words":[{"boundingBox":{"vertices":[{"x":1,"y":1},{"x":10,"y":1},{"x":10,"y":8},{"x":1,"y":8}]}}]}]}]}]}},
        {"context":{"uri":"gs://bucket/issue-c/009.jpg"},"fullTextAnnotation":{"text":"orphan"}},
        {"context":{"uri":"gs://bucket/issue-a/001.jpg"},"fullTextAnnotation":{"text":"  "}},
        {"fullTextAnnotation":{"text":"no uri"}},
        {"context":{"uri":"gs://bucket/issue-b/001.jpg"}}
      ]}""",
    )

    val report = OcrImageCoverage.validate(OcrImageCoverageSettings(images, ocr))

    assertEquals(report.expectedImages, 3)
    assertEquals(report.responseCount, 5)
    assertEquals(report.imagesWithOneResponse, 1)
    assertEquals(report.imagesWithoutResponse, 1)
    assertEquals(report.imagesWithDuplicateResponses, 1)
    assertEquals(report.unmatchedResponses, 2)
    assertEquals(report.emptyTextResponses, 1)
    assertEquals(report.missingTextResponses, 1)
    assertEquals(report.missingPageGeometryResponses, 2)
    assertEquals(report.missingWordGeometryResponses, 2)
    assertEquals(report.issues.map(_.issue), Vector("issue-a", "issue-b", "issue-c"))
    assertEquals(report.issues.last.expectedImages, 0)
    assertEquals(report.issues.last.exceptionCount, 1)
    assertEquals(report.batches.map(_.batch), Vector("batch-01"))
    assertEquals(report.batches.head.responses, 5)
    assertEquals(report.batches.head.matchedResponses, 3)
    assertEquals(report.batches.head.unmatchedResponses, 2)
    assertEquals(report.exceptions.count(_.code == CoverageExceptionCode.MissingResponse), 1)
    assertEquals(report.exceptions.count(_.code == CoverageExceptionCode.DuplicateResponse), 1)
    assertEquals(report.exceptions.count(_.code == CoverageExceptionCode.UnmatchedUri), 1)
    assertEquals(report.exceptions.count(_.code == CoverageExceptionCode.MissingUri), 1)
    assert(report.exceptions.find(_.code == CoverageExceptionCode.MissingResponse).exists(_.imagePaths.nonEmpty))
    val rendered = OcrImageCoverage.renderText(report)
    assert(rendered.contains("empty text responses: 1; missing text responses: 1"))
    assert(rendered.contains("missing page geometry: 2; missing word geometry: 2"))
    assert(!rendered.contains("empty/missing text responses"))
    assert(!rendered.contains("missing page/word geometry"))

  test("uses configured URI path segments instead of response order"):
    val root = Files.createTempDirectory("ocr-image-coverage-uri-rule-")
    val images = root.resolve("images")
    val ocr = root.resolve("ocr")
    Files.createDirectories(images.resolve("issue-z"))
    Files.createDirectories(ocr)
    Files.write(images.resolve("issue-z/page.png"), Array[Byte](1))
    Files.writeString(
      ocr.resolve("batch.json"),
      """{"responses":[{"context":{"uri":"https://storage.test/archive/issue-z/pages/page.png"},"fullTextAnnotation":{"text":"words","pages":[{"width":10,"height":20}]}}]}""",
    )

    val report = OcrImageCoverage.validate(
      OcrImageCoverageSettings(
        images,
        ocr,
        uriIdentityRule = UriIdentityRule(issueSegmentFromEnd = 3, filenameSegmentFromEnd = 1),
        geometryExpectation = GeometryExpectation(page = true, word = false),
      )
    )

    assertEquals(report.imagesWithOneResponse, 1)
    assertEquals(report.imagesWithoutResponse, 0)
    assertEquals(report.unmatchedResponses, 0)
    assertEquals(report.missingPageGeometryResponses, 0)
    assertEquals(report.missingWordGeometryResponses, 0)

  test("matches a raw space in a context URI path"):
    val root = Files.createTempDirectory("ocr-image-coverage-spaced-uri-")
    val images = root.resolve("images")
    val ocr = root.resolve("ocr")
    Files.createDirectories(images.resolve("DoiMoi_0090 17DEC1953"))
    Files.createDirectories(ocr)
    Files.write(images.resolve("DoiMoi_0090 17DEC1953/011.png"), Array[Byte](1))
    Files.writeString(
      ocr.resolve("response.json"),
      """{"responses":[{"context":{"uri":"gs://vie-doc/doi-moi/images/DoiMoi_0090 17DEC1953/011.png"},"fullTextAnnotation":{"text":"recognized text"}}]}""",
    )

    val report = OcrImageCoverage.validate(OcrImageCoverageSettings(images, ocr))

    assertEquals(report.expectedImages, 1)
    assertEquals(report.imagesWithOneResponse, 1)
    assertEquals(report.imagesWithoutResponse, 0)
    assertEquals(report.unmatchedResponses, 0)
    assertEquals(report.matchedPairs.head.identity, ImageIdentity("DoiMoi_0090 17DEC1953", "011.png"))

  test("reports malformed OCR JSON by batch"):
    val root = Files.createTempDirectory("ocr-image-coverage-invalid-json-")
    val images = root.resolve("images")
    val ocr = root.resolve("ocr")
    Files.createDirectories(images.resolve("issue-a"))
    Files.createDirectories(ocr.resolve("batch-broken"))
    Files.write(images.resolve("issue-a/001.jpg"), Array[Byte](1))
    Files.writeString(ocr.resolve("batch-broken/out.json"), "not json")

    val report = OcrImageCoverage.validate(OcrImageCoverageSettings(images, ocr))

    assertEquals(report.expectedImages, 1)
    assertEquals(report.responseCount, 0)
    assertEquals(report.exceptions.count(_.code == CoverageExceptionCode.InvalidJson), 1)
    assertEquals(report.exceptions.find(_.code == CoverageExceptionCode.InvalidJson).flatMap(_.batch), Some("batch-broken"))
