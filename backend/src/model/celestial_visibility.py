"""Result models for sampled celestial disk visibility."""

from dataclasses import dataclass
from enum import IntEnum

import numpy as np
from numpy.typing import NDArray


class DiskRayStatus(IntEnum):
    """Classification of an individual celestial disk ray."""

    UNKNOWN = 0
    CLEAR_IN_MODEL = 1
    BLOCKED = 2
    BELOW_HORIZON = 3


@dataclass(frozen=True, slots=True, eq=False)
class CelestialVisibilityResult:
    """Sampled geometric visibility of a celestial disk."""

    sample_count: int

    clear_count: int
    blocked_count: int
    below_horizon_count: int
    unknown_count: int

    clear_fraction: float
    blocked_fraction: float
    below_horizon_fraction: float
    unknown_fraction: float

    solid_angle_sr: float

    ray_statuses: NDArray[np.uint8]

    terrain_checked: bool = False
    weather_checked: bool = False
    refraction_applied: bool = False

    full_visibility_confirmed: bool = False

    @property
    def visible_fraction(self) -> float:
        """Fraction clear in the evaluated building model."""

        return self.clear_fraction

    @property
    def visible_percent(self) -> float:

        return self.clear_fraction * 100.0

    @property
    def sampled_fully_clear(self) -> bool:

        return self.clear_count == self.sample_count

    @property
    def sampled_fully_blocked(self) -> bool:

        return self.blocked_count == self.sample_count

    @property
    def sampled_fully_below_horizon(self) -> bool:

        return (
            self.below_horizon_count == self.sample_count
        )

    @property
    def sampled_fully_unknown(self) -> bool:

        return self.unknown_count == self.sample_count

    @property
    def sampled_upper_visible_fraction(self) -> float:
        """Clear plus unknown sampled weight.

        This is not a rigorous bound on the continuous disk.
        """

        return min(
            1.0,
            self.clear_fraction + self.unknown_fraction,
        )

    @property
    def clear_solid_angle_sr(self) -> float:

        return self.solid_angle_sr * self.clear_fraction
from src.model.astronomy import CelestialPosition
from src.model.vertical_datum import HeightConversionResult


@dataclass(frozen=True, slots=True, eq=False)
class CelestialObservationResult:
    """Integrated celestial observation result."""

    position: CelestialPosition

    height_conversion: HeightConversionResult

    visibility: CelestialVisibilityResult

    local_origin: tuple[float, float, float]

    grid_azimuth_deg: float

    mesh_code: str

    inside_coverage: bool

    quality: str

    coverage_scope: str = "regional_building_model"

    terrain_checked: bool = False

    weather_checked: bool = False

    full_visibility_confirmed: bool = False
