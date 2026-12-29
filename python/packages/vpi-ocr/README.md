# vpi-ocr

`vpi-ocr` submits image batches to Google Cloud Vision and retrieves the
current status of Vision long-running operations. Vision writes its raw JSON
responses to the GCS prefix provided at submission. The package does not
download, parse, or synchronize those files.

In the intended workflow, GCS is temporary staging for Vision. The caller
keeps the durable OCR archive on the selected local or external drive and
owns synchronization and staging cleanup after verifying the transfer.

## Operations

| Operation | Input | Result |
|---|---|---|
| `submit_batch` | Image GCS URIs, one GCS output prefix, optional language hints | `OcrBatchSubmission` containing the Vision operation name after acceptance. |
| `get_operation_status` | A previously saved Vision operation name | `OperationPending`, `OperationCompleted`, or `OperationFailed`. |

Each function receives the Vision SDK client it needs. The caller owns client
construction and lifetime, the operation name and output prefix, polling
cadence, durable workflow state, and retry policy.

```python
from vpi_ocr import OperationCompleted, get_operation_status, submit_batch

submission = submit_batch(
    image_uris,
    gcs_output_prefix="gs://ocr-results/run-123/batch-0/",
    language_hints=("vi",),
    client=vision_client,
)
status = get_operation_status(submission.operation_name, client=vision_client)
if isinstance(status, OperationCompleted):
    # The workflow can now run its separate GCS-to-disk transfer step.
    ...
```

One submit call is one batch. Vision may write multiple raw JSON objects under
the batch output prefix. The output prefix is not a local download destination.
To copy the completed batch to a local or external drive, the workflow runs a
separate transfer step. The current `vpi-jobs` implementation downloads raw
objects to a temporary staging directory with `gcloud storage cp`, then
publishes them under their GCS object paths in the selected destination. This
keeps local paths and file-transfer tooling out of the OCR package.

The Vision SDK retry option is disabled for both calls. Submission is not
idempotent, so the workflow records a submission-started state and reconciles
an uncertain response before it can submit again. Status checks run once; a
caller that wants to retry a failed status request owns that retry policy.

`OperationStatus` is the union of `OperationPending`, `OperationCompleted`, and
`OperationFailed`. A failed operation includes the provider error code and
message. `get_operation_status()` checks once; it does not poll or wait for
completion.
