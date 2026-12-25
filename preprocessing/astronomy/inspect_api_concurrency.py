
import asyncio
import math
import time
from datetime import datetime, timedelta, timezone
from collections import Counter

import httpx
import numpy as np


BASE_URL = "http://127.0.0.1:8000"

JST = timezone(timedelta(hours=9))

BASE_DATETIME = datetime(
    2027, 1, 1, 0, 0, tzinfo=JST
)

CONCURRENCY_LEVELS = [1, 2, 4, 8, 16]
REPEAT_COUNT = 3
TASKS_PER_GROUP = 10
TIMEOUT_SECONDS = 60.0


def create_tasks():

    tasks = []

    def add_task(name, method, path, payload=None, status=200):

        tasks.append({
            "id": len(tasks),
            "name": name,
            "method": method,
            "path": path,
            "payload": payload,
            "expected_status": status,
        })

    for index in range(TASKS_PER_GROUP):

        observer = {
            "latitude": 35.445 + index * 0.002,
            "longitude": 139.625 + index * 0.002,
            "ellipsoid_height_m": 10.0,
        }

        start = BASE_DATETIME + timedelta(days=index)
        end = start + timedelta(days=1)

        period = {
            "observer": observer,
            "start": start.isoformat(),
            "end": end.isoformat(),
        }

        add_task(
            "health",
            "GET",
            "/api/health",
        )

        add_task(
            "status",
            "GET",
            "/api/astronomy/status",
        )

        add_task(
            "sun_position",
            "POST",
            "/api/astronomy/position",
            {
                "body": "sun",
                "observer": observer,
                "datetime_value": (
                    start + timedelta(hours=12)
                ).isoformat(),
            },
        )

        add_task(
            "moon_position",
            "POST",
            "/api/astronomy/position",
            {
                "body": "moon",
                "observer": observer,
                "datetime_value": (
                    start + timedelta(hours=6)
                ).isoformat(),
            },
        )

        add_task(
            "batch_positions",
            "POST",
            "/api/astronomy/positions",
            {
                "body": "sun",
                "observer": observer,
                "datetimes": [
                    (
                        start + timedelta(minutes=i * 10)
                    ).isoformat()
                    for i in range(144)
                ],
            },
        )

        add_task(
            "sun_events",
            "POST",
            "/api/astronomy/events",
            {
                **period,
                "body": "sun",
            },
        )

        add_task(
            "moon_events",
            "POST",
            "/api/astronomy/events",
            {
                **period,
                "body": "moon",
            },
        )

        add_task(
            "time_windows",
            "POST",
            "/api/astronomy/time-windows",
            period,
        )

        add_task(
            "daily_summary",
            "POST",
            "/api/astronomy/daily-summary",
            {
                "observer": observer,
                "local_date": start.date().isoformat(),
                "timezone_name": "Asia/Tokyo",
            },
        )

        add_task(
            "invalid_datetime",
            "POST",
            "/api/astronomy/position",
            {
                "body": "sun",
                "observer": observer,
                "datetime_value": "2200-01-01T00:00:00Z",
            },
            status=422,
        )

    return tasks


def compare(expected, actual):

    if isinstance(expected, float):

        return (
            isinstance(actual, (int, float))
            and math.isfinite(expected)
            and math.isfinite(actual)
            and math.isclose(
                expected,
                actual,
                rel_tol=1e-12,
                abs_tol=1e-8,
            )
        )

    if isinstance(expected, dict):

        return (
            isinstance(actual, dict)
            and expected.keys() == actual.keys()
            and all(
                compare(expected[key], actual[key])
                for key in expected
            )
        )

    if isinstance(expected, list):

        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(
                compare(a, b)
                for a, b in zip(expected, actual)
            )
        )

    return expected == actual


async def execute_task(client, task):

    started = time.perf_counter()

    if task["method"] == "GET":

        response = await client.get(
            task["path"]
        )

    else:

        response = await client.post(
            task["path"],
            json=task["payload"],
        )

    elapsed = time.perf_counter() - started

    if response.status_code != task["expected_status"]:

        raise AssertionError(
            f"Expected HTTP {task['expected_status']}, "
            f"received HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )

    data = response.json()

    if task["name"] == "health":

        if data.get("status") != "ok":
            raise AssertionError("Health check failed.")

    elif task["name"] == "status":

        if data.get("ready") is not True:
            raise AssertionError("Astronomy is not ready.")

    elif task["name"] == "invalid_datetime":

        if "outside safe ephemeris coverage" not in str(
            data.get("detail")
        ):
            raise AssertionError(
                "Unexpected validation error."
            )

    return {
        "id": task["id"],
        "name": task["name"],
        "status": response.status_code,
        "data": data,
        "elapsed": elapsed,
    }


async def create_baseline(client, tasks):

    started = time.perf_counter()
    baseline = {}

    for task in tasks:

        result = await execute_task(
            client,
            task,
        )

        baseline[task["id"]] = result["data"]

    elapsed = time.perf_counter() - started

    return baseline, elapsed


async def run_concurrent(
    client,
    tasks,
    baseline,
    concurrency,
):

    semaphore = asyncio.Semaphore(concurrency)

    async def guarded_task(task):

        async with semaphore:

            try:

                result = await execute_task(
                    client,
                    task,
                )

                return result, None

            except Exception as exc:

                return None, {
                    "id": task["id"],
                    "name": task["name"],
                    "exception": type(exc).__name__,
                    "message": str(exc),
                }

    started = time.perf_counter()

    outcomes = await asyncio.gather(
        *[
            guarded_task(task)
            for task in tasks
        ]
    )

    elapsed = time.perf_counter() - started

    results = []
    errors = []
    mismatches = []

    for result, error in outcomes:

        if error is not None:

            errors.append(error)
            continue

        results.append(result)

        if not compare(
            baseline[result["id"]],
            result["data"],
        ):

            mismatches.append({
                "id": result["id"],
                "name": result["name"],
            })

    latencies = [
        result["elapsed"] * 1000
        for result in results
    ]

    status_counts = Counter(
        result["status"]
        for result in results
    )

    return {
        "completed": len(results),
        "errors": errors,
        "mismatches": mismatches,
        "elapsed": elapsed,
        "throughput": len(results) / elapsed,
        "p50_ms": (
            float(np.percentile(latencies, 50))
            if latencies else None
        ),
        "p95_ms": (
            float(np.percentile(latencies, 95))
            if latencies else None
        ),
        "max_ms": (
            max(latencies)
            if latencies else None
        ),
        "status_counts": status_counts,
    }


async def main():

    tasks = create_tasks()

    limits = httpx.Limits(
        max_connections=max(CONCURRENCY_LEVELS),
        max_keepalive_connections=max(CONCURRENCY_LEVELS),
    )

    async with httpx.AsyncClient(
        base_url=BASE_URL,
        timeout=TIMEOUT_SECONDS,
        limits=limits,
        trust_env=False,
    ) as client:

        health = await client.get("/api/health")
        health.raise_for_status()

        status = await client.get(
            "/api/astronomy/status"
        )

        status.raise_for_status()

        if not status.json().get("ready"):

            raise RuntimeError(
                "Astronomy service is not ready."
            )

        print("\n" + "=" * 70)
        print("ASTRONOMY API CONCURRENCY")
        print("=" * 70)

        print("Base URL:", BASE_URL)
        print("Tasks per run:", len(tasks))
        print("Concurrency levels:", CONCURRENCY_LEVELS)
        print("Repeats:", REPEAT_COUNT)

        print("\nCreating sequential HTTP baseline...")

        baseline, baseline_elapsed = (
            await create_baseline(
                client,
                tasks,
            )
        )

        print(
            f"Baseline elapsed: "
            f"{baseline_elapsed:.6f}s"
        )

        total_completed = 0
        total_errors = 0
        total_mismatches = 0

        total_status_counts = Counter()

        for concurrency in CONCURRENCY_LEVELS:

            print("\n" + "-" * 70)
            print(f"Concurrency: {concurrency}")
            print("-" * 70)

            elapsed_values = []
            throughput_values = []

            for repeat in range(REPEAT_COUNT):

                result = await run_concurrent(
                    client,
                    tasks,
                    baseline,
                    concurrency,
                )

                error_count = len(result["errors"])
                mismatch_count = len(result["mismatches"])

                total_completed += result["completed"]
                total_errors += error_count
                total_mismatches += mismatch_count

                total_status_counts.update(
                    result["status_counts"]
                )

                elapsed_values.append(
                    result["elapsed"]
                )

                throughput_values.append(
                    result["throughput"]
                )

                print(
                    f"Run {repeat + 1}: "
                    f"completed={result['completed']}, "
                    f"errors={error_count}, "
                    f"mismatches={mismatch_count}, "
                    f"elapsed={result['elapsed']:.6f}s, "
                    f"throughput={result['throughput']:.2f} req/s"
                )

                if result["p50_ms"] is not None:

                    print(
                        f"  Latency: "
                        f"p50={result['p50_ms']:.2f}ms, "
                        f"p95={result['p95_ms']:.2f}ms, "
                        f"max={result['max_ms']:.2f}ms"
                    )

                print(
                    "  HTTP status:",
                    dict(result["status_counts"]),
                )

                for error in result["errors"]:
                    print("ERROR:", error)

                for mismatch in result["mismatches"]:
                    print("MISMATCH:", mismatch)

            median_elapsed = np.median(
                elapsed_values
            )

            print(
                f"Median elapsed: "
                f"{median_elapsed:.6f}s"
            )

            print(
                f"Median throughput: "
                f"{np.median(throughput_values):.2f} req/s"
            )

            print(
                f"Speedup: "
                f"{baseline_elapsed / median_elapsed:.3f}x"
            )

        expected_total = (
            len(tasks)
            * len(CONCURRENCY_LEVELS)
            * REPEAT_COUNT
        )

        expected_rejections = (
            TASKS_PER_GROUP
            * len(CONCURRENCY_LEVELS)
            * REPEAT_COUNT
        )

        passed = (
            total_completed == expected_total
            and total_errors == 0
            and total_mismatches == 0
            and total_status_counts[422] == expected_rejections
            and total_status_counts[200]
            == expected_total - expected_rejections
        )

        print("\n" + "=" * 70)
        print("FINAL SUMMARY")
        print("=" * 70)

        print("Expected requests:", expected_total)
        print("Completed requests:", total_completed)
        print("Unexpected errors:", total_errors)
        print("Result mismatches:", total_mismatches)
        print("HTTP status counts:", dict(total_status_counts))

        print(
            "Overall result:",
            "PASS" if passed else "FAIL",
        )

        return 0 if passed else 1


if __name__ == "__main__":

    raise SystemExit(asyncio.run(main()))
