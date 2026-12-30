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
from threading import RLock

from src.utils.bounded_cache import BoundedLRUCache

class AstronomyService:
    """天体計算機能を統合して提供する。"""

    MAX_POSITION_BATCH_SIZE = 10_000

    MAX_SEARCH_DURATION = timedelta(days=31)

    DEFAULT_TIMEZONE = "Asia/Tokyo"
    MAX_OBSERVER_BATCH_SIZE = 10_000
    POSITION_CACHE_SIZE = 16_384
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
        self._position_cache = BoundedLRUCache(
            self.POSITION_CACHE_SIZE
        )

        self._position_cache_lock = RLock()

        self._position_cache_generation = None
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

        body = CelestialBody(body)

        # キャッシュヒット時にも入力検証を行う。
        self.position_calculator._validate_observer(
            observer
        )

        instant = self._normalize_datetime(
            datetime_value
        )

        key = (
            "scalar",
            body,
            observer,
            instant,
        )

        with self._position_cache_lock:

            self._sync_position_cache()

            found, position = self._position_cache.get(
                key
            )

            if found:
                return position

            position = self.position_calculator.calculate(
                body=body,
                observer=observer,
                datetime_value=instant,
            )

            self._position_cache.put(
                key,
                position,
            )

            return position

    def get_positions(
        self,
        body: CelestialBody,
        observer: Observer,
        datetimes: Sequence[datetime],
    ) -> list[CelestialPosition]:
        """複数時刻の天体位置をキャッシュ付きで一括取得する。"""

        self._ensure_ready()

        datetimes = tuple(datetimes)

        if len(datetimes) > self.MAX_POSITION_BATCH_SIZE:
            raise ValueError(
                "Position batch must not exceed "
                "10000 timestamps."
            )

        body = CelestialBody(body)

        self.position_calculator._validate_observer(
            observer
        )

        instants = [
            self._normalize_datetime(value)
            for value in datetimes
        ]

        if not instants:
            return self.position_calculator.calculate_many(
                body=body,
                observer=observer,
                datetimes=instants,
            )

        keys = [
            ("time_batch", body, observer, instant)
            for instant in instants
        ]

        with self._position_cache_lock:

            self._sync_position_cache()

            resolved = {}
            missing = {}

            for key, instant in zip(keys, instants):

                if key in resolved or key in missing:
                    continue

                found, position = (
                    self._position_cache.get(key)
                )

                if found:
                    resolved[key] = position

                else:
                    missing[key] = instant

            if missing:

                calculated = (
                    self.position_calculator.calculate_many(
                        body=body,
                        observer=observer,
                        datetimes=list(missing.values()),
                    )
                )

                if len(calculated) != len(missing):
                    raise RuntimeError(
                        "Time batch result count mismatch."
                    )

                for key, position in zip(
                    missing,
                    calculated,
                ):

                    self._position_cache.put(
                        key,
                        position,
                    )

                    resolved[key] = position

            return [
                resolved[key]
                for key in keys
            ]

    def get_observer_positions(
        self,
        body: CelestialBody,
        observers: Sequence[Observer],
        datetime_value: datetime,
    ) -> list[CelestialPosition]:
        """同一時刻の複数観測地点の天体位置を取得する。"""

        self._ensure_ready()

        observers = tuple(observers)

        if len(observers) > self.MAX_OBSERVER_BATCH_SIZE:
            raise ValueError(
                "Observer batch must not exceed "
                "10000 observers."
            )

        body = CelestialBody(body)

        instant = self._normalize_datetime(
            datetime_value
        )

        # キャッシュ参照前に全観測地点を検証する。
        for observer in observers:

            self.position_calculator._validate_observer(
                observer
            )

        if not observers:
            return self.position_calculator.calculate_observers(
                body=body,
                observers=observers,
                datetime_value=instant,
            )

        keys = [
            ("batch", body, observer, instant)
            for observer in observers
        ]

        with self._position_cache_lock:

            self._sync_position_cache()

            resolved = {}
            missing = {}

            for key, observer in zip(keys, observers):

                if key in resolved or key in missing:
                    continue

                found, position = (
                    self._position_cache.get(key)
                )

                if found:
                    resolved[key] = position

                else:
                    missing[key] = observer

            if missing:

                calculated = (
                    self.position_calculator.calculate_observers(
                        body=body,
                        observers=list(missing.values()),
                        datetime_value=instant,
                    )
                )

                if len(calculated) != len(missing):
                    raise RuntimeError(
                        "Observer batch result count mismatch."
                    )

                for key, position in zip(
                    missing,
                    calculated,
                ):

                    self._position_cache.put(
                        key,
                        position,
                    )

                    resolved[key] = position

            return [
                resolved[key]
                for key in keys
            ]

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
    def _sync_position_cache(self):
        """天体暦の読み込み世代が変わった場合にキャッシュを破棄する。"""

        self._ensure_ready()

        generation = (
            self.repository.ephemeris,
            self.repository.timescale,
        )

        previous = self._position_cache_generation

        if (
            previous is None
            or previous[0] is not generation[0]
            or previous[1] is not generation[1]
        ):
            self._position_cache.clear()

            self._position_cache_generation = generation

    def clear_position_cache(self):
        """天体位置キャッシュを明示的に破棄する。"""

        with self._position_cache_lock:

            self._position_cache.clear(
                reset_statistics=True
            )

            self._position_cache_generation = None

    def position_cache_info(self):
        """天体位置キャッシュの利用状況を取得する。"""

        with self._position_cache_lock:

            return self._position_cache.info()
