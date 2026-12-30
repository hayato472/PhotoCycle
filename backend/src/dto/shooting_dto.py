from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    AwareDatetime,
)

from src.model.astronomy import CelestialBody

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)


class ShootingRequestBase(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    body: CelestialBody

    datetime_value: AwareDatetime

    quality: SamplingQuality = (
        SamplingQuality.STANDARD
    )

    include_terrain: bool = Field(default=False, strict=True)
    include_framing: bool = Field(
        default=False,
        strict=True,
    )

    aspect_ratio: float = Field(
        default=4.0 / 3.0,
        ge=0.5,
        le=3.0,
        strict=True,
    )

    margin_ratio: float = Field(
        default=0.10,
        ge=0.0,
        le=0.5,
        strict=True,
    )


class ShootingEvaluateRequest(ShootingRequestBase):

    candidate_id: str = Field(
        min_length=1,
        max_length=128,
    )

    landmark_id: str = Field(
        min_length=1,
        max_length=128,
    )


class ShootingSearchRequest(ShootingRequestBase):

    latitude: float = Field(
        ge=-90,
        le=90,
        strict=True,
    )

    longitude: float = Field(
        ge=-180,
        le=180,
        strict=True,
    )

    radius_m: float = Field(
        default=2000.0,
        gt=0,
        le=10000,
        strict=True,
    )

    landmark_ids: list[str] | None = Field(
        default=None,
        max_length=11,
    )

    limit: int = Field(
        default=20,
        ge=1,
        le=50,
        strict=True,
    )

    framing_limit: int = Field(
        default=3,
        ge=1,
        le=5,
        strict=True,
    )


class ShootingWindowsRequest(BaseModel):
    """指定地点における撮影可能時間帯検索リクエスト。"""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    candidate_id: str = Field(
        min_length=1,
        max_length=128,
    )

    landmark_id: str = Field(
        min_length=1,
        max_length=128,
    )

    body: CelestialBody

    start_datetime: AwareDatetime

    end_datetime: AwareDatetime

    step_minutes: int = Field(
        default=1,
        ge=1,
        le=60,
        strict=True,
    )

    min_score: float = Field(
        default=0.0,
        ge=0.0,
        le=100.0,
        strict=True,
    )

    quality: SamplingQuality = (
        SamplingQuality.STANDARD
    )

    include_terrain: bool = Field(
        default=False,
        strict=True,
    )

    include_weather: bool = Field(
        default=False,
        strict=True,
    )

    include_samples: bool = Field(
        default=False,
        strict=True,
    )
