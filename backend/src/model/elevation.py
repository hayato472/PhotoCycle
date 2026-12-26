from dataclasses import dataclass
from enum import Enum


class ElevationStatus(str, Enum):

    AVAILABLE = "available"

    NO_DATA = "no_data"

    OUTSIDE_COVERAGE = "outside_coverage"

    MIXED_SOURCE = "mixed_source"


class InterpolationMethod(str, Enum):

    NEAREST = "nearest"

    BILINEAR = "bilinear"


class DEMSource(str, Enum):

    DEM5A = "dem5a"

    DEM5B = "dem5b"

    DEM5C = "dem5c"

    DEM10B = "dem"


@dataclass(frozen=True, slots=True)
class ElevationResult:

    latitude: float

    longitude: float

    status: ElevationStatus

    ground_elevation_m: float | None

    source: DEMSource | None

    interpolation: InterpolationMethod

    vertical_reference: str = "orthometric"

    @property
    def available(self) -> bool:

        return self.status == ElevationStatus.AVAILABLE


@dataclass(frozen=True, slots=True)
class ObserverElevationResult:

    ground: ElevationResult

    eye_height_m: float

    orthometric_height_m: float | None

    ellipsoid_height_m: float | None

    geoid_height_m: float | None

    @property
    def available(self) -> bool:

        return (
            self.ground.available
            and self.orthometric_height_m is not None
            and self.ellipsoid_height_m is not None
        )