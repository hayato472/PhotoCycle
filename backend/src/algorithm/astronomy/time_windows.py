from datetime import datetime, timedelta

import numpy as np

from skyfield import almanac

from src.model.astronomy import (
    Observer,
    TimeWindow,
    TimeWindowType,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)
from src.algorithm.astronomy.position import (
    CelestialPositionCalculator,
)


class TimeWindowCalculator:
    """太陽高度から撮影に適した時間帯を探索する。"""

    BLUE_HOUR_MIN = -6.0
    BLUE_HOUR_MAX = -4.0

    GOLDEN_HOUR_MIN = -4.0
    GOLDEN_HOUR_MAX = 6.0

    SEARCH_STEP_DAYS = 1.0 / 1440.0

    MAX_SEARCH_DURATION = timedelta(days=31)

    STATE_TO_WINDOW = {
        1: TimeWindowType.BLUE_HOUR,
        2: TimeWindowType.GOLDEN_HOUR,
    }

    def __init__(
        self,
        repository: EphemerisRepository,
    ) -> None:

        self.repository = repository

        self.position_calculator = (
            CelestialPositionCalculator(repository)
        )

    @classmethod
    def _classify_altitudes(
        cls,
        altitudes,
    ) -> np.ndarray:
        """太陽高度を4種類の状態に分類する。"""

        altitudes = np.asarray(
            altitudes,
            dtype=np.float64,
        )

        thresholds = [
            cls.BLUE_HOUR_MIN,
            cls.GOLDEN_HOUR_MIN,
            cls.GOLDEN_HOUR_MAX,
        ]

        return np.searchsorted(
            thresholds,
            altitudes,
            side="right",
        ).astype(np.int8)

    def find_windows(
        self,
        observer: Observer,
        start: datetime,
        end: datetime,
    ) -> list[TimeWindow]:
        """指定期間内の撮影時間帯を取得する。"""

        if not self.repository.is_loaded:
            raise RuntimeError(
                "Ephemeris repository is not loaded."
            )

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

        if (
            end_utc - start_utc
            > self.MAX_SEARCH_DURATION
        ):
            raise ValueError(
                "Search period must not exceed 31 days."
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

        sun = ephemeris["sun"]

        def solar_state(times):

            apparent = (
                observer_vector
                .at(times)
                .observe(sun)
                .apparent()
            )

            altitude, _, _ = apparent.altaz()

            return self._classify_altitudes(
                altitude.degrees
            )

        solar_state.step_days = self.SEARCH_STEP_DAYS

        transition_times, transition_states = (
            almanac.find_discrete(
                t0,
                t1,
                solar_state,
            )
        )

        current_state = int(
            solar_state(t0)
        )

        current_start = start_utc

        windows: list[TimeWindow] = []

        def append_window(
            state: int,
            window_start: datetime,
            window_end: datetime,
        ) -> None:

            window_type = self.STATE_TO_WINDOW.get(
                state
            )

            if window_type is None:
                return

            if window_start >= window_end:
                return

            windows.append(
                TimeWindow(
                    window_type=window_type,
                    start_utc=window_start,
                    end_utc=window_end,
                )
            )

        for time, new_state in zip(
            transition_times,
            transition_states,
        ):

            transition_utc = time.utc_datetime()

            if transition_utc < start_utc:
                continue

            if transition_utc >= end_utc:
                break

            new_state = int(new_state)

            if new_state == current_state:
                continue

            append_window(
                current_state,
                current_start,
                transition_utc,
            )

            current_state = new_state
            current_start = transition_utc

        append_window(
            current_state,
            current_start,
            end_utc,
        )

        return windows