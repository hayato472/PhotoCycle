from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum


class CelestialBody(str, Enum):
    """計算対象となる天体。"""

    SUN = "sun"
    MOON = "moon"


class CelestialEventType(str, Enum):
    """天体イベントの種類。"""

    SUNRISE = "sunrise"
    SUNSET = "sunset"
    MOONRISE = "moonrise"
    MOONSET = "moonset"


class TimeWindowType(str, Enum):
    """撮影に適した時間帯の種類。"""

    GOLDEN_HOUR = "golden_hour"
    BLUE_HOUR = "blue_hour"


@dataclass(frozen=True, slots=True)
class Observer:
    """天体を観測する地点。"""

    latitude: float
    longitude: float
    ellipsoid_height_m: float = 0.0


@dataclass(frozen=True, slots=True)
class CelestialPosition:
    """指定時刻における天体の位置と状態。"""

    body: CelestialBody
    observer: Observer
    datetime_utc: datetime

    azimuth_deg: float
    altitude_deg: float
    distance_km: float
    angular_diameter_deg: float

    phase_angle_deg: float | None = None
    illumination_percent: float | None = None

    refraction_applied: bool = False

    @property
    def above_geometric_horizon(self) -> bool | None:
        """大気差未補正の高度角から地平線上か判定する。"""

        if self.refraction_applied:
            return None

        return self.altitude_deg >= 0.0


@dataclass(frozen=True, slots=True)
class CelestialEvent:
    """日の出・日の入りなどの天体イベント。"""

    event_type: CelestialEventType
    datetime_utc: datetime

    azimuth_deg: float
    altitude_deg: float


@dataclass(frozen=True, slots=True)
class TimeWindow:
    """撮影に適した時間帯。"""

    window_type: TimeWindowType
    start_utc: datetime
    end_utc: datetime

    @property
    def duration_seconds(self) -> float:
        return (
            self.end_utc - self.start_utc
        ).total_seconds()


@dataclass(frozen=True, slots=True)
class EphemerisInfo:
    """天体暦データの仕様と検証情報。"""

    dataset: str
    provider: str

    size_bytes: int
    md5: str
    sha256: str

    start_jd: float
    end_jd: float
    time_scale: str

    segment_count: int
@dataclass(frozen=True, slots=True)
class DailyAstronomySummary:
    """指定日の天体イベントと撮影時間帯。"""

    observer: Observer

    local_date: date
    timezone_name: str

    start_utc: datetime
    end_utc: datetime

    sun_events: tuple[CelestialEvent, ...]
    moon_events: tuple[CelestialEvent, ...]

    time_windows: tuple[TimeWindow, ...]

    terrain_checked: bool = False
    buildings_checked: bool = False
    weather_checked: bool = False