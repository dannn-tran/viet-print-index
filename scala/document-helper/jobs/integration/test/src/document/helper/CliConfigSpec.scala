package document.helper

import java.nio.file.Files
import munit.FunSuite

final class CliConfigSpec extends FunSuite:
  test("loads a pdf-links workflow and resolves paths beside the config"):
    val root = Files.createTempDirectory("document-helper-cli-config-")
    val configPath = root.resolve("job.toml")
    Files.writeString(configPath, pdfLinksConfig)

    val config = CliWorkflowConfig.load(configPath)

    assertEquals(config.publicationId, "doi-moi")
    assertEquals(config.source, DownloadSource.WebPagePdfLinks(
      sttp.model.Uri.unsafeParse("https://example.org/index"),
      java.nio.file.Path.of("pdfs"),
    ))
    assertEquals(config.downloadRoot, root.resolve("downloads"))
    assertEquals(config.normalizedRoot, root.resolve("normalized"))
    assertEquals(config.ocrSettings.inputBatchSize, 25)
    assertEquals(config.ocrSettings.ocr.languageHints, Vector("vi"))

  test("loads Veridian source and endpoint settings as a distinct variant"):
    val root = Files.createTempDirectory("document-helper-cli-veridian-")
    val configPath = root.resolve("job.toml")
    Files.writeString(configPath, veridianConfig)

    val config = CliWorkflowConfig.load(configPath)

    assert(config.source.isInstanceOf[DownloadSource.Veridian])
    assertEquals(config.veridianEndpoints.map(_.catalogue.toString), Some("https://catalogue.example.org"))
    assertEquals(config.veridianEndpoints.map(_.imageServer.toString), Some("https://images.example.org"))

  test("rejects unknown workflow and source kinds at the config boundary"):
    val root = Files.createTempDirectory("document-helper-cli-invalid-")
    val workflowPath = root.resolve("workflow.toml")
    Files.writeString(workflowPath, pdfLinksConfig.replace("download-normalize-ocr", "arbitrary"))
    intercept[IllegalArgumentException](CliWorkflowConfig.load(workflowPath))

    val sourcePath = root.resolve("source.toml")
    Files.writeString(sourcePath, pdfLinksConfig.replace("pdf-links", "anything"))
    intercept[IllegalArgumentException](CliWorkflowConfig.load(sourcePath))

  test("parses the built-in and individual command forms"):
    assertEquals(
      CliCommand.parse(List("run", "--config", "job.toml", "--max-items", "10")),
      Right(CliCommand(CliAction.Run, Some(java.nio.file.Path.of("job.toml")), Some(10))),
    )
    assertEquals(
      CliCommand.parse(List("download", "--config", "job.toml")),
      Right(CliCommand(CliAction.Download, Some(java.nio.file.Path.of("job.toml")), None)),
    )
    assert(CliCommand.parse(List("normalize", "--config", "job.toml", "--max-items", "2")).isLeft)

  test("parses OCR coverage validation flags independently of workflow TOML"):
    val parsed = CliCommand.parse(
      List(
        "validate-ocr",
        "--images", "data/images",
        "--ocr", "data/ocr",
        "--report", "coverage.txt",
        "--uri-issue-segment-from-end", "3",
        "--no-word-geometry",
      )
    )

    assert(parsed.isRight)
    val command = parsed.toOption.get
    assertEquals(command.action, CliAction.ValidateOcr)
    assertEquals(command.validation.map(_.reportPath), Some(Some(java.nio.file.Path.of("coverage.txt"))))
    assertEquals(command.validation.map(_.settings.uriIdentityRule.issueSegmentFromEnd), Some(3))
    assertEquals(command.validation.map(_.settings.geometryExpectation), Some(vpi.validation.GeometryExpectation(page = true, word = false)))

  private val pdfLinksConfig =
    """[workflow]
      |kind = "download-normalize-ocr"
      |publication_id = "doi-moi"
      |
      |[source]
      |kind = "pdf-links"
      |page_url = "https://example.org/index"
      |
      |[download]
      |destination = "downloads"
      |
      |[normalize]
      |output = "normalized"
      |pdf_dpi = 144
      |
      |[ocr]
      |state_file = "state/events.jsonl"
      |gcs_bucket = "ocr-staging"
      |destination = "ocr-output"
      |staging_directory = "ocr-staging-local"
      |input_batch_size = 25
      |language_hints = ["vi"]
      |""".stripMargin

  private val veridianConfig =
    pdfLinksConfig
      .replace("kind = \"pdf-links\"", "kind = \"veridian\"")
      .replace("page_url = \"https://example.org/index\"", """title_id = "DM"
        |from = "1940-01-01"
        |to = "1940-12-31"
        |catalogue_url = "https://catalogue.example.org"
        |image_server_url = "https://images.example.org"
        |""".stripMargin)
