package document.helper

import java.awt.Color
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.nio.file.Files
import javax.imageio.ImageIO
import munit.FunSuite
import vpi.images.PdfRenderSettings

final class ImageNormalizationJobSpec extends FunSuite:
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
