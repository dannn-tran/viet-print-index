package document.helper

import cats.effect.kernel.Async

trait PipelineState[F[_]]:
  def recordImageNormalized(asset: ImageAsset): F[Unit]
  def normalizedImages: F[Vector[ImageAsset]]
  def uncertainOcrAssetKeys: F[Vector[String]]
  def recordSubmissionStarted(
      assetKeys: Vector[String],
      submissionId: String,
      outputPrefix: String,
  ): F[Unit]
  def recordJobSubmitted(
      assetKeys: Vector[String],
      operationName: String,
      outputPrefix: String,
  ): F[Unit]
  def pendingOcrOutputPrefixes: F[Vector[(String, Vector[String])]]
  def recordOcrOutputAvailable(assetKeys: Vector[String], outputUris: Vector[String]): F[Unit]
  def completedOcrOutputUris: F[Vector[String]]

trait OcrBatchSubmitter[F[_]]:
  def submit(
      imageUris: Vector[String],
      outputPrefix: String,
      languageHints: Vector[String],
  ): F[String]

trait OcrOutputStorage[F[_]]:
  def listOutputs(outputPrefixes: Vector[String]): F[Map[String, Vector[String]]]
  def upload(source: java.nio.file.Path, destinationUri: String): F[Unit]
  def download(uri: String, destination: java.nio.file.Path): F[Unit]
