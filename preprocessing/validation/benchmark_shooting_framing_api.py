"""Benchmark shooting search and framing API performance."""

import argparse
import json
import platform
import statistics

from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from src.main import app


BASE_REQUEST = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "radius_m": 2000.0,
    "body": "sun",
    "datetime_value": "2026-12-29T16:00:00+09:00",
    "quality": "standard",
    "limit": 5,
}


def calculate_statistics(values):

    return {
        "first_ms": round(values[0], 3),
        "mean_ms": round(
            statistics.mean(values), 3
        ),
        "median_ms": round(
            statistics.median(values), 3
        ),
        "min_ms": round(min(values), 3),
        "max_ms": round(max(values), 3),
        "stdev_ms": round(
            statistics.stdev(values)
            if len(values) > 1
            else 0.0,
            3,
        ),
    }


def extract_ranking(data):

    return [
        {
            "candidate_id": row["candidate"]["candidate_id"],
            "landmark_id": row["landmark"]["landmark_id"],
            "total_score": row["score"]["total_score"],
        }
        for row in data["results"]
    ]


def request_api(client, endpoint, payload):

    start = perf_counter()

    response = client.post(
        endpoint,
        json=payload,
    )

    response.raise_for_status()

    data = response.json()

    wall_ms = (
        perf_counter() - start
    ) * 1000

    return data, wall_ms


def run_benchmark(
    client,
    case_id,
    name,
    endpoint,
    payload,
    repeat,
    expected_ranking,
    expected_framing_count,
):

    print(
        f"\n[{case_id}] {name}",
        flush=True,
    )

    samples = []

    for index in range(repeat):

        data, wall_ms = request_api(
            client,
            endpoint,
            payload,
        )

        is_search = (
            endpoint == "/api/shooting/search"
        )

        if is_search:

            ranking = extract_ranking(data)

            if ranking != expected_ranking:
                raise RuntimeError(
                    f"{case_id}: Search ranking changed"
                )

            summary = data.get(
                "framing_summary", {}
            )

            attempted = summary.get(
                "attempted_count", 0
            )

            available = summary.get(
                "available_count", 0
            )

            framing_ms = summary.get(
                "elapsed_ms", 0.0
            )

            result_count = data["result_count"]

            framed_rows = [
                row["framing"]
                for row in data["results"]
                if "framing" in row
            ]

            if len(framed_rows) != attempted:
                raise RuntimeError(
                    f"{case_id}: Invalid framing count"
                )

        else:

            framing = data.get("framing")

            attempted = int(framing is not None)

            available = int(
                framing is not None
                and framing["status"] == "available"
            )

            framing_ms = (
                framing.get("elapsed_ms", 0.0)
                if framing is not None
                else 0.0
            )

            result_count = 1

            framed_rows = (
                [framing]
                if framing is not None
                else []
            )

            actual = {
                "candidate_id": data["candidate"]["candidate_id"],
                "landmark_id": data["landmark"]["landmark_id"],
                "total_score": data["score"]["total_score"],
            }

            if actual != expected_ranking[0]:
                raise RuntimeError(
                    f"{case_id}: Evaluation result changed"
                )

        if attempted != expected_framing_count:
            raise RuntimeError(
                f"{case_id}: Unexpected framing count"
            )

        if available != expected_framing_count:
            raise RuntimeError(
                f"{case_id}: Framing unavailable"
            )

        if not all(
            row["framing_verified"]
            for row in framed_rows
        ):
            raise RuntimeError(
                f"{case_id}: Unverified framing"
            )

        sample = {
            "iteration": index + 1,
            "wall_ms": round(wall_ms, 3),
            "server_ms": data.get("elapsed_ms"),
            "framing_ms": framing_ms,
            "result_count": result_count,
            "framing_attempted": attempted,
            "framing_available": available,
        }

        samples.append(sample)

        print(
            f"  {index + 1}/{repeat}"
            f" wall={wall_ms:.2f} ms"
            f" framing={framing_ms:.2f} ms"
            f" available={available}/{attempted}",
            flush=True,
        )

    wall_values = [
        row["wall_ms"]
        for row in samples
    ]

    server_values = [
        row["server_ms"]
        for row in samples
        if row["server_ms"] is not None
    ]

    framing_values = [
        row["framing_ms"]
        for row in samples
    ]

    return {
        "case_id": case_id,
        "name": name,
        "endpoint": endpoint,
        "request": payload,
        "repeat": repeat,
        "wall_time": calculate_statistics(
            wall_values
        ),
        "server_time": (
            calculate_statistics(server_values)
            if server_values
            else None
        ),
        "framing_time": calculate_statistics(
            framing_values
        ),
        "samples": samples,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--repeat",
        type=int,
        default=5,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "/tmp/photocycle-shooting-framing-benchmark.json"
        ),
    )

    parser.add_argument("--include-terrain", action="store_true")
    args = parser.parse_args()
    BASE_REQUEST["include_terrain"] = args.include_terrain

    if args.repeat < 1:
        parser.error("--repeat must be positive")

    report = {
        "benchmark": "shooting_framing_api",
        "generated_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "weather_enabled": False,
            "transport": "FastAPI TestClient",
        },
        "search_conditions": BASE_REQUEST,
        "cases": [],
    }

    startup_start = perf_counter()

    with TestClient(app) as client:

        report["startup_ms"] = round(
            (perf_counter() - startup_start) * 1000,
            3,
        )

        service = client.app.state.shooting_service

        if service is None or not service.is_ready:
            raise RuntimeError(
                "Shooting service unavailable"
            )

        original_weather = service.weather
        service.weather = None

        try:

            print(
                "Startup:"
                f" {report['startup_ms']:.2f} ms",
                flush=True,
            )

            print(
                "\nWarm-up: normal search",
                flush=True,
            )

            baseline, warmup_ms = request_api(
                client,
                "/api/shooting/search",
                BASE_REQUEST,
            )

            if baseline["result_count"] < (3 if args.include_terrain else 5):
                raise RuntimeError(
                    f"Insufficient search results: {baseline['result_count']}"
                )

            ranking = extract_ranking(baseline)

            report["baseline"] = {
                "candidate_count": baseline["candidate_count"],
                "landmark_count": baseline["landmark_count"],
                "eligible_count": baseline["eligible_count"],
                "ranking": ranking,
                "warmup_ms": round(warmup_ms, 3),
            }

            top = ranking[0]

            evaluate_request = {
                "candidate_id": top["candidate_id"],
                "landmark_id": top["landmark_id"],
                "body": BASE_REQUEST["body"],
                "datetime_value": BASE_REQUEST["datetime_value"],
                "quality": BASE_REQUEST["quality"],
                "include_terrain": args.include_terrain,
            }

            print(
                "Warm-up: framed evaluation",
                flush=True,
            )

            warmup, framing_warmup_ms = request_api(
                client,
                "/api/shooting/evaluate",
                evaluate_request | {
                    "include_framing": True,
                },
            )

            if not warmup["framing"]["framing_verified"]:
                raise RuntimeError(
                    "Framing warm-up failed"
                )

            report["framing_warmup_ms"] = round(
                framing_warmup_ms, 3
            )

            cases = [
                (
                    "P01",
                    "Normal search",
                    "/api/shooting/search",
                    BASE_REQUEST,
                    0,
                ),
                (
                    "P02",
                    "Framed search: top 1",
                    "/api/shooting/search",
                    BASE_REQUEST | {
                        "include_framing": True,
                        "framing_limit": 1,
                    },
                    1,
                ),
                (
                    "P03",
                    "Framed search: top 3",
                    "/api/shooting/search",
                    BASE_REQUEST | {
                        "include_framing": True,
                        "framing_limit": 3,
                    },
                    3,
                ),
                (
                    "P04",
                    "Framed search: top 5",
                    "/api/shooting/search",
                    BASE_REQUEST | {
                        "include_framing": True,
                        "framing_limit": 5,
                    },
                    min(5, baseline["result_count"]),
                ),
                (
                    "P05",
                    "Normal evaluation",
                    "/api/shooting/evaluate",
                    evaluate_request,
                    0,
                ),
                (
                    "P06",
                    "Framed evaluation",
                    "/api/shooting/evaluate",
                    evaluate_request | {
                        "include_framing": True,
                    },
                    1,
                ),
            ]

            for (
                case_id,
                name,
                endpoint,
                payload,
                expected_count,
            ) in cases:

                result = run_benchmark(
                    client=client,
                    case_id=case_id,
                    name=name,
                    endpoint=endpoint,
                    payload=payload,
                    repeat=args.repeat,
                    expected_ranking=ranking,
                    expected_framing_count=expected_count,
                )

                report["cases"].append(result)

        finally:

            service.weather = original_weather

    print(
        "\n=== BENCHMARK SUMMARY ===",
        flush=True,
    )

    print(
        f"{'ID':<5}"
        f"{'Mean(ms)':>12}"
        f"{'Median(ms)':>12}"
        f"{'Min(ms)':>12}"
        f"{'Max(ms)':>12}"
        f"{'Framing(ms)':>15}"
    )

    for case in report["cases"]:

        wall = case["wall_time"]
        framing = case["framing_time"]

        print(
            f"{case['case_id']:<5}"
            f"{wall['mean_ms']:>12.3f}"
            f"{wall['median_ms']:>12.3f}"
            f"{wall['min_ms']:>12.3f}"
            f"{wall['max_ms']:>12.3f}"
            f"{framing['mean_ms']:>15.3f}"
        )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    args.output.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(
        f"\nReport saved: {args.output}",
        flush=True,
    )

    print(
        "PASS: All benchmark checks passed",
        flush=True,
    )


if __name__ == "__main__":
    main()
