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
    assertEquals(ImageNormalization.assess(png(Color.BLACK)), InversionAssessment.LikelyInverted)
    assertEquals(ImageNormalization.assess(png(new Color(80, 80, 80))), InversionAssessment.Uncertain)
    assertEquals(ImageNormalization.assess(png(Color.WHITE)), InversionAssessment.LikelyNormal)

  test("assesses colored pixels with BT.601 luma weighting"):
    assertEquals(ImageNormalization.assess(png(Color.BLUE)), InversionAssessment.LikelyInverted)
    assertEquals(ImageNormalization.assess(png(Color.RED)), InversionAssessment.Uncertain)
    assertEquals(ImageNormalization.assess(png(Color.GREEN)), InversionAssessment.LikelyNormal)

  test("applies provisional brightness cutoffs at their boundaries"):
    assertEquals(ImageNormalization.assess(png(new Color(29, 29, 29))), InversionAssessment.LikelyInverted)
    assertEquals(ImageNormalization.assess(png(new Color(30, 30, 30))), InversionAssessment.Uncertain)
    assertEquals(ImageNormalization.assess(png(new Color(114, 114, 114))), InversionAssessment.Uncertain)
    assertEquals(ImageNormalization.assess(png(new Color(115, 115, 115))), InversionAssessment.LikelyNormal)

  test("inverts pixels and reports the assessment"):
    val normalized = ImageNormalization.invertIfDark(png(Color.BLACK), ImageFormat.Png)
    assertEquals(normalized.assessment, InversionAssessment.LikelyInverted)
    assertEquals(ImageNormalization.assess(normalized.bytes), InversionAssessment.LikelyNormal)

  test("renders one PDF page at a time from a file"):
    val pdf = new org.apache.pdfbox.pdmodel.PDDocument()
    val path = Files.createTempFile("image-normalization-", ".pdf")
    try
      pdf.addPage(new org.apache.pdfbox.pdmodel.PDPage())
      pdf.save(path.toFile)
    finally pdf.close()

    Using.resource(PdfPageRenderer.open(path, PdfRenderSettings(72))) { renderer =>
      assertEquals(renderer.pageCount, 1)
      val page = renderer.renderPage(0)
      assertEquals(page.getWidth, 612)
      assertEquals(ImageNormalization.assess(page), InversionAssessment.LikelyNormal)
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
