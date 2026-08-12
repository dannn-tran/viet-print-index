"""Discover external source records and record source assets."""

from itertools import islice
from pathlib import PurePosixPath
import urllib.parse
from dataclasses import dataclass

from vie_doc_pipeline.common.assets import PdfAsset, SourceAsset, ImageAsset
from vie_doc_pipeline.common.config import PipelineConfig
from vie_doc_pipeline.sources.models import DiscoveredSourceItem
from vie_doc_pipeline.sources.factory import SourceItemProviderFactory
from vie_doc_pipeline.ledger.events import source_discovered
from vie_doc_pipeline.state import PipelineState


@dataclass(frozen=True)
class SourceItemAssetMapper:
    """Map typed source-provider records using one run's configuration."""

    config: PipelineConfig

    def to_asset(self, item: DiscoveredSourceItem) -> SourceAsset:
        """Convert one source-provider record into a durable asset identity."""
        match item.kind:
            case "image":
                if not item.issue_id or not item.page_id:
                    raise ValueError(
                        f"Image source item is missing issue/page identity: {item.source_url}"
                    )
                return ImageAsset(
                    publication_id=self.config.publication.id,
                    issue_id=item.issue_id,
                    page_id=item.page_id,
                    source_url=item.source_url,
                    target_path=f"{self.config.target.images_prefix}/{item.issue_label or item.issue_id}/{item.page_id}.jpg",
                    width=item.width,
                    height=item.height,
                    issue_label=item.issue_label,
                )
            case "pdf":
                filename = (
                    PurePosixPath(urllib.parse.urlsplit(item.source_url).path).name
                    or PurePosixPath(item.source_url).name
                )
                document_id = urllib.parse.unquote(filename).removesuffix(".pdf")
                return PdfAsset(
                    publication_id=self.config.publication.id,
                    document_id=document_id,
                    source_url=item.source_url,
                    target_path=f"{self.config.target.pdf_prefix}/{filename}",
                )
            case _:
                raise ValueError(f"Unknown source item kind: {item.kind!r}")


class SourceAssetDiscoveryService:
    """Discover source records and persist new source assets.

    The mapper and provider factory are bound once for the lifetime of the
    service. HTTP resources remain owned by the outer command runner.
    """

    def __init__(self, state: PipelineState, provider_factory: SourceItemProviderFactory) -> None:
        self._state = state
        self._asset_mapper = SourceItemAssetMapper(state.configuration)
        self._provider_factory = provider_factory

    def execute(self, max_items: int | None = None) -> list[SourceAsset]:
        """Discover external source records that are not already recorded."""
        source_item_provider = self._provider_factory.create()
        known_asset_keys = set(self._state.asset_keys())
        new_assets: list[SourceAsset] = []
        for item in islice(source_item_provider.iter_source_items(), max_items):
            asset = self._asset_mapper.to_asset(item)
            if asset.key not in known_asset_keys:
                self._state.record(source_discovered(asset))
                known_asset_keys.add(asset.key)
                new_assets.append(asset)
        return new_assets
