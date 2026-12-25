
import json
import math
import sys
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone

import httpx
import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]

BASE_URL = "http://127.0.0.1:8000"

OUTPUT_PATH = (
    ROOT_DIR
    / "data"
    / "cache"
    / "astronomy"
    / "api_benchmark.json"
)

WARMUP_COUNT = 3
REPEAT_COUNT = 20
TIMEOUT_SECONDS = 60.0

JST = timezone(timedelta(hours=9))

START = datetime(
    2027, 1, 1, 0, 0, tzinfo=JST
)

OBSERVER = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "ellipsoid_height_m": 10.0,
}


def create_cases():

    cases = []

    def add_case(
        name,
        method,
        path,
        payload=None,
        expected_status=200,
        target_p95_ms=None,
        position_count=None,
    ):

        cases.append({
            "name": name,
            "method": method,
            "path": path,
            "payload": payload,
            "expected_status": expected_status,
            "target_p95_ms": target_p95_ms,
            "position_count": position_count,
        })

    add_case(
        "health",
        "GET",
        "/api/health",
        target_p95_ms=20,
    )

    add_case(
        "astronomy_status",
        "GET",
        "/api/astronomy/status",
        target_p95_ms=20,
    )

    for body in ["sun", "moon"]:

        add_case(
            f"{body}_position",
            "POST",
            "/api/astronomy/position",
            {
                "body": body,
                "observer": OBSERVER,
                "datetime_value": START.isoformat(),
            },
            target_p95_ms=50,
            position_count=1,
        )

        for count in [10, 100, 144, 500, 1000]:

            datetimes = [
                (
                    START + timedelta(minutes=i * 10)
                ).isoformat()
                for i in range(count)
            ]

            targets = {
                144: 100,
                1000: 500,
            }

            add_case(
                f"{body}_batch_{count}",
                "POST",
                "/api/astronomy/positions",
                {
                    "body": body,
                    "observer": OBSERVER,
                    "datetimes": datetimes,
                },
                target_p95_ms=targets.get(count),
                position_count=count,
            )

        for days in [1, 7, 30]:

            add_case(
                f"{body}_events_{days}d",
                "POST",
                "/api/astronomy/events",
                {
                    "body": body,
                    "observer": OBSERVER,
                    "start": START.isoformat(),
                    "end": (
                        START + timedelta(days=days)
                    ).isoformat(),
                },
                target_p95_ms=(
                    200 if days == 1 else None
                ),
            )

    for days in [1, 7, 30]:

        add_case(
            f"time_windows_{days}d",
            "POST",
            "/api/astronomy/time-windows",
            {
                "observer": OBSERVER,
                "start": START.isoformat(),
                "end": (
                    START + timedelta(days=days)
                ).isoformat(),
            },
            target_p95_ms=(
                200 if days == 1 else None
            ),
        )

    add_case(
        "daily_summary",
        "POST",
        "/api/astronomy/daily-summary",
        {
            "observer": OBSERVER,
            "local_date": START.date().isoformat(),
            "timezone_name": "Asia/Tokyo",
        },
        target_p95_ms=500,
    )

    add_case(
        "invalid_datetime",
        "POST",
        "/api/astronomy/position",
        {
            "body": "sun",
            "observer": OBSERVER,
            "datetime_value": "2200-01-01T00:00:00Z",
        },
        expected_status=422,
    )

    return cases


def execute_request(client, case):

    started = time.perf_counter()

    if case["method"] == "GET":

        response = client.get(case["path"])

    else:

        response = client.post(
            case["path"],
            json=case["payload"],
        )

    elapsed_ms = (
        time.perf_counter() - started
    ) * 1000

    if response.status_code != case["expected_status"]:

        raise AssertionError(
            f"{case['name']}: "
            f"expected HTTP {case['expected_status']}, "
            f"received HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )

    data = response.json()

    if case["name"] == "health":

        assert data["status"] == "ok"

    elif case["name"] == "astronomy_status":

        assert data["ready"] is True

    elif case["name"] == "invalid_datetime":

        assert (
            "outside safe ephemeris coverage"
            in data["detail"]
        )

    return elapsed_ms, len(response.content)


def benchmark_case(client, case):

    for _ in range(WARMUP_COUNT):

        execute_request(client, case)

    latencies = []
    response_sizes = []

    for _ in range(REPEAT_COUNT):

        elapsed_ms, size = execute_request(
            client,
            case,
        )

        latencies.append(elapsed_ms)
        response_sizes.append(size)

    p50 = float(np.percentile(latencies, 50))
    p95 = float(np.percentile(latencies, 95))

    target = case["target_p95_ms"]

    result = {
        "name": case["name"],
        "method": case["method"],
        "path": case["path"],
        "requests": REPEAT_COUNT,
        "expected_status": case["expected_status"],
        "min_ms": min(latencies),
        "mean_ms": float(np.mean(latencies)),
        "p50_ms": p50,
        "p95_ms": p95,
        "max_ms": max(latencies),
        "response_bytes": int(
            np.median(response_sizes)
        ),
        "target_p95_ms": target,
        "target_met": (
            p95 <= target
            if target is not None
            else None
        ),
        "position_count": case["position_count"],
        "positions_per_second": None,
        "samples_ms": latencies,
    }

    if case["position_count"] is not None:

        result["positions_per_second"] = (
            case["position_count"]
            / (p50 / 1000)
        )

    return result


def print_result(result):

    target_met = result["target_met"]

    if target_met is None:
        target_status = "N/A"
    elif target_met:
        target_status = "MET"
    else:
        target_status = "ABOVE TARGET"

    print(
        f"{result['name']:<24} "
        f"p50={result['p50_ms']:>9.2f}ms "
        f"p95={result['p95_ms']:>9.2f}ms "
        f"max={result['max_ms']:>9.2f}ms "
        f"size={result['response_bytes']:>8}B "
        f"target={target_status}",
        flush=True,
    )


def print_batch_comparison(results):

    lookup = {
        result["name"]: result
        for result in results
    }

    print("\n" + "=" * 80)
    print("BATCH CALCULATION COMPARISON")
    print("=" * 80)

    for body in ["sun", "moon"]:

        single = lookup[f"{body}_position"]

        print(f"\nBody: {body}")

        for count in [10, 100, 144, 500, 1000]:

            batch = lookup[f"{body}_batch_{count}"]

            estimated_sequential_ms = (
                single["p50_ms"] * count
            )

            speedup = (
                estimated_sequential_ms
                / batch["p50_ms"]
            )

            print(
                f"Count={count:>4} | "
                f"Batch p50={batch['p50_ms']:>8.2f}ms | "
                f"Estimated repeated single="
                f"{estimated_sequential_ms:>9.2f}ms | "
                f"Estimated speedup={speedup:>7.2f}x | "
                f"Positions/s="
                f"{batch['positions_per_second']:>9.2f}"
            )


def main():

    cases = create_cases()
    results = []

    print("=" * 80)
    print("PHOTOCYCLE ASTRONOMY API BENCHMARK")
    print("=" * 80)

    print("Base URL:", BASE_URL)
    print("Benchmark cases:", len(cases))
    print("Warmup requests per case:", WARMUP_COUNT)
    print("Measured requests per case:", REPEAT_COUNT)

    started = time.perf_counter()

    with httpx.Client(
        base_url=BASE_URL,
        timeout=TIMEOUT_SECONDS,
        trust_env=False,
    ) as client:

        status = client.get(
            "/api/astronomy/status"
        )

        status.raise_for_status()

        if not status.json().get("ready"):

            raise RuntimeError(
                "Astronomy service is not ready."
            )

        print("\nBenchmark results\n")

        for case in cases:

            result = benchmark_case(
                client,
                case,
            )

            results.append(result)

            print_result(result)

    elapsed = time.perf_counter() - started

    print_batch_comparison(results)

    evaluated = [
        result
        for result in results
        if result["target_met"] is not None
    ]

    met = [
        result
        for result in evaluated
        if result["target_met"]
    ]

    above_target = [
        result["name"]
        for result in evaluated
        if not result["target_met"]
    ]

    report = {
        "status": "success",
        "base_url": BASE_URL,
        "measured_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "warmup_count": WARMUP_COUNT,
        "repeat_count": REPEAT_COUNT,
        "case_count": len(cases),
        "measured_requests": (
            len(cases) * REPEAT_COUNT
        ),
        "warmup_requests": (
            len(cases) * WARMUP_COUNT
        ),
        "elapsed_seconds": elapsed,
        "targets_evaluated": len(evaluated),
        "targets_met": len(met),
        "above_target": above_target,
        "results": results,
    }

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = OUTPUT_PATH.with_suffix(
        ".json.tmp"
    )

    temporary_path.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    temporary_path.replace(OUTPUT_PATH)

    print("\n" + "=" * 80)
    print("FINAL SUMMARY")
    print("=" * 80)

    print("Benchmark cases:", len(cases))

    print(
        "Measured requests:",
        report["measured_requests"],
    )

    print(
        "Warmup requests:",
        report["warmup_requests"],
    )

    print("Unexpected errors: 0")

    print(
        f"Performance targets met: "
        f"{len(met)}/{len(evaluated)}"
    )

    print("Above target:", above_target)

    print(
        f"Total elapsed: {elapsed:.3f}s"
    )

    print("Report saved:", OUTPUT_PATH)
    print("Benchmark completed: PASS")

    return 0


if __name__ == "__main__":

    sys.exit(main())
