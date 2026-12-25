from datetime import datetime

from skyfield import almanac

from src.model.astronomy import (
    CelestialBody,
    CelestialEvent,
    CelestialEventType,
    Observer,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)
from src.algorithm.astronomy.position import (
    CelestialPositionCalculator,
)


class CelestialEventCalculator:
    """太陽・月の出没時刻を探索する。"""

    def __init__(
        self,
        repository: EphemerisRepository,
    ) -> None:

        self.repository = repository

        self.position_calculator = (
            CelestialPositionCalculator(repository)
        )

    def find_events(
        self,
        body: CelestialBody,
        observer: Observer,
        start: datetime,
        end: datetime,
    ) -> list[CelestialEvent]:

        if not self.repository.is_loaded:
            raise RuntimeError(
                "Ephemeris repository is not loaded."
            )

        body = CelestialBody(body)

        calculator = self.position_calculator

        calculator._validate_observer(observer)

        start_utc = calculator._normalize_datetime(
            start
        )

        end_utc = calculator._normalize_datetime(
            end
        )

        if start_utc >= end_utc:
            raise ValueError(
                "Start must be earlier than end."
            )

        ephemeris = self.repository.ephemeris
        timescale = self.repository.timescale

        t0 = timescale.from_datetime(start_utc)
        t1 = timescale.from_datetime(end_utc)

        calculator._validate_coverage(t0)
        calculator._validate_coverage(t1)

        observer_vector = calculator._create_observer(
            observer
        )

        target = ephemeris[body.value]

        rise_times, rise_valid = almanac.find_risings(
            observer_vector,
            target,
            t0,
            t1,
        )

        set_times, set_valid = almanac.find_settings(
            observer_vector,
            target,
            t0,
            t1,
        )

        if body == CelestialBody.SUN:

            rise_type = CelestialEventType.SUNRISE
            set_type = CelestialEventType.SUNSET

        else:

            rise_type = CelestialEventType.MOONRISE
            set_type = CelestialEventType.MOONSET

        candidates = []

        for times, valid, event_type in (
            (rise_times, rise_valid, rise_type),
            (set_times, set_valid, set_type),
        ):

            for time, is_valid in zip(times, valid):

                if not is_valid:
                    continue

                datetime_utc = time.utc_datetime()

                if start_utc <= datetime_utc < end_utc:

                    candidates.append(
                        (datetime_utc, event_type)
                    )

        candidates.sort(
            key=lambda item: item[0]
        )

        positions = calculator.calculate_many(
            body=body,
            observer=observer,
            datetimes=[
                item[0]
                for item in candidates
            ],
        )

        return [
            CelestialEvent(
                event_type=event_type,
                datetime_utc=datetime_utc,
                azimuth_deg=position.azimuth_deg,
                altitude_deg=position.altitude_deg,
            )
            for (
                datetime_utc,
                event_type,
            ), position in zip(
                candidates,
                positions,
            )
        ]