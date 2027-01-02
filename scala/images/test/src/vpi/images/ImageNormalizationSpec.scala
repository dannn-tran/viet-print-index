package vpi.images

import java.awt.Color
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.nio.file.Files
import javax.imageio.ImageIO
import munit.FunSuite
import scala.util.Using

final class ImageNormalizationSpec extends FunSuite:
  test("assesses dark, midtone, and light images"):
    assertEquals(ImageNormalization.assess(png(Color.BLACK)), InversionAssessment(true, false))
    assertEquals(ImageNormalization.assess(png(new Color(80, 80, 80))), InversionAssessment(false, true))
    assertEquals(ImageNormalization.assess(png(Color.WHITE)), InversionAssessment(false, false))

  test("inverts pixels and adds a suffix to the output name"):
    val normalized = ImageNormalization.normalize(png(Color.BLACK), "page.png")
    assertEquals(normalized.filename, "page-inverted.png")
    assertEquals(ImageNormalization.assess(normalized.bytes), InversionAssessment(false, false))

  test("renders one PDF page at a time from a file"):
    val pdf = new org.apache.pdfbox.pdmodel.PDDocument()
    val path = Files.createTempFile("image-normalization-", ".pdf")
    try
      pdf.addPage(new org.apache.pdfbox.pdmodel.PDPage())
      pdf.save(path.toFile)
    finally pdf.close()

    Using.resource(PdfPageRenderer.open(path, PdfRenderSettings(72))) { renderer =>
      assertEquals(renderer.pageCount, 1)
      val page = renderer.renderPng(0)
      assertEquals(ImageIO.read(new java.io.ByteArrayInputStream(page)).getWidth, 612)
    }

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
