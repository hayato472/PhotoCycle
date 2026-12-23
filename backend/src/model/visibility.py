from dataclasses import dataclass
from enum import Enum


class VisibilityStatus(str, Enum):

    BLOCKED = "blocked"

    CLEAR_IN_MODEL = "clear_in_model"

    OUTSIDE_COVERAGE = "outside_coverage"

    BELOW_HORIZON = "below_horizon"


@dataclass(frozen=True, slots=True)
class Observation:

    latitude: float

    longitude: float

    elevation: float

    azimuth: float

    altitude: float


@dataclass(frozen=True, slots=True)
class VisibilityResult:

    status: VisibilityStatus

    observation: Observation

    mesh_code: str

    inside_coverage: bool

    grid_azimuth: float | None = None

    local_origin: tuple[float, float, float] | None = None

    direction: tuple[float, float, float] | None = None

    building_id: str | None = None

    building_lod: int | None = None

    distance: float | None = None

    hit_latitude: float | None = None

    hit_longitude: float | None = None

    hit_elevation: float | None = None

    terrain_checked: bool = False

    full_visibility_confirmed: bool = False

    @property
    def building_blocked(self) -> bool | None:

        if self.status == VisibilityStatus.BLOCKED:

            return True

        if self.status == VisibilityStatus.CLEAR_IN_MODEL:

            return False

        return None