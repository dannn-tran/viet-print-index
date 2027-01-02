package vpi.images

import java.awt.image.BufferedImage
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.IOException
import javax.imageio.ImageIO

enum ImageFormat:
  case Png, Jpeg

enum InversionAssessment:
  case LikelyInverted, Uncertain, LikelyNormal

final case class NormalizedImage(bytes: Array[Byte], assessment: InversionAssessment)

object ImageNormalization:
  // BT.601 luma weights for gamma-encoded RGB, scaled by 1000 for integer arithmetic.
  private val RedLumaWeight = 299L
  private val GreenLumaWeight = 587L
  private val BlueLumaWeight = 114L
  private val LumaWeightScale = 1000L
  // Provisional mean-luma cutoffs; not calibrated against a labeled scan set.
  private val InvertBelowBrightness = 30.0
  private val ReviewBelowBrightness = 115.0

  /** Classify a scan by mean grayscale brightness, preserving ambiguous midtones for review. */
  def assess(bytes: Array[Byte]): InversionAssessment = assess(readImage(bytes))

  /** Classify an already decoded image without decoding it again. */
  def assess(image: BufferedImage): InversionAssessment =
    val pixelCount = image.getWidth.toLong * image.getHeight
    val brightnessTotal =
      (0 until image.getHeight).iterator
        .flatMap(y => (0 until image.getWidth).iterator.map(x => pixelBrightness(image.getRGB(x, y))))
        .map(_.toLong)
        .sum
    val brightness = if pixelCount == 0 then 128.0 else brightnessTotal.toDouble / pixelCount
    if brightness < InvertBelowBrightness then InversionAssessment.LikelyInverted
    else if brightness < ReviewBelowBrightness then InversionAssessment.Uncertain
    else InversionAssessment.LikelyNormal

  /** Invert image colors and encode in the requested raster format. */
  def invert(bytes: Array[Byte], format: ImageFormat): Array[Byte] =
    invertPixels(readImage(bytes), format)

  /** Invert an already decoded image and encode it in the requested raster format. */
  def invert(image: BufferedImage, format: ImageFormat): Array[Byte] = invertPixels(image, format)

  /** Assess an image and encode an inverted copy when its brightness is below the inversion threshold. */
  def invertIfDark(bytes: Array[Byte], format: ImageFormat): NormalizedImage =
    val source = readImage(bytes)
    val assessment = assess(source)
    val output =
      assessment match
        case InversionAssessment.LikelyInverted => invertPixels(source, format)
        case InversionAssessment.Uncertain | InversionAssessment.LikelyNormal => bytes.clone()
    NormalizedImage(output, assessment)

  /** Assess and encode an already decoded image, avoiding a PNG/JPEG decode round trip. */
  def invertIfDark(image: BufferedImage, format: ImageFormat): NormalizedImage =
    val assessment = assess(image)
    val output =
      assessment match
        case InversionAssessment.LikelyInverted => invertPixels(image, format)
        case InversionAssessment.Uncertain | InversionAssessment.LikelyNormal => encode(image, format)
    NormalizedImage(output, assessment)

  private def invertPixels(source: BufferedImage, format: ImageFormat): Array[Byte] =
    val hasAlpha = source.getColorModel.hasAlpha && format == ImageFormat.Png
    val image = new BufferedImage(
      source.getWidth,
      source.getHeight,
      if hasAlpha then BufferedImage.TYPE_INT_ARGB else BufferedImage.TYPE_INT_RGB,
    )
    (0 until source.getHeight).foreach { y =>
      val invertedRow = Array.tabulate(source.getWidth) { x =>
        invertPixel(source.getRGB(x, y))
      }
      image.setRGB(0, y, source.getWidth, 1, invertedRow, 0, source.getWidth)
    }
    encode(image, format)

  private def invertPixel(argb: Int): Int =
    val alpha = (argb >>> 24) & 0xff
    (alpha << 24) |
      ((255 - ((argb >>> 16) & 0xff)) << 16) |
      ((255 - ((argb >>> 8) & 0xff)) << 8) |
      (255 - (argb & 0xff))

  private def readImage(bytes: Array[Byte]): BufferedImage =
    Option(ImageIO.read(new ByteArrayInputStream(bytes)))
      .getOrElse(throw IOException("Input bytes are not a supported image"))

  private def encode(image: BufferedImage, format: ImageFormat): Array[Byte] =
    val output = new ByteArrayOutputStream()
    val writerName = format match
      case ImageFormat.Png  => "png"
      case ImageFormat.Jpeg => "jpeg"
    if !ImageIO.write(image, writerName, output) then throw IOException(s"No image writer for $writerName")
    output.toByteArray

  private def composite(channel: Int, alpha: Int): Int =
    (channel * alpha + 255 * (255 - alpha)) / 255

  private def pixelBrightness(argb: Int): Int =
    val alpha = (argb >>> 24) & 0xff
    val red = composite((argb >>> 16) & 0xff, alpha)
    val green = composite((argb >>> 8) & 0xff, alpha)
    val blue = composite(argb & 0xff, alpha)
    ((red * RedLumaWeight + green * GreenLumaWeight + blue * BlueLumaWeight) / LumaWeightScale).toInt
