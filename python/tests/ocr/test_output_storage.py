from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from vpi_jobs.ocr.output_storage import GoogleCloudOcrStorage


class GoogleCloudOcrStorageTests(TestCase):
    @patch("vpi_jobs.ocr.output_storage.storage.Client")
    def test_listing_output_prefixes__then_returns_gcs_uris(
        self, client_factory
    ) -> None:
        client = client_factory.return_value
        client.list_blobs.return_value = [
            SimpleNamespace(name="ocr/job-1/a.json"),
            SimpleNamespace(name="ocr/job-1/b.json"),
        ]

        outputs = GoogleCloudOcrStorage("project").list_outputs(
            "project", ("gs://bucket/ocr/job-1/",)
        )

        self.assertEqual(
            outputs,
            {
                "gs://bucket/ocr/job-1/": (
                    "gs://bucket/ocr/job-1/a.json",
                    "gs://bucket/ocr/job-1/b.json",
                )
            },
        )
        client_factory.assert_called_once_with(project="project")
        client.list_blobs.assert_called_once_with("bucket", prefix="ocr/job-1/")

    @patch("vpi_jobs.ocr.output_storage.storage.Client")
    def test_listing_empty_prefix__then_returns_no_outputs(
        self, client_factory
    ) -> None:
        client_factory.return_value.list_blobs.return_value = []

        outputs = GoogleCloudOcrStorage("project").list_outputs(
            "project", ("gs://bucket/ocr/pending/",)
        )

        self.assertEqual(outputs, {"gs://bucket/ocr/pending/": ()})

    def test_downloading_output__then_passes_uri_and_staging_path_to_gcloud(
        self,
    ) -> None:
        destination = Path("/tmp/staging/output.json")

        with (
            patch("vpi_jobs.ocr.output_storage.storage.Client"),
            patch("vpi_jobs.ocr.output_storage.subprocess.run") as run,
        ):
            GoogleCloudOcrStorage("project").download(
                "gs://bucket/ocr/job-1/output.json", destination
            )

        run.assert_called_once_with(
            [
                "gcloud",
                "--project",
                "project",
                "storage",
                "cp",
                "gs://bucket/ocr/job-1/output.json",
                str(destination),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_uploading_local_image__then_passes_paths_to_gcloud(self) -> None:
        source = Path("/tmp/archive/images/page-1.png")
        destination_uri = "gs://bucket/vie-doc/inputs/images/page-1.png"

        with (
            patch("vpi_jobs.ocr.output_storage.storage.Client"),
            patch("vpi_jobs.ocr.output_storage.subprocess.run") as run,
        ):
            GoogleCloudOcrStorage("project").upload(source, destination_uri)

        run.assert_called_once_with(
            [
                "gcloud",
                "--project",
                "project",
                "storage",
                "cp",
                str(source),
                destination_uri,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
