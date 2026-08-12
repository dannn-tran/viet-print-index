import unittest

from vie_doc_pipeline.common.assets import ImageAsset, PdfAsset, _source_asset_from_dict


class PdfAssetTest(unittest.TestCase):
    def test_serialises_with_stable_document_key(self) -> None:
        asset = PdfAsset(
            publication_id="doi-moi",
            document_id="issue-001",
            source_url="https://example.test/issue-001.pdf",
            target_path="doi-moi/pdf/issue-001.pdf",
        )

        self.assertEqual(asset.key, "doi-moi/document/issue-001")
        self.assertEqual(PdfAsset.from_dict(asset.to_dict()), asset)

    def test_rejects_missing_or_unknown_asset_kind(self) -> None:
        asset = PdfAsset(
            publication_id="doi-moi",
            document_id="issue-001",
            source_url="https://example.test/issue-001.pdf",
            target_path="doi-moi/pdf/issue-001.pdf",
        )
        raw = asset.to_dict()
        raw.pop("kind")

        with self.assertRaisesRegex(ValueError, "Unknown source asset kind"):
            _source_asset_from_dict(raw)
        with self.assertRaisesRegex(ValueError, "Invalid PDF asset kind"):
            PdfAsset.from_dict({**asset.to_dict(), "kind": "image"})


class ImageAssetTest(unittest.TestCase):
    def test_round_trips_as_an_image_discriminated_variant(self) -> None:
        asset = ImageAsset("pub", "issue", "001", "https://example.test/001.jpg", "pub/images/001.jpg")

        self.assertEqual(ImageAsset.from_dict(asset.to_dict()), asset)
