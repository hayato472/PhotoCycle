"""Validate and benchmark the GBFS station repository."""

import json
import statistics
import sys

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier, Lock
from time import perf_counter_ns

import httpx


ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "backend"))

from src.algorithm.bikeshare.availability import (
    evaluate_availability,
)
from src.client.gbfs_client import GBFSClient
from src.model.bikeshare import (
    BikeShareProvider,
    DataFreshness,
)
from src.repository.bikeshare_feed_cache import (
    FeedCacheState,
)
from src.repository.bikeshare_repository import (
    BikeShareRepository,
)


RAW_DIR = ROOT / "data/cache/bikeshare/raw"

OUTPUT = (
    ROOT
    / "data/cache/bikeshare/performance/repository.json"
)

PROVIDERS = tuple(BikeShareProvider)

FEEDS = (
    "station_information",
    "station_status",
)

EXPECTED_COUNTS = {
    "hellocycling": 16091,
    "docomo-cycle": 6224,
}


class FakeClock:

    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def measure(function):

    start = perf_counter_ns()

    result = function()

    elapsed_ms = (
        perf_counter_ns() - start
    ) / 1_000_000

    return result, elapsed_ms


def summarize(values):

    ordered = sorted(values)

    p95_index = (
        (95 * len(ordered) + 99) // 100
    ) - 1

    return {
        "count": len(values),
        "mean_ms": statistics.mean(values),
        "median_ms": statistics.median(values),
        "p95_ms": ordered[p95_index],
        "max_ms": max(values),
        "total_ms": sum(values),
    }


def load_payloads():

    payloads = {}

    for provider in PROVIDERS:

        for feed in FEEDS:

            path = (
                RAW_DIR
                / provider.value
                / f"{feed}.json"
            )

            payloads[
                (provider.value, feed)
            ] = path.read_bytes()

    return payloads


def main():

    payloads = load_payloads()

    requests = Counter()

    request_lock = Lock()

    failures = set()

    clock = FakeClock()

    results = {}

    def handler(request):

        parts = request.url.path.strip("/").split("/")

        provider = parts[-2]
        feed = parts[-1].removesuffix(".json")

        key = (provider, feed)

        with request_lock:

            requests[key] += 1

            failed = key in failures

            content = payloads.get(key)

        if failed:

            return httpx.Response(
                503,
                json={"error": "simulated outage"},
            )

        if content is None:

            raise AssertionError(
                f"Unexpected request: {key}"
            )

        return httpx.Response(
            200,
            content=content,
            headers={
                "Content-Type": "application/json"
            },
        )

    transport = httpx.MockTransport(handler)

    with httpx.Client(transport=transport) as http_client:

        client = GBFSClient(client=http_client)

        repository = BikeShareRepository(
            client=client,
            clock=clock,
        )

        assert sum(requests.values()) == 0

        # R01-R03: cold loading and ID matching.

        snapshots, cold_ms = measure(
            repository.get_provider_snapshots
        )

        provider_results = []

        for snapshot in snapshots:

            name = snapshot.provider.value

            expected = EXPECTED_COUNTS[name]

            diagnostics = snapshot.diagnostics

            assert snapshot.station_count == expected

            assert diagnostics.matched_count == expected

            assert diagnostics.information_only_count == 0

            assert diagnostics.status_only_count == 0

            provider_results.append({
                "provider": name,
                "station_count": snapshot.station_count,
                "matched_count": diagnostics.matched_count,
            })

        assert sum(
            snapshot.station_count
            for snapshot in snapshots
        ) == 22315

        assert sum(requests.values()) == 4

        results["cold_load"] = {
            "elapsed_ms": cold_ms,
            "providers": provider_results,
        }

        print("\n=== R01-R03: COLD LOAD ===")

        print(json.dumps(
            results["cold_load"],
            indent=2,
        ))

        # R04: cached provider snapshots.

        snapshot_times = []

        for _ in range(1000):

            _, elapsed = measure(
                repository.get_provider_snapshots
            )

            snapshot_times.append(elapsed)

        results["cached_snapshots"] = summarize(
            snapshot_times
        )

        assert sum(requests.values()) == 4

        # R05-R06: station ID lookup.

        station_keys = [
            (
                snapshot.provider,
                station.station_id,
            )
            for snapshot in snapshots
            for station in snapshot.information_records
        ]

        lookup_times = []

        for index in range(10000):

            provider, station_id = station_keys[
                (index * 7919) % len(station_keys)
            ]

            station, elapsed = measure(
                lambda: repository.get_station(
                    provider,
                    station_id,
                )
            )

            assert station is not None

            assert station.information.provider == provider

            assert station.information.station_id == station_id

            lookup_times.append(elapsed)

        results["station_lookup"] = summarize(
            lookup_times
        )

        print("\n=== R04-R06: WARM PERFORMANCE ===")

        print(json.dumps({
            "cached_snapshots": results[
                "cached_snapshots"
            ],
            "station_lookup": results[
                "station_lookup"
            ],
        }, indent=2))

        # R07: no repeated fetch or index rebuilding.

        assert sum(requests.values()) == 4

        for provider in PROVIDERS:

            stats = repository.stats(provider)

            assert stats.information_index_builds == 1

            assert stats.status_index_builds == 1

            assert stats.diagnostics_builds == 1

        results["cache_reuse_passed"] = True

        print("\nR07: CACHE REUSE PASS")

        # R08: status-only refresh.
        # Extend information TTL in a test-only fixture.

        hello = BikeShareProvider.HELLO_CYCLING

        info_key = (
            hello.value,
            "station_information",
        )

        status_key = (
            hello.value,
            "station_status",
        )

        info_payload = json.loads(
            payloads[info_key]
        )

        info_payload["ttl"] = 1800

        payloads[info_key] = json.dumps(
            info_payload,
            ensure_ascii=False,
        ).encode("utf-8")

        refresh_clock = FakeClock()

        refresh_repository = BikeShareRepository(
            client=client,
            clock=refresh_clock,
        )

        before = (
            refresh_repository.get_provider_snapshot(
                hello
            )
        )

        request_baseline = requests.copy()

        refresh_clock.advance(60)

        after, refresh_ms = measure(
            lambda: (
                refresh_repository.get_provider_snapshot(
                    hello
                )
            )
        )

        assert (
            before.information_by_id
            is after.information_by_id
        )

        assert (
            before.status_by_id
            is not after.status_by_id
        )

        assert (
            requests[info_key]
            == request_baseline[info_key]
        )

        assert (
            requests[status_key]
            == request_baseline[status_key] + 1
        )

        stats = refresh_repository.stats(hello)

        assert stats.information_index_builds == 1

        assert stats.status_index_builds == 2

        results["status_only_refresh"] = {
            "elapsed_ms": refresh_ms,
            "information_index_builds": (
                stats.information_index_builds
            ),
            "status_index_builds": (
                stats.status_index_builds
            ),
            "passed": True,
        }

        print("\n=== R08: STATUS-ONLY REFRESH ===")

        print(json.dumps(
            results["status_only_refresh"],
            indent=2,
        ))

        # R09: failure fallback and freshness.

        failures.add(status_key)

        refresh_clock.advance(60)

        degraded = (
            refresh_repository.get_provider_snapshot(
                hello
            )
        )

        assert (
            degraded.status_result.state
            == FeedCacheState.DEGRADED
        )

        assert (
            degraded.status_by_id
            is after.status_by_id
        )

        station_id = (
            degraded.information_records[0].station_id
        )

        station = degraded.get_station(station_id)

        assert station.status is not None

        now = max(
            station.status_metadata.feed_updated_at_utc,
            station.status.station_reported_at_utc,
        ) + timedelta(seconds=601)

        availability = evaluate_availability(
            station,
            now,
        )

        assert (
            availability.freshness
            == DataFreshness.EXPIRED
        )

        assert availability.rentable is None

        assert availability.returnable is None

        failure_request_count = requests[status_key]

        for _ in range(100):

            refresh_repository.get_provider_snapshot(
                hello
            )

        assert (
            requests[status_key]
            == failure_request_count
        )

        failures.clear()

        refresh_clock.advance(60)

        recovered = (
            refresh_repository.get_provider_snapshot(
                hello
            )
        )

        assert (
            recovered.status_result.state
            == FeedCacheState.READY
        )

        results["failure_recovery"] = {
            "fallback_preserved": True,
            "expired_availability_unknown": True,
            "cooldown_requests_suppressed": 100,
            "recovered": True,
        }

        print("\nR09: FAILURE AND RECOVERY PASS")

        # R10: concurrent cold requests.

        concurrent_repository = BikeShareRepository(
            client=client,
            clock=FakeClock(),
        )

        workers = 16

        barrier = Barrier(workers)

        request_baseline = requests.copy()

        def worker():

            barrier.wait(timeout=10)

            return (
                concurrent_repository.get_provider_snapshot(
                    hello
                )
            )

        started = perf_counter_ns()

        with ThreadPoolExecutor(
            max_workers=workers
        ) as executor:

            futures = [
                executor.submit(worker)
                for _ in range(workers)
            ]

            concurrent_snapshots = [
                future.result(timeout=30)
                for future in futures
            ]

        concurrent_ms = (
            perf_counter_ns() - started
        ) / 1_000_000

        first = concurrent_snapshots[0]

        assert all(
            snapshot.information_by_id
            is first.information_by_id
            for snapshot in concurrent_snapshots
        )

        assert all(
            snapshot.status_by_id
            is first.status_by_id
            for snapshot in concurrent_snapshots
        )

        assert (
            requests[info_key]
            == request_baseline[info_key] + 1
        )

        assert (
            requests[status_key]
            == request_baseline[status_key] + 1
        )

        results["concurrent_cold_load"] = {
            "workers": workers,
            "elapsed_ms": concurrent_ms,
            "information_requests": 1,
            "status_requests": 1,
            "passed": True,
        }

        print("\n=== R10: CONCURRENT LOAD ===")

        print(json.dumps(
            results["concurrent_cold_load"],
            indent=2,
        ))

        client.close()

    results["performance_targets"] = {
        "cached_snapshots_p95_under_1ms": (
            results["cached_snapshots"]["p95_ms"] <= 1
        ),
        "station_lookup_p95_under_1ms": (
            results["station_lookup"]["p95_ms"] <= 1
        ),
    }

    results["mock_http_requests"] = sum(
        requests.values()
    )

    results["external_http_requests"] = 0

    results["all_correctness_checks_passed"] = True

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(
            results,
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    print("\n=== SUMMARY ===")

    print(json.dumps(
        results,
        ensure_ascii=False,
        indent=2,
    ))

    print("\nSaved:", OUTPUT)

    print("ALL CORRECTNESS CHECKS PASSED")


if __name__ == "__main__":
    main()
