"""撮影可能時間帯検索の性能と評価結果を測定する。"""

import argparse
import json

from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

from src.main import app

from src.service.shooting_time_service import (
    ShootingTimeService,
)


CANDIDATE_ID = "5b2154e06a7bdcb7119d8514"
LANDMARK_ID = "red_brick_warehouse_1"

SUN_START = datetime.fromisoformat(
    "2026-12-29T14:00:00+09:00"
)

MOON_START = datetime.fromisoformat(
    "2026-12-29T19:00:00+09:00"
)

SCENARIOS = [
    ("T01", "sun", SUN_START, 60, False),
    ("T02", "sun", SUN_START, 180, False),
    ("T03", "sun", SUN_START, 300, False),
    ("T04", "sun", SUN_START, 180, True),
    ("T05", "moon", MOON_START, 180, False),
    ("T06", "moon", MOON_START, 180, True),
]



class SequentialShootingAdapter:
    """検証専用の逐次評価アダプター。"""

    def __init__(self, shooting):
        self.shooting = shooting

    @property
    def is_ready(self):
        return self.shooting.is_ready

    def evaluate_times(
        self,
        candidate_id,
        landmark_id,
        body,
        datetimes,
        quality,
        *,
        include_weather=False,
        terrain_repository=None,
    ):

        return [
            self.shooting.evaluate(
                candidate_id=candidate_id,
                landmark_id=landmark_id,
                body=body,
                datetime_value=timestamp,
                quality=quality,
                include_weather=include_weather,
                include_framing=False,
                terrain_repository=terrain_repository,
            )
            for timestamp in datetimes
        ]


def remove_timings(value):

    if isinstance(value, dict):

        return {
            key: remove_timings(item)
            for key, item in value.items()
            if not key.endswith("elapsed_ms")
        }

    if isinstance(value, list):

        return [
            remove_timings(item)
            for item in value
        ]

    return value


def clear_caches(shooting):

    shooting.astronomy.clear_position_cache()
    shooting.clear_visibility_caches()


def benchmark(
    service,
    shooting,
    terrain,
    scenario,
    repeat,
):

    scenario_id, body, start, minutes, use_terrain = (
        scenario
    )

    parameters = {
        "candidate_id": CANDIDATE_ID,
        "landmark_id": LANDMARK_ID,
        "body": body,
        "start_datetime": start,
        "end_datetime": (
            start + timedelta(minutes=minutes)
        ),
        "step_minutes": 1,
        "min_score": 0.0,
        "quality": "standard",
        "include_weather": False,
        "include_samples": True,
        "terrain_repository": (
            terrain if use_terrain else None
        ),
    }

    clear_caches(shooting)

    times = []
    expected = None

    for index in range(repeat):

        started = perf_counter()

        result = service.find_windows(
            **parameters
        )

        elapsed_ms = (
            perf_counter() - started
        ) * 1000.0

        times.append(elapsed_ms)

        assert result["evaluation_count"] == minutes
        assert len(result["samples"]) == minutes
        assert result["terrain_checked"] == use_terrain
        assert result["weather_available_count"] == 0

        actual = jsonable_encoder(
            remove_timings(result)
        )

        if expected is None:
            expected = actual
        else:
            assert actual == expected, (
                f"{scenario_id}: inconsistent result"
            )

        print(
            f"{scenario_id} "
            f"run={index + 1} "
            f"elapsed={elapsed_ms:.3f}ms "
            f"windows={result['window_count']} "
            f"matching={result['matching_sample_count']} "
            f"best_score={result['best_score']}",
            flush=True,
        )

    warm_times = times[1:]

    return {
        "scenario_id": scenario_id,
        "body": body,
        "include_terrain": use_terrain,
        "evaluation_count": minutes,
        "cold_ms": times[0],
        "warm_mean_ms": mean(warm_times),
        "warm_median_ms": median(warm_times),
        "warm_max_ms": max(warm_times),
        "times_ms": times,
        "response": expected,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--repeat",
        type=int,
        default=5,
    )

    parser.add_argument(
        "--mode",
        choices=["sequential", "batch"],
        default="batch",
    )

    args = parser.parse_args()

    if args.repeat < 2:
        parser.error("--repeat must be at least 2")

    reports = []

    with TestClient(app):

        shooting = app.state.shooting_service
        terrain = app.state.dem_repository

        assert shooting.is_ready
        assert terrain.is_loaded

        assert shooting.candidates.get_candidate(
            CANDIDATE_ID
        ) is not None

        assert shooting.landmarks.get_landmark(
            LANDMARK_ID
        ) is not None

        evaluation_service = (
            SequentialShootingAdapter(shooting)
            if args.mode == "sequential"
            else shooting
        )

        service = ShootingTimeService(
            evaluation_service
        )

        print(f"Evaluation mode: {args.mode}")

        for scenario in SCENARIOS:

            reports.append(
                benchmark(
                    service,
                    shooting,
                    terrain,
                    scenario,
                    args.repeat,
                )
            )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    args.output.write_text(
        json.dumps(
            reports,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("\n=== Summary ===")

    for report in reports:

        print(
            f"{report['scenario_id']} "
            f"cold={report['cold_ms']:.3f}ms "
            f"warm_mean={report['warm_mean_ms']:.3f}ms "
            f"warm_max={report['warm_max_ms']:.3f}ms"
        )

    print(f"\nSaved: {args.output}")


if __name__ == "__main__":
    main()
