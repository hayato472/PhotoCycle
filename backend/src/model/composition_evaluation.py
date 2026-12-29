"""Data models for integrated composition evaluation."""

from dataclasses import dataclass

from src.algorithm.composition.camera_projection import (
    CameraFrame,
)

from src.algorithm.composition.landmark_silhouette import (
    LandmarkSilhouette,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    PreparedLandmarkGeometry,
)

from src.algorithm.composition.celestial_projection import (
    CelestialProjection,
)

from src.algorithm.scoring.composition_score import (
    CompositionScore,
)


@dataclass(frozen=True, slots=True, eq=False)
class PreparedCompositionScene:
    """Reusable geometry for one fixed observation scene."""

    landmark_id: str

    frame: CameraFrame

    silhouette: LandmarkSilhouette

    prepared_geometry: PreparedLandmarkGeometry

    evaluation_grid_azimuth_deg: float
    evaluation_altitude_deg: float


@dataclass(frozen=True, slots=True, eq=False)
class CompositionEvaluation:
    """Composition evaluation in the fixed scene frame."""

    landmark_id: str

    score: CompositionScore

    celestial_projection: CelestialProjection

    evaluation_grid_azimuth_deg: float
    evaluation_altitude_deg: float

    celestial_grid_azimuth_deg: float
    celestial_altitude_deg: float
    celestial_angular_diameter_deg: float

    approximate: bool = True
    visibility_verified: bool = False
    framing_verified: bool = False
