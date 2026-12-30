"""指定地点における時系列の撮影評価サービス。"""

from datetime import datetime
from time import perf_counter

from src.algorithm.scoring.shooting_windows import (
    build_evaluation_times,
    extract_shooting_windows,
    normalize_datetime,
    validate_min_score,
)

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)

from src.model.astronomy import CelestialBody

from src.service.shooting_search_service import (
    ShootingSearchService,
)


class ShootingTimeService:

    def __init__(
        self,
        shooting_service: ShootingSearchService,
    ):

        self.shooting = shooting_service

    @property
    def is_ready(self) -> bool:

        return self.shooting.is_ready

    def evaluate_samples(
        self,
        candidate_id: str,
        landmark_id: str,
        body: CelestialBody,
        start_datetime: datetime,
        end_datetime: datetime,
        step_minutes: int = 1,
        quality: SamplingQuality = (
            SamplingQuality.STANDARD
        ),
        *,
        include_weather: bool = False,
        terrain_repository=None,
    ):
        """指定期間内の撮影評価を一括実行する。"""

        if not self.is_ready:
            raise RuntimeError(
                "Shooting time service unavailable."
            )

        started = perf_counter()

        body = CelestialBody(body)
        quality = SamplingQuality(quality)

        if not isinstance(include_weather, bool):
            raise ValueError(
                "include_weather must be a boolean."
            )

        times = build_evaluation_times(
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            step_minutes=step_minutes,
        )

        samples = self.shooting.evaluate_times(
            candidate_id=candidate_id,
            landmark_id=landmark_id,
            body=body,
            datetimes=times,
            quality=quality,
            include_weather=include_weather,
            terrain_repository=terrain_repository,
        )

        if len(samples) != len(times):
            raise RuntimeError(
                "Time evaluation sample count mismatch."
            )

        if any(
            sample["datetime_utc"] != timestamp
            for sample, timestamp in zip(samples, times)
        ):
            raise RuntimeError(
                "Time evaluation sample order mismatch."
            )

        return {
            "candidate_id": candidate_id,
            "landmark_id": landmark_id,
            "body": body.value,
            "start_utc": normalize_datetime(
                start_datetime
            ),
            "end_utc": normalize_datetime(
                end_datetime
            ),
            "step_minutes": int(step_minutes),
            "quality": quality.value,
            "evaluation_count": len(samples),
            "include_weather": include_weather,
            "terrain_checked": (
                terrain_repository is not None
            ),
            "weather_available_count": sum(
                sample["score"]["weather_available"]
                for sample in samples
            ),
            "samples": samples,
            "elapsed_ms": (
                perf_counter() - started
            ) * 1000.0,
            "approximate": True,
        }

    def find_windows(
        self,
        candidate_id: str,
        landmark_id: str,
        body: CelestialBody,
        start_datetime: datetime,
        end_datetime: datetime,
        step_minutes: int = 1,
        min_score: float = 0.0,
        quality: SamplingQuality = (
            SamplingQuality.STANDARD
        ),
        *,
        include_weather: bool = False,
        include_samples: bool = False,
        terrain_repository=None,
    ):
        """撮影可能区間と最適撮影時刻を取得する。"""

        started = perf_counter()

        min_score = validate_min_score(min_score)

        if not isinstance(include_samples, bool):
            raise ValueError(
                "include_samples must be a boolean."
            )

        result = self.evaluate_samples(
            candidate_id=candidate_id,
            landmark_id=landmark_id,
            body=body,
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            step_minutes=step_minutes,
            quality=quality,
            include_weather=include_weather,
            terrain_repository=terrain_repository,
        )

        samples = result["samples"]

        windows = extract_shooting_windows(
            samples=samples,
            min_score=min_score,
            step_minutes=step_minutes,
        )

        best_window = (
            max(
                windows,
                key=lambda window: window["best_score"],
            )
            if windows
            else None
        )

        result.update({
            "min_score": min_score,
            "window_count": len(windows),
            "matching_sample_count": sum(
                window["sample_count"]
                for window in windows
            ),
            "windows": windows,
            "best_datetime_utc": (
                best_window["best_datetime_utc"]
                if best_window is not None
                else None
            ),
            "best_score": (
                best_window["best_score"]
                if best_window is not None
                else None
            ),
            "include_samples": include_samples,
            "continuous_visibility_confirmed": False,
            "elapsed_ms": (
                perf_counter() - started
            ) * 1000.0,
        })

        if not include_samples:
            result.pop("samples")

        return result
