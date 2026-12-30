import math
from threading import local
from datetime import datetime, timezone
from collections.abc import Sequence

import numpy as np

from skyfield.api import wgs84
from skyfield import almanac

from src.model.astronomy import (
    CelestialBody,
    CelestialPosition,
    Observer,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)


class CelestialPositionCalculator:
    """観測地点から見た太陽・月の位置を計算する。"""

    SUN_RADIUS_KM = 695700.0
    MOON_RADIUS_KM = 1737.4

    # 光の伝播時間や内部探索処理を考慮した安全マージン
    EPHEMERIS_SAFETY_MARGIN_DAYS = 1.0

    def __init__(
        self,
        repository: EphemerisRepository,
    ) -> None:

        if not repository.is_loaded:
            raise RuntimeError(
                "Ephemeris repository is not loaded."
            )

        self.repository = repository
        self._time_cache = local()

    def _skyfield_times(self, timescale, utc_datetimes):
        # Skyfield computes rotation matrices lazily. Keep one instant per
        # thread, without retaining large time series or observer data.
        if len(utc_datetimes) != 1:
            return timescale.from_datetimes(utc_datetimes)

        instant = utc_datetimes[0]
        cached = getattr(self._time_cache, "entry", None)
        if cached is not None and cached[0] is timescale and cached[1] == instant:
            return cached[2]

        times = timescale.from_datetimes(utc_datetimes)
        self._time_cache.entry = (timescale, instant, times)
        return times

    @staticmethod
    def _validate_observer(
        observer: Observer,
    ) -> None:

        values = (
            observer.latitude,
            observer.longitude,
            observer.ellipsoid_height_m,
        )

        if not all(math.isfinite(v) for v in values):
            raise ValueError(
                "Observer coordinates must be finite."
            )

        if not -90.0 <= observer.latitude <= 90.0:
            raise ValueError(
                "Latitude must be between -90 and 90."
            )

        if not -180.0 <= observer.longitude <= 180.0:
            raise ValueError(
                "Longitude must be between -180 and 180."
            )

    @staticmethod
    def _normalize_datetime(
        value: datetime,
    ) -> datetime:

        if (
            value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise ValueError(
                "Datetime must include timezone information."
            )

        return value.astimezone(timezone.utc)
    def _validate_coverage(self, times) -> None:
        """安全マージンを考慮した天体暦の有効期間を検証する。"""

        tdb = np.asarray(
            times.tdb,
            dtype=np.float64,
        )

        info = self.repository.info

        if not np.all(np.isfinite(tdb)):
            raise ValueError(
                "Invalid astronomical time."
            )

        safe_start_jd = (
            info.start_jd
            + self.EPHEMERIS_SAFETY_MARGIN_DAYS
        )

        safe_end_jd = (
            info.end_jd
            - self.EPHEMERIS_SAFETY_MARGIN_DAYS
        )

        if safe_start_jd >= safe_end_jd:
            raise RuntimeError(
                "Ephemeris coverage is too short."
            )

        if np.any(
            (tdb < safe_start_jd)
            | (tdb > safe_end_jd)
        ):
            raise ValueError(
                "Datetime is outside safe ephemeris coverage. "
                f"Allowed TDB JD range: "
                f"{safe_start_jd} to {safe_end_jd}."
            )
    def _create_observer(
        self,
        observer: Observer,
    ):

        location = wgs84.latlon(
            latitude_degrees=observer.latitude,
            longitude_degrees=observer.longitude,
            elevation_m=observer.ellipsoid_height_m,
        )

        return (
            self.repository.ephemeris["earth"]
            + location
        )

    @staticmethod
    def _angular_diameter(
        radius_km: float,
        distance_km: np.ndarray,
    ) -> np.ndarray:

        if np.any(distance_km <= radius_km):
            raise ValueError(
                "Invalid distance for angular diameter."
            )

        return np.degrees(
            2.0 * np.arcsin(
                radius_km / distance_km
            )
        )

    def calculate(
        self,
        body: CelestialBody,
        observer: Observer,
        datetime_value: datetime,
    ) -> CelestialPosition:
        """単一時刻の天体位置を計算する。"""

        return self.calculate_many(
            body=body,
            observer=observer,
            datetimes=[datetime_value],
        )[0]

    def calculate_many(
        self,
        body: CelestialBody,
        observer: Observer,
        datetimes: Sequence[datetime],
    ) -> list[CelestialPosition]:
        """複数時刻の天体位置を一括計算する。"""

        if not self.repository.is_loaded:
            raise RuntimeError(
                "Ephemeris repository is not loaded."
            )

        body = CelestialBody(body)

        self._validate_observer(observer)

        utc_datetimes = [
            self._normalize_datetime(value)
            for value in datetimes
        ]

        if not utc_datetimes:
            return []

        ephemeris = self.repository.ephemeris
        timescale = self.repository.timescale

        times = self._skyfield_times(timescale, utc_datetimes)

        self._validate_coverage(times)

        observer_vector = self._create_observer(
            observer
        )

        target = ephemeris[body.value]

        apparent = (
            observer_vector
            .at(times)
            .observe(target)
            .apparent()
        )

        # 大気差補正を適用しない高度角を取得する。
        altitude, azimuth, distance = apparent.altaz()

        altitudes = np.asarray(
            altitude.degrees,
            dtype=np.float64,
        )

        azimuths = np.asarray(
            azimuth.degrees,
            dtype=np.float64,
        ) % 360.0

        distances = np.asarray(
            distance.km,
            dtype=np.float64,
        )

        if body == CelestialBody.SUN:
            radius_km = self.SUN_RADIUS_KM
        else:
            radius_km = self.MOON_RADIUS_KM

        diameters = self._angular_diameter(
            radius_km,
            distances,
        )

        phase_angles = None
        illuminations = None

        if body == CelestialBody.MOON:

            phase_angles = np.asarray(
                almanac.moon_phase(
                    ephemeris,
                    times,
                ).degrees,
                dtype=np.float64,
            ) % 360.0

            illuminations = np.asarray(
                apparent.fraction_illuminated(
                    ephemeris["sun"]
                ) * 100.0,
                dtype=np.float64,
            )

            illuminations = np.clip(
                illuminations,
                0.0,
                100.0,
            )

        results = []

        for index, datetime_utc in enumerate(
            utc_datetimes
        ):

            result = CelestialPosition(
                body=body,
                observer=observer,
                datetime_utc=datetime_utc,

                azimuth_deg=float(
                    azimuths[index]
                ),

                altitude_deg=float(
                    altitudes[index]
                ),

                distance_km=float(
                    distances[index]
                ),

                angular_diameter_deg=float(
                    diameters[index]
                ),

                phase_angle_deg=(
                    float(phase_angles[index])
                    if phase_angles is not None
                    else None
                ),

                illumination_percent=(
                    float(illuminations[index])
                    if illuminations is not None
                    else None
                ),

                refraction_applied=False,
            )

            results.append(result)

        return results


    def calculate_observers(
        self,
        body: CelestialBody,
        observers: Sequence[Observer],
        datetime_value: datetime,
    ) -> list[CelestialPosition]:
        """同一時刻における複数観測地点の天体位置を一括計算する。"""

        if not self.repository.is_loaded:
            raise RuntimeError(
                "Ephemeris repository is not loaded."
            )

        body = CelestialBody(body)

        datetime_utc = self._normalize_datetime(
            datetime_value
        )

        observers = tuple(observers)

        for observer in observers:
            self._validate_observer(observer)

        if not observers:
            return []

        # 一時配列のメモリ使用量を抑制する。
        chunk_size = 1024

        results = []

        for start in range(
            0, len(observers), chunk_size
        ):
            chunk = observers[
                start:start + chunk_size
            ]

            results.extend(
                self._calculate_observer_chunk(
                    body,
                    chunk,
                    datetime_utc,
                )
            )

        return results

    def _calculate_observer_chunk(
        self,
        body: CelestialBody,
        observers: Sequence[Observer],
        datetime_utc: datetime,
    ) -> list[CelestialPosition]:
        """観測地点の部分集合をベクトル化して計算する。"""

        ephemeris = self.repository.ephemeris
        timescale = self.repository.timescale

        count = len(observers)

        latitudes = np.asarray(
            [o.latitude for o in observers],
            dtype=np.float64,
        )

        longitudes = np.asarray(
            [o.longitude for o in observers],
            dtype=np.float64,
        )

        heights = np.asarray(
            [o.ellipsoid_height_m for o in observers],
            dtype=np.float64,
        )

        times = timescale.from_datetimes(
            [datetime_utc] * count
        )

        self._validate_coverage(times)

        location = wgs84.latlon(
            latitude_degrees=latitudes,
            longitude_degrees=longitudes,
            elevation_m=heights,
        )

        observer_vector = (
            ephemeris["earth"] + location
        )

        apparent = (
            observer_vector
            .at(times)
            .observe(ephemeris[body.value])
            .apparent()
        )

        altitude, azimuth, distance = apparent.altaz()

        altitudes = np.asarray(
            altitude.degrees,
            dtype=np.float64,
        )

        azimuths = np.asarray(
            azimuth.degrees,
            dtype=np.float64,
        ) % 360.0

        distances = np.asarray(
            distance.km,
            dtype=np.float64,
        )

        radius_km = (
            self.SUN_RADIUS_KM
            if body == CelestialBody.SUN
            else self.MOON_RADIUS_KM
        )

        diameters = self._angular_diameter(
            radius_km,
            distances,
        )

        phase_angles = None
        illuminations = None

        if body == CelestialBody.MOON:

            phase_angles = np.asarray(
                almanac.moon_phase(
                    ephemeris,
                    times,
                ).degrees,
                dtype=np.float64,
            ) % 360.0

            illuminations = np.clip(
                np.asarray(
                    apparent.fraction_illuminated(
                        ephemeris["sun"]
                    ) * 100.0,
                    dtype=np.float64,
                ),
                0.0,
                100.0,
            )

        return [
            CelestialPosition(
                body=body,
                observer=observer,
                datetime_utc=datetime_utc,
                azimuth_deg=float(azimuths[index]),
                altitude_deg=float(altitudes[index]),
                distance_km=float(distances[index]),
                angular_diameter_deg=float(
                    diameters[index]
                ),
                phase_angle_deg=(
                    float(phase_angles[index])
                    if phase_angles is not None
                    else None
                ),
                illumination_percent=(
                    float(illuminations[index])
                    if illuminations is not None
                    else None
                ),
                refraction_applied=False,
            )
            for index, observer in enumerate(observers)
        ]
