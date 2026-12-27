"""Shared, dependency-light domain records for Viet Print Index."""

from vpi_contracts.assets import (
    AssetKind,
    ImageAsset,
    PdfAsset,
    SourceAsset,
    source_asset_from_dict,
)

__all__ = [
    "AssetKind",
    "ImageAsset",
    "PdfAsset",
    "SourceAsset",
    "source_asset_from_dict",
]
