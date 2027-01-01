package document.helper

import cats.effect.kernel.{Async, Ref}
import cats.effect.std.Semaphore
import cats.syntax.all.*
import io.circe.Json

private final case class AssetProjection(
    asset: Option[ImageAsset] = None,
    event: Option[String] = None,
    submissionId: Option[String] = None,
    operationName: Option[String] = None,
    outputPrefix: Option[String] = None,
    outputUris: Vector[String] = Vector.empty,
)

final class JsonlPipelineState[F[_]: Async] private (
    store: JsonlEventStore[F],
    projection: Ref[F, Vector[(String, AssetProjection)]],
    lock: Semaphore[F],
) extends PipelineState[F]:
  override def recordImageNormalized(asset: ImageAsset): F[Unit] =
    lock.permit.use { _ =>
      projection.get.flatMap { current =>
        current.find(_._1 == asset.key).map(_._2.asset) match
          case Some(Some(existing)) if existing == asset => Async[F].unit
          case Some(Some(existing)) =>
            Async[F].raiseError[Unit](
              IllegalArgumentException(
                s"Image identity ${asset.key} is already registered as ${existing.relativePath}"
              )
            )
          case _ =>
            val record = event(
              "image_normalized",
              asset.key,
              Json.obj("asset" -> imageAssetJson(asset)),
            )
            store.append(Vector(record)) *> projection.update(currentState =>
              JsonlPipelineState.applyEvent(currentState, record)
            )
      }
    }

  override def normalizedImages: F[Vector[ImageAsset]] =
    projection.get.map(_.collect {
      case (_, state) if state.event.contains("image_normalized") => state.asset
    }.flatten)

  override def uncertainOcrAssetKeys: F[Vector[String]] =
    projection.get.map(_.collect {
      case (assetKey, state) if state.event.contains("ocr_submission_started") => assetKey
    })

  override def recordSubmissionStarted(
      assetKeys: Vector[String],
      submissionId: String,
      outputPrefix: String,
  ): F[Unit] =
    record(assetKeys.map(key => event(
      "ocr_submission_started",
      key,
      Json.obj(
        "submission_id" -> Json.fromString(submissionId),
        "output_prefix" -> Json.fromString(outputPrefix),
      ),
    )))

  override def recordJobSubmitted(
      assetKeys: Vector[String],
      operationName: String,
      outputPrefix: String,
  ): F[Unit] =
    record(assetKeys.map(key => event(
      "ocr_job_submitted",
      key,
      Json.obj(
        "operation_name" -> Json.fromString(operationName),
        "output_prefix" -> Json.fromString(outputPrefix),
      ),
    )))

  override def pendingOcrOutputPrefixes: F[Vector[(String, Vector[String])]] =
    projection.get.map { states =>
      states.foldLeft(Vector.empty[(String, Vector[String])]) {
        case (groups, (assetKey, state))
            if state.event.exists(name => name == "ocr_submission_started" || name == "ocr_job_submitted") =>
          state.outputPrefix.fold(groups) { prefix =>
            val index = groups.indexWhere(_._1 == prefix)
            if index < 0 then groups :+ (prefix -> Vector(assetKey))
            else groups.updated(index, prefix -> (groups(index)._2 :+ assetKey))
          }
        case (groups, _) => groups
      }
    }

  override def recordOcrOutputAvailable(
      assetKeys: Vector[String],
      outputUris: Vector[String],
  ): F[Unit] =
    record(assetKeys.map(key => event(
      "ocr_output_available",
      key,
      Json.obj("output_uris" -> Json.arr(outputUris.map(Json.fromString)*)),
    )))

  override def completedOcrOutputUris: F[Vector[String]] =
    projection.get.map(_.flatMap { case (_, state) =>
      if state.event.contains("ocr_output_available") then state.outputUris else Vector.empty
    }.distinct)

  private def record(events: Vector[EventRecord]): F[Unit] =
    lock.permit.use { _ =>
      store.append(events) *> projection.update { current =>
        events.foldLeft(current)(JsonlPipelineState.applyEvent)
      }
    }

private def stringField(json: Json, field: String): Option[String] =
  json.hcursor.get[String](field).toOption

private def stringVectorField(json: Json, field: String): Option[Vector[String]] =
  json.hcursor.get[Vector[String]](field).toOption

object JsonlPipelineState:
  private[helper] def applyEvent(
      current: Vector[(String, AssetProjection)],
      record: EventRecord,
  ): Vector[(String, AssetProjection)] =
    val previous = current.find(_._1 == record.assetKey).map(_._2).getOrElse(AssetProjection())
    val next = previous.copy(
      asset = if record.event == "image_normalized" then
        record.data.hcursor.downField("asset").focus.flatMap(imageAssetFromJson(_).toOption)
      else previous.asset,
      event = Some(record.event),
      submissionId = stringField(record.data, "submission_id").orElse(previous.submissionId),
      operationName = stringField(record.data, "operation_name").orElse(previous.operationName),
      outputPrefix = stringField(record.data, "output_prefix").orElse(previous.outputPrefix),
      outputUris = stringVectorField(record.data, "output_uris").getOrElse(previous.outputUris),
    )
    val index = current.indexWhere(_._1 == record.assetKey)
    if index < 0 then current :+ (record.assetKey -> next)
    else current.updated(index, record.assetKey -> next)

  def open[F[_]: Async](path: java.nio.file.Path): F[JsonlPipelineState[F]] =
    val store = new JsonlEventStore[F](path)
    for
      events <- store.readAll
      projection <- Ref.of[F, Vector[(String, AssetProjection)]](
        events.foldLeft(Vector.empty[(String, AssetProjection)])(applyEvent)
      )
      lock <- Semaphore[F](1)
    yield new JsonlPipelineState(store, projection, lock)
