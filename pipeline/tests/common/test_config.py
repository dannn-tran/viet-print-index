from pathlib import Path
import tempfile
import unittest

from vie_doc_pipeline.common.config import LocalTarget, UrlSequencePdfSource, _parse_explode, _parse_http_requests, _parse_ocr, _parse_source, _parse_target, load_config
from vie_doc_pipeline.http import HttpRequestConfig


class PipelineConfigTest(unittest.TestCase):
    def test_parse_source_constructs_a_typed_sequence_source(self) -> None:
        source = _parse_source({
            "type": "url_sequence",
            "range": [1, 2],
            "urls": ["extra.pdf"],
            "base_url": "https://example.test/issues",
        })

        self.assertEqual(
            source,
            UrlSequencePdfSource(
                base_url="https://example.test/issues",
                pattern="{}.pdf",
                issue_range=(1, 2),
                extra_urls=("extra.pdf",),
            ),
        )

    def test_parse_target_supports_local_root(self) -> None:
        self.assertEqual(
            _parse_target({"type": "local", "root": "out/preview", "images_prefix": "pages"}),
            LocalTarget(root="out/preview", images_prefix="pages"),
        )

    def test_parse_http_requests_uses_explicit_request_names(self) -> None:
        self.assertEqual(
            _parse_http_requests({
                "max_concurrent_requests": 2,
                "min_interval_seconds": 1.0,
                "response_text_encoding": "latin-1",
            }),
            HttpRequestConfig(
                max_concurrent_requests=2,
                min_interval_seconds=1.0,
                response_text_encoding="latin-1",
            ),
        )

    def test_loaded_config_carries_exact_toml(self) -> None:
        config_path = Path("sources/nlv-cuu-quoc.toml")
        config = load_config(config_path)
        toml_text = config_path.read_bytes().decode("utf-8")

        self.assertEqual(config.config_toml, toml_text)

    def test_rejects_invalid_source_date(self) -> None:
        with self.assertRaisesRegex(ValueError, "source.from_date"):
            _parse_source({
                "type": "veridian",
                "catalogue_url": "https://example.test/catalogue",
                "image_server_url": "https://example.test/images",
                "title_id": "WNyf",
                "from_date": "not-a-date",
                "to_date": "1951-01-31",
            })

    def test_rejects_coercible_but_invalid_config_values(self) -> None:
        with self.assertRaisesRegex(ValueError, "explode.negate_png"):
            _parse_explode({"negate_png": "false"})
        with self.assertRaisesRegex(ValueError, "ocr.language_hints"):
            _parse_ocr({"language_hints": "vi"})
        with self.assertRaisesRegex(ValueError, "source.type"):
            _parse_source({"type": 1})

    def test_rejects_incomplete_veridian_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "example.toml"
            path.write_text("""
[publication]
id = "example"
name = "Example"
[target]
type = "gcs"
project = "project"
bucket = "bucket"
pdf_prefix = "pdf"
images_prefix = "images"
ocr_output_prefix = "ocr"
[source]
type = "veridian"
catalogue_url = "https://example.test/catalogue"
image_server_url = "https://example.test/images"
title_id = "WNyf"
""", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "from_date"):
                load_config(Path(directory) / "example.toml")
