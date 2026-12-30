"""月の撮影可能区間について逐次計算とバッチ計算を比較する。"""

import json

from datetime import datetime, timedelta
from pathlib import Path
from time import perf_counter
from statistics import mean

from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.scoring.shooting_windows import (
    build_evaluation_times,
    extract_shooting_windows,
)

from src.model.astronomy import CelestialBody

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)

from src.service.shooting_time_service import (
    ShootingTimeService,
)

from benchmark_shooting_time_search import (
    clear_caches,
    remove_timings,
)

from validate_shooting_time_api import (
    assert_equivalent,
)


OUTPUT_DIR = Path(
    "data/cache/performance/time_search/moon_positive"
)

CASE_PATH = OUTPUT_DIR / "case.json"

REPEAT = 3


def evaluate_sequential(shooting, parameters):

    times = build_evaluation_times(
        start_datetime=parameters["start_datetime"],
        end_datetime=parameters["end_datetime"],
        step_minutes=parameters["step_minutes"],
    )

    samples = [
        shooting.evaluate(
            candidate_id=parameters["candidate_id"],
            landmark_id=parameters["landmark_id"],
            body=parameters["body"],
            datetime_value=timestamp,
            quality=parameters["quality"],
            include_weather=False,
            include_framing=False,
            terrain_repository=(
                parameters["terrain_repository"]
            ),
        )
        for timestamp in times
    ]

    windows = extract_shooting_windows(
        samples=samples,
        min_score=parameters["min_score"],
        step_minutes=parameters["step_minutes"],
    )

    best = max(
        windows,
        key=lambda window: window["best_score"],
        default=None,
    )

    return {
        "samples": samples,
        "windows": windows,
        "evaluation_count": len(samples),
        "window_count": len(windows),
        "matching_sample_count": sum(
            window["sample_count"]
            for window in windows
        ),
        "best_score": (
            best["best_score"]
            if best is not None
            else None
        ),
        "best_datetime_utc": (
            best["best_datetime_utc"]
            if best is not None
            else None
        ),
    }


def evaluate_batch(service, parameters):

    result = service.find_windows(
        **parameters
    )

    return {
        key: result[key]
        for key in (
            "samples",
            "windows",
            "evaluation_count",
            "window_count",
            "matching_sample_count",
            "best_score",
            "best_datetime_utc",
        )
    }


def measure(
    label,
    shooting,
    evaluate,
    parameters,
):

    clear_caches(shooting)

    times = []
    expected = None

    for index in range(REPEAT):

        started = perf_counter()

        result = evaluate(parameters)

        elapsed = (
            perf_counter() - started
        ) * 1000.0

        times.append(elapsed)

        actual = jsonable_encoder(
            remove_timings(result)
        )

        if expected is None:

            expected = actual

        else:

            assert_equivalent(
                expected,
                actual,
                f"{label}-repeat",
            )

        print(
            f"{label} "
            f"run={index + 1} "
            f"elapsed={elapsed:.3f}ms "
            f"windows={actual['window_count']} "
            f"matching={actual['matching_sample_count']} "
            f"best={actual['best_score']}",
            flush=True,
        )

    return {
        "scenario_id": label,
        "cold_ms": times[0],
        "warm_mean_ms": mean(times[1:]),
        "times_ms": times,
        "response": expected,
    }


def main():

    case = json.loads(
        CASE_PATH.read_text(encoding="utf-8")
    )

    payload = case["payload"]

    parameters = {
        "candidate_id": payload["candidate_id"],
        "landmark_id": payload["landmark_id"],
        "body": CelestialBody.MOON,
        "start_datetime": datetime.fromisoformat(
            payload["start_datetime"]
        ),
        "end_datetime": datetime.fromisoformat(
            payload["end_datetime"]
        ),
        "step_minutes": payload["step_minutes"],
        "min_score": payload["min_score"],
        "quality": SamplingQuality(
            payload["quality"]
        ),
        "include_weather": False,
        "include_samples": True,
    }

    reports = []

    with TestClient(app):

        shooting = app.state.shooting_service
        terrain = app.state.dem_repository

        assert shooting.is_ready
        assert terrain.is_loaded

        service = ShootingTimeService(shooting)

        for use_terrain in (False, True):

            current = dict(
                parameters,
                terrain_repository=(
                    terrain if use_terrain else None
                ),
            )

            sequential_id = (
                "M03" if use_terrain else "M01"
            )

            batch_id = (
                "M04" if use_terrain else "M02"
            )

            sequential = measure(
                sequential_id,
                shooting,
                lambda params: evaluate_sequential(
                    shooting,
                    params,
                ),
                current,
            )

            batched = measure(
                batch_id,
                shooting,
                lambda params: evaluate_batch(
                    service,
                    params,
                ),
                current,
            )

            stats = assert_equivalent(
                sequential["response"],
                batched["response"],
                f"{sequential_id}-{batch_id}",
            )

            assert (
                batched["response"]["evaluation_count"]
                == 180
            )

            if not use_terrain:

                assert (
                    batched["response"][
                        "matching_sample_count"
                    ]
                    == case["matching_sample_count"]
                )

                assert (
                    batched["response"]["best_score"]
                    == case["best_score"]
                )

                assert (
                    batched["response"]["window_count"]
                    == case["window_count"]
                )

                assert datetime.fromisoformat(
                    batched["response"]["best_datetime_utc"]
                ) == datetime.fromisoformat(
                    case["best_datetime_utc"]
                )

            print(
                f"\n{sequential_id}-{batch_id}: PASS"
            )

            print("Terrain:", use_terrain)
            print("Comparison:", stats)

            print(
                "Cold speedup:",
                round(
                    sequential["cold_ms"]
                    / batched["cold_ms"],
                    2,
                ),
            )

            print(
                "Windows:",
                json.dumps(
                    batched["response"]["windows"],
                    ensure_ascii=False,
                    indent=2,
                ),
            )

            reports.append({
                "include_terrain": use_terrain,
                "comparison": stats,
                "sequential": sequential,
                "batched": batched,
            })

    output = OUTPUT_DIR / "results.json"

    output.write_text(
        json.dumps(
            reports,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"\nSaved: {output}")
    print("All moon consistency checks passed.")


if __name__ == "__main__":
    main()
