"""Configuration values owned by image preparation and calibration."""

from dataclasses import dataclass

from vie_doc_pipeline.common.models import TargetStorage


@dataclass(frozen=True)
class ExplodeParams:
    negate_png: bool = False
    preserve_crop: bool = False
    preserve_orientation: bool = False
    no_annotations: bool = False
    no_text: bool = False
    dpi: int = 300

    def __post_init__(self) -> None:
        if self.dpi < 1:
            raise ValueError("dpi must be at least one")


@dataclass(frozen=True)
class ImageNormalizationSettings:
    """Target and PDF rendering options required to prepare page images."""

    target: TargetStorage
    explode: ExplodeParams


@dataclass(frozen=True)
class ImageCalibrationSettings:
    """Publication identity used to choose the default calibration directory."""

    publication_id: str
