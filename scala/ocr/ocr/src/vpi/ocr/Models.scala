package vpi.ocr

final case class OcrBatchSubmission(operationName: String)

sealed trait OperationStatus:
  def operationName: String

final case class OperationPending(operationName: String) extends OperationStatus
final case class OperationCompleted(operationName: String) extends OperationStatus
final case class OperationFailed(
    operationName: String,
    errorCode: Int,
    errorMessage: String,
) extends OperationStatus
