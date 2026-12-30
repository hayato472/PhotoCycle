"""実データを利用した撮影時間帯検索APIの統合検証。"""

import json

from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from time import perf_counter

from fastapi.testclient import TestClient

from src.main import app

from benchmark_shooting_time_search import (
    CANDIDATE_ID,
    LANDMARK_ID,
    SUN_START,
    SCENARIOS,
    remove_timings,
    clear_caches,
)

from compare_shooting_time_results import compare


URL = "/api/shooting/windows"

OUTPUT_DIR = Path(
    "data/cache/performance/time_search/api"
)

BASELINE_PATH = Path(
    "data/cache/performance/time_search/"
    "baseline/results.json"
)


def make_payload(
    body="sun",
    start=SUN_START,
    minutes=180,
    include_terrain=False,
    **overrides,
):

    payload = {
        "candidate_id": CANDIDATE_ID,
        "landmark_id": LANDMARK_ID,
        "body": body,
        "start_datetime": start.isoformat(),
        "end_datetime": (
            start + timedelta(minutes=minutes)
        ).isoformat(),
        "step_minutes": 1,
        "min_score": 0.0,
        "quality": "standard",
        "include_terrain": include_terrain,
        "include_weather": False,
        "include_samples": True,
    }

    payload.update(overrides)

    return payload


def normalize_json(value):

    if isinstance(value, dict):

        return {
            key: normalize_json(item)
            for key, item in value.items()
        }

    if isinstance(value, list):

        return [
            normalize_json(item)
            for item in value
        ]

    if isinstance(value, str):

        try:

            timestamp = datetime.fromisoformat(value)

            if timestamp.tzinfo is not None:
                return timestamp.isoformat()

        except ValueError:
            pass

    return value


def assert_equivalent(expected, actual, label):

    stats = {
        "exact_count": 0,
        "float_count": 0,
        "max_float_error": 0.0,
    }

    errors = []

    compare(
        normalize_json(remove_timings(expected)),
        normalize_json(remove_timings(actual)),
        label,
        stats,
        errors,
    )

    if errors:

        for error in errors[:20]:
            print(error)

        raise AssertionError(
            f"{label}: {len(errors)} differences"
        )

    return stats


def post(client, payload, expected_status=200):

    started = perf_counter()

    response = client.post(
        URL,
        json=payload,
    )

    elapsed_ms = (
        perf_counter() - started
    ) * 1000.0

    assert response.status_code == expected_status, (
        response.status_code,
        response.text[:1000],
    )

    return response.json(), elapsed_ms


def validate_scenarios(client, shooting, baseline):

    reports = []

    for scenario in SCENARIOS:

        scenario_id, body, start, minutes, terrain = (
            scenario
        )

        payload = make_payload(
            body=body,
            start=start,
            minutes=minutes,
            include_terrain=terrain,
        )

        expected = baseline[scenario_id]["response"]

        clear_caches(shooting)

        times = []

        for index in range(5):

            actual, elapsed = post(client, payload)

            times.append(elapsed)

            stats = assert_equivalent(
                expected,
                actual,
                scenario_id,
            )

            print(
                f"{scenario_id} "
                f"run={index + 1} "
                f"HTTP={elapsed:.3f}ms "
                f"windows={actual['window_count']} "
                f"matching={actual['matching_sample_count']} "
                f"PASS",
                flush=True,
            )

        reports.append({
            "scenario_id": scenario_id,
            "cold_http_ms": times[0],
            "warm_mean_http_ms": mean(times[1:]),
            "times_ms": times,
            "comparison": stats,
            "response": actual,
        })

    return reports


def validate_boundaries(client):

    valid_cases = [
        ("single_sample", make_payload(minutes=1), 1),
        ("maximum_samples", make_payload(minutes=300), 300),
        (
            "maximum_period",
            make_payload(minutes=1440, step_minutes=60),
            24,
        ),
        (
            "end_exclusive",
            make_payload(minutes=11, step_minutes=5),
            3,
        ),
    ]

    for label, payload, expected_count in valid_cases:

        result, _ = post(client, payload)

        assert result["evaluation_count"] == expected_count
        assert len(result["samples"]) == expected_count

        print(f"{label}: PASS")

    invalid_cases = [
        ("zero_period", make_payload(minutes=0)),
        ("negative_period", make_payload(minutes=-1)),
        ("excessive_samples", make_payload(minutes=301)),
        (
            "excessive_period",
            make_payload(minutes=1441, step_minutes=60),
        ),
        (
            "unknown_candidate",
            make_payload(candidate_id="unknown-candidate"),
        ),
        (
            "unknown_landmark",
            make_payload(landmark_id="unknown-landmark"),
        ),
    ]

    for label, payload in invalid_cases:

        post(client, payload, expected_status=422)

        print(f"{label}: PASS")


def validate_response_options(client):

    payload = make_payload(minutes=60)

    full, _ = post(client, payload)

    compact, _ = post(
        client,
        dict(payload, include_samples=False),
    )

    assert "samples" not in compact
    assert compact["include_samples"] is False

    expected = dict(full)
    expected.pop("samples")
    expected["include_samples"] = False

    assert_equivalent(
        expected,
        compact,
        "compact_response",
    )

    print("compact_response: PASS")

    result, _ = post(
        client,
        dict(payload, min_score=100.0),
    )

    assert result["window_count"] == 0
    assert result["matching_sample_count"] == 0
    assert result["windows"] == []
    assert result["best_score"] is None
    assert result["best_datetime_utc"] is None

    print("no_matching_windows: PASS")


def validate_partial_cache(client, shooting):

    clear_caches(shooting)

    first = make_payload(minutes=60)

    overlapping = make_payload(
        start=SUN_START + timedelta(minutes=30),
        minutes=60,
    )

    post(client, first)

    partial, partial_ms = post(
        client,
        overlapping,
    )

    clear_caches(shooting)

    cold, cold_ms = post(
        client,
        overlapping,
    )

    assert_equivalent(
        cold,
        partial,
        "partial_cache",
    )

    print(
        f"partial_cache: PASS "
        f"partial={partial_ms:.3f}ms "
        f"cold={cold_ms:.3f}ms"
    )


def validate_timezone(client):

    payload = make_payload(minutes=60)

    local, _ = post(client, payload)

    utc_payload = dict(payload)

    for key in ("start_datetime", "end_datetime"):

        utc_payload[key] = (
            datetime.fromisoformat(payload[key])
            .astimezone(
                __import__("datetime").timezone.utc
            )
            .isoformat()
        )

    utc, _ = post(client, utc_payload)

    assert_equivalent(
        local,
        utc,
        "timezone_equivalence",
    )

    print("timezone_equivalence: PASS")


def main():

    baseline = {
        report["scenario_id"]: report
        for report in json.loads(
            BASELINE_PATH.read_text(encoding="utf-8")
        )
    }

    with TestClient(app) as client:

        shooting = app.state.shooting_service

        assert shooting.is_ready
        assert app.state.dem_repository.is_loaded

        reports = validate_scenarios(
            client,
            shooting,
            baseline,
        )

        validate_boundaries(client)
        validate_response_options(client)
        validate_partial_cache(client, shooting)
        validate_timezone(client)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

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

    print("\n=== HTTP performance summary ===")

    for report in reports:

        print(
            f"{report['scenario_id']} "
            f"cold={report['cold_http_ms']:.3f}ms "
            f"warm={report['warm_mean_http_ms']:.3f}ms"
        )

    print(f"\nSaved: {output}")
    print("All API integration checks passed.")


if __name__ == "__main__":
    main()
