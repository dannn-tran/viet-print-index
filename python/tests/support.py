from document_helper.common.config import LocalPdfSource, LocalTarget, PipelineConfig, PublicationConfig
from document_helper.images.config import ExplodeParams


def sample_pipeline_config(config_toml: str = "test-config") -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("test-publication", "Test publication"),
        target=LocalTarget(root="."),
        source=LocalPdfSource(path="."),
        explode=ExplodeParams(),
        config_toml=config_toml,
    )
