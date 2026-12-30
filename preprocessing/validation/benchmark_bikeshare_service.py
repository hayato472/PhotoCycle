"""Benchmark bikeshare service using saved GBFS data."""

import gc
import json
import platform
import statistics

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Barrier, Lock

import httpx
import numpy as np

from benchmark_bikeshare_repository import (
    ROOT,
    RAW_DIR,
    PROVIDERS,
    EXPECTED_COUNTS,
    FakeClock,
    load_payloads,
    measure,
)

from benchmark_bikeshare_spatial import (
    load_stations,
    build_queries,
)

from src.client.gbfs_client import GBFSClient

from src.model.bikeshare import (
    BikeShareProvider,
    StationPurpose,
)

from src.repository.bikeshare_repository import (
    BikeShareRepository,
)

from src.service.bikeshare_service import (
    BikeShareService,
    BikeShareUnavailableError,
)


OUTPUT = (
    ROOT
    / "data/cache/bikeshare/performance/service.json"
)

HELLO = BikeShareProvider.HELLO_CYCLING
DOCOMO = BikeShareProvider.DOCOMO

LAT = 35.45
LON = 139.635

REPEATS = 5
CONCURRENT_REQUESTS = 16


def summarize(values):

    return {
        "count": len(values),
        "mean_ms": statistics.mean(values),
        "median_ms": statistics.median(values),
        "p95_ms": float(
            np.percentile(values, 95)
        ),
        "min_ms": min(values),
        "max_ms": max(values),
    }


def get_reference_time():

    records = json.loads(
        (
            RAW_DIR / "fetch_summary.json"
        ).read_text(encoding="utf-8")
    )

    return max(
        datetime.fromisoformat(
            record["fetched_at_utc"]
        ).astimezone(timezone.utc)
        for record in records
        if record["success"]
        and record["feed"] in (
            "station_information",
            "station_status",
        )
    )


class BenchmarkEnvironment:

    def __init__(
        self,
        payloads,
        reference_time,
    ):

        self.payloads = payloads
        self.reference_time = reference_time

        self.clock = FakeClock()

        self.requests = Counter()
        self.failures = set()
        self.lock = Lock()

        self.http_client = httpx.Client(
            transport=httpx.MockTransport(
                self.handler,
            ),
        )

        self.client = GBFSClient(
            client=self.http_client,
        )

        self.repository = BikeShareRepository(
            client=self.client,
            clock=self.clock,
        )

        self.service = BikeShareService(
            repository=self.repository,
            now=self.now,
        )

    def now(self):

        return (
            self.reference_time
            + timedelta(seconds=self.clock())
        )

    def handler(self, request):

        parts = (
            request.url.path
            .strip("/")
            .split("/")
        )

        key = (
            parts[-2],
            parts[-1].removesuffix(".json"),
        )

        with self.lock:

            self.requests[key] += 1

            failed = key in self.failures

            content = self.payloads.get(key)

        if failed:

            return httpx.Response(
                503,
                json={
                    "error": "simulated outage"
                },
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

    def request_count(self):

        return sum(
            self.requests.values()
        )

    def index_builds(self):

        return {
            provider.value: (
                self.service.spatial_cache
                .stats(provider)
                .index_builds
            )
            for provider in PROVIDERS
        }

    def close(self):

        self.client.close()
        self.http_client.close()


class ExtendedInformationTTLClient:

    """Test-only adapter for status-only refresh."""

    def __init__(self, client):

        self.client = client

    def fetch_station_information(
        self,
        provider,
    ):

        feed = (
            self.client.fetch_station_information(
                provider,
            )
        )

        return replace(
            feed,
            metadata=replace(
                feed.metadata,
                ttl_seconds=1800,
            ),
        )

    def fetch_station_status(
        self,
        provider,
    ):

        return self.client.fetch_station_status(
            provider,
        )


def station_signature(result):

    return tuple(
        (
            item.station.station_key,
            item.distance_m,
            item.availability.freshness.value,
            item.availability.rentable,
            item.availability.returnable,
        )
        for item in result.stations
    )


def validate_result(
    result,
    purpose,
    provider,
):

    assert result.count <= result.limit

    assert not result.availability_guaranteed

    keys = [
        item.station.station_key
        for item in result.stations
    ]

    assert len(keys) == len(set(keys))

    ordered = [
        (
            item.distance_m,
            item.station.station_key,
        )
        for item in result.stations
    ]

    assert ordered == sorted(ordered)

    for item in result.stations:

        assert (
            item.distance_m
            <= result.radius_m + 1e-6
        )

        assert not (
            item.availability
            .availability_guaranteed
        )

        if purpose == StationPurpose.RENT:

            assert (
                item.availability.rentable
                is True
            )

        if purpose == StationPurpose.RETURN:

            assert (
                item.availability.returnable
                is True
            )

        if provider is not None:

            assert (
                item.station.information.provider
                == provider
            )


def benchmark_cold(environment):

    assert environment.request_count() == 0

    result, elapsed = measure(
        lambda: environment.service.search_nearby(
            LAT,
            LON,
            radius_m=1000,
        )
    )

    assert environment.request_count() == 4

    assert not result.partial

    counts = {
        state.provider.value: state.station_count
        for state in result.providers
    }

    assert counts == EXPECTED_COUNTS

    assert environment.index_builds() == {
        provider.value: 1
        for provider in PROVIDERS
    }

    return {
        "elapsed_ms": elapsed,
        "result_count": result.count,
        "provider_counts": counts,
        "mock_requests": (
            environment.request_count()
        ),
        "index_builds": (
            environment.index_builds()
        ),
    }


def benchmark_cached(
    environment,
    queries,
    purpose=StationPurpose.ALL,
    provider=None,
):

    timings = []
    counts = []

    requests_before = (
        environment.request_count()
    )

    builds_before = (
        environment.index_builds()
    )

    for query in queries[:10]:

        environment.service.search_nearby(
            *query,
            purpose=purpose,
            provider=provider,
            limit=20,
        )

    expected_signatures = {}

    for _ in range(REPEATS):

        for number, query in enumerate(queries):

            result, elapsed = measure(
                lambda: (
                    environment.service
                    .search_nearby(
                        *query,
                        purpose=purpose,
                        provider=provider,
                        limit=20,
                    )
                )
            )

            validate_result(
                result,
                purpose,
                provider,
            )

            signature = station_signature(
                result
            )

            if number in expected_signatures:

                assert (
                    signature
                    == expected_signatures[number]
                )

            else:

                expected_signatures[number] = (
                    signature
                )

            timings.append(elapsed)
            counts.append(result.count)

    additional_requests = (
        environment.request_count()
        - requests_before
    )

    assert additional_requests == 0

    assert (
        environment.index_builds()
        == builds_before
    )

    return {
        **summarize(timings),
        "purpose": purpose.value,
        "provider": (
            provider.value
            if provider is not None
            else None
        ),
        "mean_result_count": (
            statistics.mean(counts)
        ),
        "max_result_count": max(counts),
        "empty_result_count": (
            counts.count(0)
        ),
        "additional_mock_requests": (
            additional_requests
        ),
        "additional_index_builds": 0,
        "repeat_results_identical": True,
    }


def benchmark_status_refresh(
    payloads,
    reference_time,
):

    environment = BenchmarkEnvironment(
        payloads,
        reference_time,
    )

    try:

        # Extend information TTL only for this test.
        # Production configuration is unchanged.

        repository = BikeShareRepository(
            client=ExtendedInformationTTLClient(
                environment.client,
            ),
            clock=environment.clock,
        )

        environment.repository = repository

        environment.service = BikeShareService(
            repository=repository,
            now=environment.now,
        )

        environment.service.search_nearby(
            LAT,
            LON,
        )

        before = environment.index_builds()

        requests_before = (
            environment.request_count()
        )

        environment.clock.advance(61)

        result, elapsed = measure(
            lambda: (
                environment.service.search_nearby(
                    LAT,
                    LON,
                )
            )
        )

        after = environment.index_builds()

        assert before == after

        assert (
            environment.request_count()
            - requests_before
            == 2
        )

        for provider in PROVIDERS:

            assert environment.requests[
                (
                    provider.value,
                    "station_information",
                )
            ] == 1

            assert environment.requests[
                (
                    provider.value,
                    "station_status",
                )
            ] == 2

        return {
            "elapsed_ms": elapsed,
            "result_count": result.count,
            "index_builds_before": before,
            "index_builds_after": after,
            "additional_index_builds": 0,
            "additional_mock_requests": 2,
            "information_ttl_seconds": 1800,
            "test_only_ttl_override": True,
        }

    finally:

        environment.close()


def benchmark_outage(
    payloads,
    reference_time,
):

    environment = BenchmarkEnvironment(
        payloads,
        reference_time,
    )

    try:

        initial = (
            environment.service.search_nearby(
                LAT,
                LON,
                radius_m=1000,
            )
        )

        assert initial.count > 0

        environment.clock.advance(601)

        environment.failures.update(
            payloads.keys()
        )

        requests_before = (
            environment.request_count()
        )

        result, elapsed = measure(
            lambda: (
                environment.service.search_nearby(
                    LAT,
                    LON,
                    radius_m=1000,
                )
            )
        )

        assert result.partial

        assert result.count == initial.count

        assert [
            item.station.station_key
            for item in result.stations
        ] == [
            item.station.station_key
            for item in initial.stations
        ]

        assert all(
            item.availability.rentable is None
            and item.availability.returnable is None
            for item in result.stations
        )

        rent = environment.service.search_nearby(
            LAT,
            LON,
            purpose=StationPurpose.RENT,
        )

        returning = (
            environment.service.search_nearby(
                LAT,
                LON,
                purpose=StationPurpose.RETURN,
            )
        )

        assert rent.count == 0
        assert returning.count == 0

        assert (
            environment.request_count()
            - requests_before
            == 4
        )

        cooldown_requests_before = (
            environment.request_count()
        )

        for _ in range(100):

            environment.service.search_nearby(
                LAT,
                LON,
            )

        assert (
            environment.request_count()
            == cooldown_requests_before
        )

        assert environment.index_builds() == {
            provider.value: 1
            for provider in PROVIDERS
        }

        return {
            "elapsed_ms": elapsed,
            "initial_result_count": initial.count,
            "fallback_result_count": result.count,
            "partial": result.partial,
            "rentable_result_count": rent.count,
            "returnable_result_count": returning.count,
            "additional_mock_requests": 4,
            "cooldown_search_count": 100,
            "cooldown_additional_requests": 0,
            "additional_index_builds": 0,
        }

    finally:

        environment.close()


def benchmark_concurrency(
    payloads,
    reference_time,
):

    environment = BenchmarkEnvironment(
        payloads,
        reference_time,
    )

    barrier = Barrier(
        CONCURRENT_REQUESTS
    )

    def worker():

        barrier.wait(timeout=30)

        result, elapsed = measure(
            lambda: (
                environment.service.search_nearby(
                    LAT,
                    LON,
                    radius_m=1000,
                )
            )
        )

        return (
            station_signature(result),
            elapsed,
        )

    try:

        with ThreadPoolExecutor(
            max_workers=CONCURRENT_REQUESTS,
        ) as executor:

            futures = [
                executor.submit(worker)
                for _ in range(
                    CONCURRENT_REQUESTS
                )
            ]

            results = [
                future.result(timeout=120)
                for future in futures
            ]

        first_signature = results[0][0]

        assert all(
            signature == first_signature
            for signature, _ in results
        )

        assert (
            environment.request_count() == 4
        )

        builds = environment.index_builds()

        assert builds == {
            provider.value: 1
            for provider in PROVIDERS
        }

        timings = [
            elapsed
            for _, elapsed in results
        ]

        return {
            **summarize(timings),
            "concurrent_requests": (
                CONCURRENT_REQUESTS
            ),
            "mock_requests": (
                environment.request_count()
            ),
            "index_builds": builds,
            "results_identical": True,
        }

    finally:

        environment.close()


def validate_total_outage(
    payloads,
    reference_time,
):

    environment = BenchmarkEnvironment(
        payloads,
        reference_time,
    )

    try:

        environment.failures.update(
            payloads.keys()
        )

        try:

            environment.service.search_nearby(
                LAT,
                LON,
            )

        except BikeShareUnavailableError:

            return {
                "passed": True,
                "mock_requests": (
                    environment.request_count()
                ),
            }

        raise AssertionError(
            "Unavailable error was not raised"
        )

    finally:

        environment.close()


def main():

    print("Loading saved GBFS data...")

    payloads = load_payloads()

    reference_time = get_reference_time()

    stations, provider_counts = load_stations()

    queries = build_queries(stations)

    del stations

    gc.collect()

    results = {}

    environment = BenchmarkEnvironment(
        payloads,
        reference_time,
    )

    try:

        print("SV01: Cold search")

        results["SV01_cold"] = (
            benchmark_cold(environment)
        )

        scenarios = (
            (
                "SV02_all",
                StationPurpose.ALL,
                None,
            ),
            (
                "SV03_rent",
                StationPurpose.RENT,
                None,
            ),
            (
                "SV04_return",
                StationPurpose.RETURN,
                None,
            ),
            (
                "SV05_hello",
                StationPurpose.ALL,
                HELLO,
            ),
            (
                "SV05_docomo",
                StationPurpose.ALL,
                DOCOMO,
            ),
        )

        for name, purpose, provider in scenarios:

            print(f"{name}: Cached search")

            results[name] = benchmark_cached(
                environment,
                queries,
                purpose,
                provider,
            )

    finally:

        environment.close()

    del environment

    gc.collect()

    print("SV06: Status-only refresh")

    results["SV06_status_refresh"] = (
        benchmark_status_refresh(
            payloads,
            reference_time,
        )
    )

    gc.collect()

    print("SV07: Outage fallback")

    results["SV07_outage"] = (
        benchmark_outage(
            payloads,
            reference_time,
        )
    )

    gc.collect()

    print("SV08: Concurrent requests")

    results["SV08_concurrency"] = (
        benchmark_concurrency(
            payloads,
            reference_time,
        )
    )

    gc.collect()

    print("SV09: Total outage")

    results["SV09_total_outage"] = (
        validate_total_outage(
            payloads,
            reference_time,
        )
    )

    targets = {}

    for name in (
        "SV02_all",
        "SV03_rent",
        "SV04_return",
        "SV05_hello",
        "SV05_docomo",
    ):

        targets[f"{name}_p95_le_10ms"] = (
            results[name]["p95_ms"] <= 10.0
        )

    targets.update({
        "status_refresh_no_index_rebuild": (
            results["SV06_status_refresh"][
                "additional_index_builds"
            ] == 0
        ),
        "outage_cooldown_no_requests": (
            results["SV07_outage"][
                "cooldown_additional_requests"
            ] == 0
        ),
        "concurrent_mock_requests_eq_4": (
            results["SV08_concurrency"][
                "mock_requests"
            ] == 4
        ),
        "concurrent_results_identical": (
            results["SV08_concurrency"][
                "results_identical"
            ]
        ),
        "total_outage_detected": (
            results["SV09_total_outage"][
                "passed"
            ]
        ),
    })

    report = {
        "environment": {
            "python": platform.python_version(),
            "architecture": platform.machine(),
        },
        "reference_time_utc": (
            reference_time.isoformat()
        ),
        "station_count": sum(
            provider_counts.values()
        ),
        "provider_counts": provider_counts,
        "network_requests": 0,
        "query_count": len(queries),
        "repeats_per_query": REPEATS,
        "results": results,
        "targets": targets,
    }

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        )
    )

    print(f"\nReport saved: {OUTPUT}")


if __name__ == "__main__":

    main()
