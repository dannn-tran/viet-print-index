package vpi.images

import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.io.IOException
import javax.imageio.ImageIO
import org.apache.pdfbox.Loader
import org.apache.pdfbox.rendering.PDFRenderer

final case class PdfRenderSettings(dpi: Int = 300):
  require(dpi > 0, "dpi must be greater than zero")

final case class RenderedPage(filename: String, bytes: Array[Byte])

object PdfPageRenderer:
  /** Render each PDF page to a numbered PNG image. */
  def render(bytes: Array[Byte], settings: PdfRenderSettings): Vector[RenderedPage] =
    val document = Loader.loadPDF(bytes)
    try
      val renderer = new PDFRenderer(document)
      (0 until document.getNumberOfPages).iterator.map { index =>
        val image = renderer.renderImageWithDPI(index, settings.dpi.toFloat)
        RenderedPage(f"${index + 1}%03d.png", encode(image))
      }.toVector
    finally document.close()

  private def encode(image: BufferedImage): Array[Byte] =
    val output = new ByteArrayOutputStream()
    if !ImageIO.write(image, "png", output) then throw IOException("No image writer for png")
    output.toByteArray
