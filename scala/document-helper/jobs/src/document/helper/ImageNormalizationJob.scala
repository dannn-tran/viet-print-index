package document.helper

import java.nio.file.{Files, Path, StandardCopyOption}
import scala.util.Using
import scala.jdk.CollectionConverters.*
import vpi.images.{
  ImageFormat,
  ImageNormalization,
  InversionAssessment,
  PdfPageRenderer,
  PdfRenderSettings,
}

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

    def recordOutput(
        sourceRelative: Path,
        outputRelative: Path,
        normalized: vpi.images.NormalizedImage,
    ): Unit =
      val target = outputRoot.resolve(outputRelative).normalize()
      require(target.startsWith(outputRoot), s"normalized path escapes output root: $outputRelative")
      if !Files.isRegularFile(target) then
        Files.createDirectories(target.getParent)
        publish(target, normalized.bytes)
        written += 1
        if normalized.assessment == InversionAssessment.LikelyInverted then inverted += 1
        if normalized.assessment == InversionAssessment.Uncertain then needsReview += 1
      normalizedFiles += NormalizedImageFile(
        sourceRelative,
        outputRelative,
        normalized.assessment == InversionAssessment.LikelyInverted,
        normalized.assessment == InversionAssessment.Uncertain,
      )

    files.foreach { source =>
      val relative = inputRoot.relativize(source)
      val extension = extensionOf(source)
      if extension == "pdf" then
        val base = relative.resolveSibling(removeExtension(relative.getFileName.toString))
        Using.resource(PdfPageRenderer.open(source, settings.pdf)) { renderer =>
          (0 until renderer.pageCount).foreach { pageIndex =>
            val filename = f"${pageIndex + 1}%03d.png"
            val page = renderer.renderPage(pageIndex)
            val normalized = ImageNormalization.invertIfDark(page, ImageFormat.Png)
            val outputFilename = normalizedFilename(filename, normalized.assessment)
            recordOutput(relative, base.resolve(outputFilename), normalized)
          }
        }
      else if Set("png", "jpg", "jpeg").contains(extension) then
        val bytes = Files.readAllBytes(source)
        val format = if extension == "png" then ImageFormat.Png else ImageFormat.Jpeg
        val filename = relative.getFileName.toString
        val normalized = ImageNormalization.invertIfDark(bytes, format)
        val outputFilename = normalizedFilename(filename, normalized.assessment)
        recordOutput(relative, relative.resolveSibling(outputFilename), normalized)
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

  private def normalizedFilename(filename: String, assessment: InversionAssessment): String =
    if assessment != InversionAssessment.LikelyInverted then filename
    else
      val dot = filename.lastIndexOf('.')
      if dot <= 0 then s"$filename-inverted"
      else s"${filename.substring(0, dot)}-inverted${filename.substring(dot)}"
