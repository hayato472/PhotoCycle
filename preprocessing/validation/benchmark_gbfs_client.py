"""Benchmark GBFS client processing without external requests."""

import argparse
import hashlib
import json
import statistics
import sys

from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import httpx


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from src.client.gbfs_client import GBFSClient
from src.model.bikeshare import BikeShareProvider


DATA_DIR = ROOT / "data/cache/bikeshare/raw"
OUTPUT_DIR = ROOT / "data/cache/bikeshare/performance"

FEEDS = (
    "station_information",
    "station_status",
)


def summarize(values):

    return {
        "min_ms": min(values),
        "median_ms": statistics.median(values),
        "mean_ms": statistics.mean(values),
        "max_ms": max(values),
        "samples_ms": values,
    }


def elapsed_ms(started):
    return (perf_counter() - started) * 1000


def fingerprint(feed):

    payload = {
        "provider": feed.metadata.provider.value,
        "version": feed.metadata.version,
        "ttl_seconds": feed.metadata.ttl_seconds,
        "feed_updated_at_utc": (
            feed.metadata.feed_updated_at_utc.isoformat()
        ),
        "stations": [
            asdict(station)
            for station in feed.stations
        ],
    }

    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        default=str,
        separators=(",", ":"),
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def benchmark(provider, feed_name, repeat):

    path = (
        DATA_DIR
        / provider.value
        / f"{feed_name}.json"
    )

    raw = path.read_bytes()

    file_times = []
    json_times = []

    for _ in range(repeat):

        started = perf_counter()
        path.read_bytes()
        file_times.append(elapsed_ms(started))

        started = perf_counter()
        json.loads(raw)
        json_times.append(elapsed_ms(started))

    request_count = 0

    def handler(request):

        nonlocal request_count
        request_count += 1

        return httpx.Response(
            200,
            content=raw,
            headers={
                "Content-Type": "application/json"
            },
        )

    transport = httpx.MockTransport(handler)

    total_times = []
    feed_times = []
    decode_times = []
    validation_times = []
    normalization_times = []

    original_fetch = GBFSClient._fetch_feed
    original_json = httpx.Response.json

    current = {}

    def timed_fetch(self, *args, **kwargs):

        started = perf_counter()

        result = original_fetch(
            self, *args, **kwargs
        )

        current["feed_ms"] = elapsed_ms(started)

        return result

    def timed_json(self, *args, **kwargs):

        started = perf_counter()

        result = original_json(
            self, *args, **kwargs
        )

        current["decode_ms"] = elapsed_ms(started)

        return result

    expected_hash = None
    station_count = 0

    with httpx.Client(
        transport=transport
    ) as http_client:

        client = GBFSClient(client=http_client)

        fetch = (
            client.fetch_station_information
            if feed_name == "station_information"
            else client.fetch_station_status
        )

        for _ in range(2):
            fetch(provider)

        with (
            patch.object(
                GBFSClient,
                "_fetch_feed",
                timed_fetch,
            ),
            patch.object(
                httpx.Response,
                "json",
                timed_json,
            ),
        ):

            for _ in range(repeat):

                current.clear()

                started = perf_counter()

                result = fetch(provider)

                total_ms = elapsed_ms(started)

                feed_ms = current["feed_ms"]
                decode_ms = current["decode_ms"]

                total_times.append(total_ms)
                feed_times.append(feed_ms)
                decode_times.append(decode_ms)

                validation_times.append(
                    max(0.0, feed_ms - decode_ms)
                )

                normalization_times.append(
                    max(0.0, total_ms - feed_ms)
                )

                # Output verification is excluded
                # from the measured processing time.
                actual_hash = fingerprint(result)

                if expected_hash is None:
                    expected_hash = actual_hash
                else:
                    assert actual_hash == expected_hash

                station_count = len(result.stations)

    assert request_count == repeat + 2

    return {
        "provider": provider.value,
        "feed": feed_name,
        "file_size_bytes": len(raw),
        "station_count": station_count,
        "repeat": repeat,
        "warmup": 2,
        "file_read": summarize(file_times),
        "standalone_json_decode": summarize(json_times),
        "client_json_decode": summarize(decode_times),
        "http_and_feed_validation": summarize(
            validation_times
        ),
        "normalization": summarize(
            normalization_times
        ),
        "total": summarize(total_times),
        "output_sha256": expected_hash,
        "output_consistent": True,
        "mock_http_requests": request_count,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--repeat",
        type=int,
        default=10,
    )

    parser.add_argument(
        "--label",
        default="baseline",
        choices=("baseline", "optimized"),
    )

    args = parser.parse_args()

    if args.repeat < 3:
        parser.error("--repeat must be at least 3")

    reports = []

    for provider in BikeShareProvider:

        for feed_name in FEEDS:

            print(
                f"\n=== {provider.value} / "
                f"{feed_name} ===",
                flush=True,
            )

            report = benchmark(
                provider,
                feed_name,
                args.repeat,
            )

            reports.append(report)

            print(
                "Stations:",
                report["station_count"],
            )

            print(
                "File size:",
                report["file_size_bytes"],
            )

            for field in (
                "file_read",
                "standalone_json_decode",
                "client_json_decode",
                "http_and_feed_validation",
                "normalization",
                "total",
            ):

                metric = report[field]

                print(
                    f"{field:28s} "
                    f"median={metric['median_ms']:9.3f} ms "
                    f"mean={metric['mean_ms']:9.3f} ms "
                    f"max={metric['max_ms']:9.3f} ms"
                )

            print(
                "SHA256:",
                report["output_sha256"],
            )

            print("Output consistency: PASS")

    summary = {
        "label": args.label,
        "reports": reports,
        "sum_of_median_processing_ms": sum(
            item["total"]["median_ms"]
            for item in reports
        ),
        "mock_http_requests": sum(
            item["mock_http_requests"]
            for item in reports
        ),
        "external_http_requests": 0,
        "all_checks_passed": True,
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output = (
        OUTPUT_DIR
        / f"{args.label}.json"
    )

    output.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n=== SUMMARY ===")

    print(
        "Sum of median processing times:",
        round(
            summary["sum_of_median_processing_ms"],
            3,
        ),
        "ms",
    )

    print(
        "Mock HTTP requests:",
        summary["mock_http_requests"],
    )

    print("External HTTP requests: 0")
    print("Saved:", output)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
