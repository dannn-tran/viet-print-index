from vie_doc_pipeline.common.config import LocalPdfSource, LocalTarget, PipelineConfig, PublicationConfig
from vie_doc_pipeline.images.config import ExplodeParams
from vie_doc_pipeline.ocr.config import OcrConfig


def sample_pipeline_config(config_toml: str = "test-config") -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("test-publication", "Test publication"),
        target=LocalTarget(root="."),
        source=LocalPdfSource(path="."),
        explode=ExplodeParams(),
        ocr=OcrConfig(),
        config_toml=config_toml,
    )
