from collections.abc import Sequence

from datetime import (
    date,
    datetime,
    time,
    timedelta,
    timezone,
)

from zoneinfo import (
    ZoneInfo,
    ZoneInfoNotFoundError,
)

from src.model.astronomy import (
    CelestialBody,
    CelestialPosition,
    CelestialEvent,
    Observer,
    TimeWindow,
    EphemerisInfo,
    DailyAstronomySummary,
)

from src.repository.ephemeris_repository import (
    EphemerisRepository,
)

from src.algorithm.astronomy.position import (
    CelestialPositionCalculator,
)

from src.algorithm.astronomy.events import (
    CelestialEventCalculator,
)

from src.algorithm.astronomy.time_windows import (
    TimeWindowCalculator,
)


class AstronomyService:
    """天体計算機能を統合して提供する。"""

    MAX_POSITION_BATCH_SIZE = 10_000

    MAX_SEARCH_DURATION = timedelta(days=31)

    DEFAULT_TIMEZONE = "Asia/Tokyo"

    def __init__(
        self,
        repository: EphemerisRepository,
    ) -> None:

        if not repository.is_loaded:
            raise RuntimeError(
                "Ephemeris repository is not loaded."
            )

        self.repository = repository

        self.position_calculator = (
            CelestialPositionCalculator(repository)
        )

        self.event_calculator = (
            CelestialEventCalculator(repository)
        )

        self.time_window_calculator = (
            TimeWindowCalculator(repository)
        )

    @property
    def is_ready(self) -> bool:
        """天体計算機能が利用可能か確認する。"""

        return self.repository.is_loaded

    def _ensure_ready(self) -> None:

        if not self.is_ready:
            raise RuntimeError(
                "Astronomy service is unavailable."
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

    def _validate_period(
        self,
        start: datetime,
        end: datetime,
    ) -> tuple[datetime, datetime]:

        start_utc = self._normalize_datetime(start)
        end_utc = self._normalize_datetime(end)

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

        return start_utc, end_utc

    def get_ephemeris_info(self) -> EphemerisInfo:
        """使用中の天体暦情報を取得する。"""

        self._ensure_ready()

        return self.repository.info

    def get_position(
        self,
        body: CelestialBody,
        observer: Observer,
        datetime_value: datetime,
    ) -> CelestialPosition:
        """指定時刻の天体位置を取得する。"""

        self._ensure_ready()

        return self.position_calculator.calculate(
            body=body,
            observer=observer,
            datetime_value=datetime_value,
        )

    def get_positions(
        self,
        body: CelestialBody,
        observer: Observer,
        datetimes: Sequence[datetime],
    ) -> list[CelestialPosition]:
        """複数時刻の天体位置を一括取得する。"""

        self._ensure_ready()

        if len(datetimes) > self.MAX_POSITION_BATCH_SIZE:
            raise ValueError(
                "Position batch must not exceed "
                "10000 timestamps."
            )

        return self.position_calculator.calculate_many(
            body=body,
            observer=observer,
            datetimes=datetimes,
        )

    def get_events(
        self,
        body: CelestialBody,
        observer: Observer,
        start: datetime,
        end: datetime,
    ) -> list[CelestialEvent]:
        """指定期間内の天体イベントを取得する。"""

        self._ensure_ready()

        start_utc, end_utc = self._validate_period(
            start,
            end,
        )

        return self.event_calculator.find_events(
            body=body,
            observer=observer,
            start=start_utc,
            end=end_utc,
        )

    def get_time_windows(
        self,
        observer: Observer,
        start: datetime,
        end: datetime,
    ) -> list[TimeWindow]:
        """指定期間内の撮影時間帯を取得する。"""

        self._ensure_ready()

        start_utc, end_utc = self._validate_period(
            start,
            end,
        )

        return self.time_window_calculator.find_windows(
            observer=observer,
            start=start_utc,
            end=end_utc,
        )

    def get_daily_summary(
        self,
        observer: Observer,
        local_date: date,
        timezone_name: str = DEFAULT_TIMEZONE,
    ) -> DailyAstronomySummary:
        """指定日の天体イベントと撮影時間帯を取得する。"""

        self._ensure_ready()

        try:

            local_timezone = ZoneInfo(timezone_name)

        except (
            ZoneInfoNotFoundError,
            ValueError,
        ) as error:

            raise ValueError(
                f"Invalid timezone: {timezone_name}"
            ) from error

        start_local = datetime.combine(
            local_date,
            time.min,
            tzinfo=local_timezone,
        )

        end_local = datetime.combine(
            local_date + timedelta(days=1),
            time.min,
            tzinfo=local_timezone,
        )

        start_utc, end_utc = self._validate_period(
            start_local,
            end_local,
        )

        sun_events = self.get_events(
            body=CelestialBody.SUN,
            observer=observer,
            start=start_utc,
            end=end_utc,
        )

        moon_events = self.get_events(
            body=CelestialBody.MOON,
            observer=observer,
            start=start_utc,
            end=end_utc,
        )

        time_windows = self.get_time_windows(
            observer=observer,
            start=start_utc,
            end=end_utc,
        )

        return DailyAstronomySummary(
            observer=observer,
            local_date=local_date,
            timezone_name=timezone_name,
            start_utc=start_utc,
            end_utc=end_utc,
            sun_events=tuple(sun_events),
            moon_events=tuple(moon_events),
            time_windows=tuple(time_windows),
            terrain_checked=False,
            buildings_checked=False,
            weather_checked=False,
        )