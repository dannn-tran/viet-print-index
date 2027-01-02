package vpi.images

import java.awt.Color
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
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
      val pages = PdfPageRenderer.render(bytes.toByteArray, PdfRenderSettings(72))
      assertEquals(pages.map(_.filename), Vector("001.png"))
      assertEquals(ImageIO.read(new java.io.ByteArrayInputStream(pages.head.bytes)).getWidth, 612)
    finally pdf.close()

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
