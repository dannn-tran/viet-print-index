package vpi.images

import java.awt.image.BufferedImage
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.IOException
import javax.imageio.ImageIO

final case class InversionAssessment(inverted: Boolean, needsReview: Boolean)

final case class NormalizedImage(
    filename: String,
    bytes: Array[Byte],
    assessment: InversionAssessment,
)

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
