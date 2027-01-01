package document.helper

import cats.effect.kernel.Async
import cats.syntax.all.*
import io.circe.Json
import io.circe.parser.parse
import java.nio.channels.FileChannel
import java.nio.charset.StandardCharsets
import java.nio.file.{Files, Path, StandardOpenOption}
import java.time.Instant
import java.util.concurrent.ConcurrentHashMap
import scala.jdk.CollectionConverters.*

final class JsonlEventStore[F[_]: Async](path: Path):
  def readAll: F[Vector[EventRecord]] = Async[F].blocking {
    if !Files.exists(path) then Vector.empty
    else JsonlEventStore.withLocalLock(path) {
      val channel = FileChannel.open(path, StandardOpenOption.READ, StandardOpenOption.WRITE)
      try
        val lock = channel.lock()
        try Files.readAllLines(path, StandardCharsets.UTF_8).asScala.zipWithIndex.flatMap {
        case (line, _) if line.trim.isEmpty => None
        case (line, index) =>
          Some(decodeEvent(line).fold(
            error => throw IllegalArgumentException(s"Invalid event at $path:${index + 1}: $error"),
            identity,
          ))
        }.toVector
        finally lock.release()
      finally channel.close()
    }
  }

  def append(events: Vector[EventRecord]): F[Unit] = Async[F].blocking {
    if events.nonEmpty then
      JsonlEventStore.withLocalLock(path) {
        Files.createDirectories(path.toAbsolutePath.normalize().getParent)
        val channel = FileChannel.open(
          path,
          StandardOpenOption.CREATE,
          StandardOpenOption.WRITE,
          StandardOpenOption.APPEND,
        )
        try
          val lock = channel.lock()
          try
            val text = events.iterator.map(encodeEvent(_).noSpaces + "\n").mkString
            val buffer = StandardCharsets.UTF_8.encode(text)
            while buffer.hasRemaining do channel.write(buffer)
            channel.force(true)
          finally lock.release()
        finally channel.close()
      }
  }

private object JsonlEventStore:
  private val localLocks = new ConcurrentHashMap[Path, Object]()

  def withLocalLock[A](path: Path)(operation: => A): A =
    val key = path.toAbsolutePath.normalize()
    val lock = localLocks.computeIfAbsent(key, _ => new Object())
    lock.synchronized(operation)

private def encodeEvent(event: EventRecord): Json =
  Json.obj(
    "event" -> Json.fromString(event.event),
    "asset_key" -> Json.fromString(event.assetKey),
    "at" -> Json.fromString(event.at),
    "data" -> event.data,
  )

private def decodeEvent(value: String): Either[String, EventRecord] =
  for
    json <- parse(value).leftMap(_.getMessage)
    cursor = json.hcursor
    eventName <- cursor.get[String]("event").leftMap(_.getMessage)
    _ <- Either.cond(
      Set("image_normalized", "ocr_submission_started", "ocr_job_submitted", "ocr_output_available").contains(eventName),
      (),
      s"unknown event $eventName",
    )
    assetKey <- cursor.get[String]("asset_key").leftMap(_.getMessage)
    at <- cursor.get[String]("at").leftMap(_.getMessage)
    data <- cursor.get[Json]("data").leftMap(_.getMessage)
  yield EventRecord(eventName, assetKey, at, data)

private[helper] def imageAssetJson(asset: ImageAsset): Json =
  Json.obj(
    "kind" -> Json.fromString("image"),
    "publication_id" -> Json.fromString(asset.publicationId),
    "issue_id" -> Json.fromString(asset.issueId),
    "page_id" -> Json.fromString(asset.pageId),
    "source_url" -> Json.fromString(asset.sourceUrl),
    "relative_path" -> Json.fromString(asset.relativePath),
    "width" -> asset.width.fold(Json.Null)(Json.fromInt),
    "height" -> asset.height.fold(Json.Null)(Json.fromInt),
    "issue_label" -> asset.issueLabel.fold(Json.Null)(Json.fromString),
    "inverted" -> Json.fromBoolean(asset.inverted),
    "needs_review" -> Json.fromBoolean(asset.needsReview),
  )

private[helper] def imageAssetFromJson(value: Json): Either[String, ImageAsset] =
  val cursor = value.hcursor
  for
    kind <- cursor.get[String]("kind").leftMap(_.getMessage)
    _ <- Either.cond(kind == "image", (), s"expected image asset, got $kind")
    publicationId <- cursor.get[String]("publication_id").leftMap(_.getMessage)
    issueId <- cursor.get[String]("issue_id").leftMap(_.getMessage)
    pageId <- cursor.get[String]("page_id").leftMap(_.getMessage)
    sourceUrl <- cursor.get[String]("source_url").leftMap(_.getMessage)
    relativePath <- cursor.get[String]("relative_path").leftMap(_.getMessage)
    width <- cursor.get[Option[Int]]("width").leftMap(_.getMessage)
    height <- cursor.get[Option[Int]]("height").leftMap(_.getMessage)
    issueLabel <- cursor.get[Option[String]]("issue_label").leftMap(_.getMessage)
    inverted <- cursor.get[Option[Boolean]]("inverted").leftMap(_.getMessage)
    needsReview <- cursor.get[Option[Boolean]]("needs_review").leftMap(_.getMessage)
  yield ImageAsset(
    publicationId,
    issueId,
    pageId,
    sourceUrl,
    relativePath,
    width,
    height,
    issueLabel,
    inverted.getOrElse(false),
    needsReview.getOrElse(false),
  )

private[helper] def event(eventName: String, assetKey: String, data: Json): EventRecord =
  EventRecord(eventName, assetKey, Instant.now().toString, data)
