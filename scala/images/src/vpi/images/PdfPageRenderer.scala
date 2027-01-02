package vpi.images

import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.nio.file.Path
import javax.imageio.ImageIO
import org.apache.pdfbox.Loader
import org.apache.pdfbox.pdmodel.PDDocument
import org.apache.pdfbox.rendering.PDFRenderer

final case class PdfRenderSettings(dpi: Int = 300):
  require(dpi > 0, "dpi must be greater than zero")

final class PdfPageRenderer private (
    document: PDDocument,
    settings: PdfRenderSettings,
) extends AutoCloseable:
  private val renderer = new PDFRenderer(document)

  def pageCount: Int = document.getNumberOfPages

  /** Render one zero-based page to PNG bytes; callers can release them before rendering the next page. */
  def renderPng(pageIndex: Int): Array[Byte] =
    val image = renderer.renderImageWithDPI(pageIndex, settings.dpi.toFloat)
    val output = new ByteArrayOutputStream()
    if !ImageIO.write(image, "png", output) then throw IOException("No image writer for png")
    output.toByteArray

  override def close(): Unit = document.close()

object PdfPageRenderer:
  /** Open a PDF using file-backed access; the caller owns the renderer's lifetime. */
  def open(source: Path, settings: PdfRenderSettings): PdfPageRenderer =
    new PdfPageRenderer(Loader.loadPDF(source.toFile), settings)
