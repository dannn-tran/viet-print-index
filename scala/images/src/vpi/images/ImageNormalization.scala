package vpi.images

import java.awt.image.BufferedImage
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.nio.file.{Files, Path, StandardCopyOption}
import javax.imageio.ImageIO
import org.apache.pdfbox.Loader
import org.apache.pdfbox.rendering.PDFRenderer
import scala.jdk.CollectionConverters.*

final case class InversionAssessment(inverted: Boolean, needsReview: Boolean)

final case class NormalizedImage(
    filename: String,
    bytes: Array[Byte],
    assessment: InversionAssessment,
)

final case class PdfRenderSettings(dpi: Int = 300):
  require(dpi > 0, "dpi must be greater than zero")

final case class ImageNormalizationSettings(
    inputRoot: Path,
    outputRoot: Path,
    pdf: PdfRenderSettings = PdfRenderSettings(),
)

final case class ImageNormalizationSummary(
    filesVisited: Int,
    imagesWritten: Int,
    inverted: Int,
    needsReview: Int,
    files: Vector[NormalizedImageFile],
)

final case class NormalizedImageFile(
    sourceRelativePath: Path,
    relativePath: Path,
    inverted: Boolean,
    needsReview: Boolean,
)

final class ImageNormalizationJob:
  /** Prepare raster images and PDF pages under a separate output root. */
  def execute(settings: ImageNormalizationSettings): ImageNormalizationSummary =
    val inputRoot = settings.inputRoot.toAbsolutePath.normalize()
    val outputRoot = settings.outputRoot.toAbsolutePath.normalize()
    require(Files.isDirectory(inputRoot), s"input root is not a directory: $inputRoot")
    require(!outputRoot.startsWith(inputRoot), "output root must be outside the input root")

    val files =
      val walk = Files.walk(inputRoot)
      try walk.iterator().asScala.filter(Files.isRegularFile(_)).toVector.sorted
      finally walk.close()

    var written = 0
    var inverted = 0
    var needsReview = 0
    val normalizedFiles = Vector.newBuilder[NormalizedImageFile]
    files.foreach { source =>
      val relative = inputRoot.relativize(source)
      val extension = extensionOf(source)
      val bytes = Files.readAllBytes(source)
      val outputs =
        if extension == "pdf" then
          val base = relative.resolveSibling(removeExtension(relative.getFileName.toString))
          ImageNormalization.renderPdf(bytes, settings.pdf).map { case (filename, pageBytes) =>
            val normalized = ImageNormalization.normalize(pageBytes, filename)
            (base.resolve(normalized.filename), normalized)
          }
        else if Set("png", "jpg", "jpeg").contains(extension) then
          val normalized = ImageNormalization.normalize(bytes, relative.getFileName.toString)
          Vector((relative.resolveSibling(normalized.filename), normalized))
        else Vector.empty

      outputs.foreach { case (outputRelative, normalized) =>
        val target = outputRoot.resolve(outputRelative).normalize()
        require(target.startsWith(outputRoot), s"normalized path escapes output root: $outputRelative")
        if !Files.isRegularFile(target) then
          Files.createDirectories(target.getParent)
          publish(target, normalized.bytes)
          written += 1
          if normalized.assessment.inverted then inverted += 1
          if normalized.assessment.needsReview then needsReview += 1
        normalizedFiles += NormalizedImageFile(
          relative,
          outputRelative,
          normalized.assessment.inverted,
          normalized.assessment.needsReview,
        )
      }
    }
    ImageNormalizationSummary(files.size, written, inverted, needsReview, normalizedFiles.result())

  private def publish(target: Path, bytes: Array[Byte]): Unit =
    val temporary = Files.createTempFile(target.getParent, s".${target.getFileName}.", ".part")
    try
      Files.write(temporary, bytes)
      try Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE)
      catch case _: java.nio.file.FileAlreadyExistsException => ()
    finally Files.deleteIfExists(temporary)

  private def extensionOf(path: Path): String =
    val name = path.getFileName.toString
    val dot = name.lastIndexOf('.')
    if dot < 0 then "" else name.substring(dot + 1).toLowerCase(java.util.Locale.ROOT)

  private def removeExtension(name: String): String =
    val dot = name.lastIndexOf('.')
    if dot < 0 then name else name.substring(0, dot)

object ImageNormalization:
  /** Classify a scan by mean grayscale brightness, preserving ambiguous midtones for review. */
  def assess(bytes: Array[Byte]): InversionAssessment =
    val image = readImage(bytes)
    var brightnessTotal = 0L
    var pixelCount = 0L
    var y = 0
    while y < image.getHeight do
      var x = 0
      while x < image.getWidth do
        val argb = image.getRGB(x, y)
        val alpha = (argb >>> 24) & 0xff
        val red = composite((argb >>> 16) & 0xff, alpha)
        val green = composite((argb >>> 8) & 0xff, alpha)
        val blue = composite(argb & 0xff, alpha)
        brightnessTotal += (red * 299L + green * 587L + blue * 114L) / 1000L
        pixelCount += 1
        x += 1
      y += 1
    val brightness = if pixelCount == 0 then 128.0 else brightnessTotal.toDouble / pixelCount
    if brightness < 30 then InversionAssessment(inverted = true, needsReview = false)
    else if brightness < 115 then InversionAssessment(inverted = false, needsReview = true)
    else InversionAssessment(inverted = false, needsReview = false)

  /** Invert image colors and encode using PNG or JPEG according to the filename. */
  def invert(bytes: Array[Byte], filename: String): Array[Byte] =
    val source = readImage(bytes)
    val hasAlpha = source.getColorModel.hasAlpha && filename.toLowerCase.endsWith(".png")
    val image = new BufferedImage(
      source.getWidth,
      source.getHeight,
      if hasAlpha then BufferedImage.TYPE_INT_ARGB else BufferedImage.TYPE_INT_RGB,
    )
    var y = 0
    while y < source.getHeight do
      var x = 0
      while x < source.getWidth do
        val argb = source.getRGB(x, y)
        val alpha = (argb >>> 24) & 0xff
        val inverted =
          (alpha << 24) |
            ((255 - ((argb >>> 16) & 0xff)) << 16) |
            ((255 - ((argb >>> 8) & 0xff)) << 8) |
            (255 - (argb & 0xff))
        image.setRGB(x, y, inverted)
        x += 1
      y += 1
    encode(image, if filename.toLowerCase.endsWith(".png") then "png" else "jpeg")

  /** Render each PDF page to a numbered PNG image. */
  def renderPdf(bytes: Array[Byte], settings: PdfRenderSettings): Vector[(String, Array[Byte])] =
    val document = Loader.loadPDF(bytes)
    try
      val renderer = new PDFRenderer(document)
      (0 until document.getNumberOfPages).iterator.map { index =>
        val image = renderer.renderImageWithDPI(index, settings.dpi.toFloat)
        f"${index + 1}%03d.png" -> encode(image, "png")
      }.toVector
    finally document.close()

  /** Assess an image and encode an inverted copy only when classification or an override requests it. */
  def normalize(
      bytes: Array[Byte],
      filename: String,
      forceInverted: Boolean = false,
  ): NormalizedImage =
    val assessment = assess(bytes)
    val shouldInvert = forceInverted || assessment.inverted
    val outputName = if shouldInvert then withInvertedSuffix(filename) else filename
    val output = if shouldInvert then invert(bytes, filename) else bytes.clone()
    NormalizedImage(
      outputName,
      output,
      InversionAssessment(inverted = shouldInvert, needsReview = assessment.needsReview && !shouldInvert),
    )

  private def readImage(bytes: Array[Byte]): BufferedImage =
    Option(ImageIO.read(new ByteArrayInputStream(bytes)))
      .getOrElse(throw IOException("Input bytes are not a supported image"))

  private def encode(image: BufferedImage, format: String): Array[Byte] =
    val output = new ByteArrayOutputStream()
    if !ImageIO.write(image, format, output) then throw IOException(s"No image writer for $format")
    output.toByteArray

  private def composite(channel: Int, alpha: Int): Int =
    (channel * alpha + 255 * (255 - alpha)) / 255

  private def withInvertedSuffix(filename: String): String =
    val dot = filename.lastIndexOf('.')
    if dot <= 0 then s"$filename-inverted"
    else s"${filename.substring(0, dot)}-inverted${filename.substring(dot)}"
