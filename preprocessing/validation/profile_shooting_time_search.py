"""撮影時間帯検索の処理時間の内訳を測定する。"""

from collections import defaultdict
from datetime import datetime, timedelta
from functools import wraps
from time import perf_counter
from unittest.mock import patch
from contextlib import ExitStack

from fastapi.testclient import TestClient

from src.main import app
from src.service.shooting_time_service import (
    ShootingTimeService,
)


CANDIDATE_ID = "5b2154e06a7bdcb7119d8514"
LANDMARK_ID = "red_brick_warehouse_1"


def make_timer(original, name, statistics):

    @wraps(original)
    def wrapped(*args, **kwargs):

        started = perf_counter()

        try:
            return original(*args, **kwargs)

        finally:

            elapsed = (
                perf_counter() - started
            ) * 1000.0

            statistics[name]["calls"] += 1
            statistics[name]["total_ms"] += elapsed

    return wrapped


def profile(
    shooting,
    terrain,
    body,
    start,
    include_terrain,
):

    shooting.astronomy.clear_position_cache()
    shooting.clear_visibility_caches()

    service = ShootingTimeService(shooting)

    statistics = defaultdict(
        lambda: {
            "calls": 0,
            "total_ms": 0.0,
        }
    )

    targets = [
        (shooting, "_get_origin"),
        (shooting, "evaluate_times"),
        (shooting, "_evaluate_at_position"),
        (shooting, "_get_grid_azimuth"),
        (shooting, "_get_celestial_visibility"),
        (shooting, "_get_building_visibility"),
        (shooting, "_get_landmark_visibility"),
        (shooting, "_get_composition"),
        (shooting, "_evaluate_pair"),
        (shooting.astronomy, "get_positions"),
        (
            shooting.astronomy.position_calculator,
            "calculate_many",
        ),
    ]

    with ExitStack() as stack:

        for obj, method_name in targets:

            original = getattr(obj, method_name)

            name = (
                f"{type(obj).__name__}.{method_name}"
            )

            stack.enter_context(
                patch.object(
                    obj,
                    method_name,
                    make_timer(
                        original,
                        name,
                        statistics,
                    ),
                )
            )

        started = perf_counter()

        result = service.find_windows(
            candidate_id=CANDIDATE_ID,
            landmark_id=LANDMARK_ID,
            body=body,
            start_datetime=start,
            end_datetime=(
                start + timedelta(minutes=180)
            ),
            step_minutes=1,
            quality="standard",
            include_weather=False,
            include_samples=True,
            terrain_repository=(
                terrain if include_terrain else None
            ),
        )

        elapsed_ms = (
            perf_counter() - started
        ) * 1000.0

    print(
        f"\n=== body={body}, "
        f"terrain={include_terrain} ==="
    )

    print(f"Total: {elapsed_ms:.3f} ms")
    print(
        "Method timings are inclusive; "
        "nested timings overlap."
    )
    print(
        f"Evaluations: {result['evaluation_count']}"
    )
    print(
        f"Matching: {result['matching_sample_count']}"
    )

    for name, values in sorted(
        statistics.items(),
        key=lambda item: item[1]["total_ms"],
        reverse=True,
    ):

        calls = values["calls"]
        total = values["total_ms"]

        print(
            f"{name:60s} "
            f"calls={calls:4d} "
            f"total={total:9.3f}ms "
            f"mean={total / calls:7.3f}ms "
            f"inclusive_share={100 * total / elapsed_ms:6.2f}%"
        )


def main():

    with TestClient(app):

        shooting = app.state.shooting_service
        terrain = app.state.dem_repository

        assert shooting.is_ready
        assert terrain.is_loaded

        sun_start = datetime.fromisoformat(
            "2026-12-29T14:00:00+09:00"
        )

        moon_start = datetime.fromisoformat(
            "2026-12-29T19:00:00+09:00"
        )

        for body, start in [
            ("sun", sun_start),
            ("moon", moon_start),
        ]:

            for include_terrain in [False, True]:

                profile(
                    shooting,
                    terrain,
                    body,
                    start,
                    include_terrain,
                )


if __name__ == "__main__":
    main()
