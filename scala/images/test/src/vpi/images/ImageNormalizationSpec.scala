package vpi.images

import java.awt.Color
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.nio.file.Files
import javax.imageio.ImageIO
import munit.FunSuite

final class ImageNormalizationSpec extends FunSuite:
  test("assesses dark, midtone, and light images"):
    assertEquals(ImageNormalization.assess(png(Color.BLACK)), InversionAssessment(true, false))
    assertEquals(ImageNormalization.assess(png(new Color(80, 80, 80))), InversionAssessment(false, true))
    assertEquals(ImageNormalization.assess(png(Color.WHITE)), InversionAssessment(false, false))

  test("inverts pixels and adds a suffix to the output name"):
    val normalized = ImageNormalization.normalize(png(Color.BLACK), "page.png")
    assertEquals(normalized.filename, "page-inverted.png")
    assertEquals(ImageNormalization.assess(normalized.bytes), InversionAssessment(false, false))

  test("renders PDF pages as numbered PNG images"):
    val pdf = new org.apache.pdfbox.pdmodel.PDDocument()
    try
      pdf.addPage(new org.apache.pdfbox.pdmodel.PDPage())
      val bytes = new ByteArrayOutputStream()
      pdf.save(bytes)
      val pages = ImageNormalization.renderPdf(bytes.toByteArray, PdfRenderSettings(72))
      assertEquals(pages.map(_._1), Vector("001.png"))
      assertEquals(ImageIO.read(new java.io.ByteArrayInputStream(pages.head._2)).getWidth, 612)
    finally pdf.close()

  test("normalization job writes native images and rendered PDF pages"):
    val input = Files.createTempDirectory("image-normalization-input-")
    val output = Files.createTempDirectory("image-normalization-output-")
    Files.write(input.resolve("dark.png"), png(Color.BLACK))
    val pdf = new org.apache.pdfbox.pdmodel.PDDocument()
    try
      pdf.addPage(new org.apache.pdfbox.pdmodel.PDPage())
      val bytes = new ByteArrayOutputStream()
      pdf.save(bytes)
      Files.write(input.resolve("issue.pdf"), bytes.toByteArray)
    finally pdf.close()

    val summary = ImageNormalizationJob().execute(
      ImageNormalizationSettings(input, output, PdfRenderSettings(72))
    )

    assertEquals(summary.filesVisited, 2)
    assertEquals(summary.imagesWritten, 2)
    assert(Files.isRegularFile(output.resolve("dark-inverted.png")))
    assert(Files.isRegularFile(output.resolve("issue/001.png")))

  private def png(color: Color): Array[Byte] =
    val image = new BufferedImage(2, 2, BufferedImage.TYPE_INT_RGB)
    val graphics = image.createGraphics()
    try
      graphics.setColor(color)
      graphics.fillRect(0, 0, 2, 2)
    finally graphics.dispose()
    val output = new ByteArrayOutputStream()
    ImageIO.write(image, "png", output)
    output.toByteArray
