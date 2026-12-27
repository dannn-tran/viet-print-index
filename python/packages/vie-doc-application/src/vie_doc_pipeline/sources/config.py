"""Configuration values owned by source discovery and fetch stages."""

from dataclasses import dataclass

from vie_doc_pipeline.common.models import PublicationConfig, TargetStorage


@dataclass(frozen=True)
class HttpRequestConfig:
    """Concurrency, pacing, and retry policy for HTTP requests."""

    max_concurrent_requests: int = 4
    min_interval_seconds: float = 0.0
    max_attempts: int = 5
    backoff_factor: float = 1.0
    backoff_max_seconds: float = 30.0
    backoff_jitter_seconds: float = 0.5


@dataclass(frozen=True)
class SourceDiscoverySettings:
    """Identity and path prefixes used while turning found records into assets."""

    publication: PublicationConfig
    pdf_prefix: str
    images_prefix: str


@dataclass(frozen=True)
class SourceFetchSettings:
    """Target and scheduling policy required to fetch source assets."""

    target: TargetStorage
    max_concurrent_requests: int
    retry_delay_seconds: float
