"""Service-level result for detailed celestial occlusion."""

from dataclasses import dataclass

from src.algorithm.visibility.celestial_occlusion_mask import (
    CelestialOcclusionMask,
)


@dataclass(frozen=True, slots=True, eq=False)
class CelestialOcclusionResult:
    """Detailed occlusion at a geographic observation point."""

    position: object
    height_conversion: object

    occlusion: CelestialOcclusionMask

    local_origin: tuple[float, float, float]

    grid_azimuth_deg: float

    mesh_code: str
    inside_coverage: bool

    building_model: str

    elapsed_ms: float

    @property
    def approximate(self) -> bool:
        return True

    @property
    def terrain_checked(self) -> bool:
        return False

    @property
    def weather_checked(self) -> bool:
        return False

    @property
    def full_visibility_confirmed(self) -> bool:
        return False
