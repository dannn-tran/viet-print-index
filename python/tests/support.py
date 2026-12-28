from vpi_jobs.common.config import LocalPdfSource, LocalTarget, PipelineConfig, PublicationConfig
from vpi_jobs.images.config import ExplodeParams
from vpi_jobs.ocr.config import OcrConfig


def sample_pipeline_config(config_toml: str = "test-config") -> PipelineConfig:
    return PipelineConfig(
        publication=PublicationConfig("test-publication", "Test publication"),
        target=LocalTarget(root="."),
        source=LocalPdfSource(path="."),
        explode=ExplodeParams(),
        ocr=OcrConfig(),
        config_toml=config_toml,
    )
