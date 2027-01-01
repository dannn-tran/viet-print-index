package document.helper

import cats.effect.kernel.Async
import cats.syntax.all.*
import com.google.cloud.storage.{BlobId, BlobInfo, Storage}
import java.net.URI
import java.nio.file.{Files, Path}
import scala.jdk.CollectionConverters.*
import vpi.ocr.{Ocr, VisionClient}

final class VisionOcrBatchSubmitter[F[_]: cats.Functor](client: VisionClient[F])
    extends OcrBatchSubmitter[F]:
  override def submit(
      imageUris: Vector[String],
      outputPrefix: String,
      languageHints: Vector[String],
  ): F[String] =
    Ocr.submitBatch(imageUris, outputPrefix, languageHints, client)
      .map(_.operationName)

final class GoogleCloudOcrStorage[F[_]: Async](client: Storage)
    extends OcrOutputStorage[F]:
  override def listOutputs(
      outputPrefixes: Vector[String]
  ): F[Map[String, Vector[String]]] = Async[F].blocking {
    outputPrefixes.map { prefix =>
      val (bucket, objectPrefix) = parseGcsUri(prefix)
      val outputs = client.list(bucket, Storage.BlobListOption.prefix(objectPrefix))
        .iterateAll()
        .asScala
        .map(blob => s"gs://$bucket/${blob.getName}")
        .toVector
      prefix -> outputs
    }.toMap
  }

  override def upload(source: Path, destinationUri: String): F[Unit] =
    Async[F].blocking {
      val (bucket, objectName) = parseGcsUri(destinationUri)
      val blobInfo = BlobInfo.newBuilder(BlobId.of(bucket, objectName)).build()
      client.createFrom(blobInfo, source)
      ()
    }

  override def download(uri: String, destination: Path): F[Unit] =
    Async[F].blocking {
      val (bucket, objectName) = parseGcsUri(uri)
      val blob = Option(client.get(bucket, objectName))
        .getOrElse(throw java.io.FileNotFoundException(s"GCS object does not exist: $uri"))
      Files.createDirectories(destination.toAbsolutePath.normalize().getParent)
      blob.downloadTo(destination)
    }

private def parseGcsUri(value: String): (String, String) =
  val uri = URI.create(value)
  val bucket = Option(uri.getHost).filter(_.nonEmpty)
    .getOrElse(throw IllegalArgumentException(s"Expected a GCS URI, got '$value'"))
  val objectName = Option(uri.getPath).getOrElse("").stripPrefix("/")
  require(uri.getScheme == "gs" && objectName.nonEmpty, s"Expected a GCS object URI, got '$value'")
  bucket -> objectName
