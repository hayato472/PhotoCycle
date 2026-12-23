from pydantic import BaseModel, ConfigDict, Field

from src.model.visibility import (
    Observation,
    VisibilityResult,
    VisibilityStatus
)


class ObservationRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
        from_attributes=True
    )

    latitude: float = Field(
        ge=-90,
        le=90,
        description="WGS84 latitude in degrees"
    )

    longitude: float = Field(
        ge=-180,
        le=180,
        description="WGS84 longitude in degrees"
    )

    elevation: float = Field(
        description="Observer orthometric height in metres"
    )

    azimuth: float = Field(
        ge=0,
        lt=360,
        description="True north azimuth in degrees"
    )

    altitude: float = Field(
        ge=-90,
        le=90,
        description="Altitude angle in degrees"
    )

    def to_observation(self) -> Observation:

        return Observation(
            latitude=self.latitude,
            longitude=self.longitude,
            elevation=self.elevation,
            azimuth=self.azimuth,
            altitude=self.altitude
        )


class VisibilityResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    status: VisibilityStatus

    observation: ObservationRequest

    mesh_code: str

    inside_coverage: bool

    building_blocked: bool | None

    grid_azimuth: float | None = None

    local_origin: tuple[
        float, float, float
    ] | None = None

    direction: tuple[
        float, float, float
    ] | None = None

    building_id: str | None = None

    building_lod: int | None = None

    distance: float | None = None

    hit_latitude: float | None = None

    hit_longitude: float | None = None

    hit_elevation: float | None = None

    terrain_checked: bool

    full_visibility_confirmed: bool

    @classmethod
    def from_result(
        cls,
        result: VisibilityResult
    ) -> "VisibilityResponse":

        return cls.model_validate(result)


class VisibilityBatchRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    observations: list[ObservationRequest] = Field(
        min_length=1,
        max_length=1000
    )


class VisibilityBatchResponse(BaseModel):

    count: int

    elapsed_ms: float

    results: list[VisibilityResponse]


class VisibilityEngineStatusResponse(BaseModel):

    ready: bool

    warmed_up: bool = False

    buildings: int = 0

    lod1_buildings: int = 0

    lod2_buildings: int = 0

    vertices: int = 0

    triangles: int = 0

    mesh_codes: list[str] = Field(
        default_factory=list
    )

    missing_meshes: list[str] = Field(
        default_factory=list
    )

    horizontal_crs: str | None = None

    terrain_checked: bool = False

    message: str