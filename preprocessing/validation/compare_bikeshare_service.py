"""Validate merged station results and shooting candidate lookups offline."""

import json
from itertools import product

import pyarrow.parquet as pq

from benchmark_bikeshare_service import (
    ROOT,
    BenchmarkEnvironment,
    build_queries,
    get_reference_time,
    load_payloads,
    load_stations,
)
from src.algorithm.bikeshare.availability import evaluate_availability
from src.algorithm.bikeshare.station_filter import filter_nearby_stations
from src.model.bikeshare import BikeShareProvider, NearbyStation, StationPurpose
from src.repository.candidate_repository import CandidateRepository
from src.service.candidate_service import CandidateService


LIMITS = (1, 10, 20, 50, 100)
OUTPUT = ROOT / "data/cache/bikeshare/performance/service_comparison.json"


def compare_searches(env):
    """Fully evaluate the radius before sorting and truncating the reference."""
    queries = build_queries(load_stations()[0])
    snapshots = env.repository.get_provider_snapshots()
    service = env.service
    comparisons = 0
    for query in queries:
        rows = []
        for snapshot in snapshots:
            index = service.spatial_cache.get_index(
                snapshot.provider, snapshot.information_by_id
            )
            for hit in index.search_nearby(*query):
                station = snapshot.get_station(hit.information.station_id)
                availability = evaluate_availability(station, env.now())
                rows.append(NearbyStation(station, availability, hit.distance_m))

        for provider in (None, *BikeShareProvider):
            selected = [
                row for row in rows
                if provider is None or row.station.information.provider == provider
            ]
            for purpose, limit in product(StationPurpose, LIMITS):
                expected = filter_nearby_stations(selected, purpose=purpose, limit=limit)
                actual = service.search_nearby(
                    *query, purpose=purpose, provider=provider, limit=limit
                )
                if actual.stations != expected or actual.partial:
                    raise AssertionError((query, provider, purpose, limit))
                comparisons += 1
    if not comparisons:
        raise AssertionError("No search comparisons")
    return comparisons


def compare_candidates(env):
    path = ROOT / "data/processed/candidates/shooting_candidates.parquet"
    repository = CandidateRepository(path, ROOT / "data/metadata/candidates.json")
    repository.load()
    service = env.service
    service.candidate_service = CandidateService(repository)
    ids = pq.read_table(path, columns=["candidate_id"])["candidate_id"].to_pylist()
    if not ids or len(set(ids)) != repository.count:
        raise AssertionError("Candidate coverage mismatch")
    with_returns = 0
    for identifier in ids:
        candidate = repository.get_by_id(identifier)
        options = dict(radius_m=500.0, purpose=StationPurpose.RETURN, limit=20)
        direct = service.search_nearby(candidate.latitude, candidate.longitude, **options)
        result = service.search_nearby_candidate(identifier, **options)
        if (
            result.candidate_id != identifier
            or result.nearby != direct
            or result.partial
            or result.availability_guaranteed
        ):
            raise AssertionError(identifier)
        with_returns += int(result.count > 0)
    return {"compared": len(ids), "with_return_station": with_returns}


def main():
    env = BenchmarkEnvironment(load_payloads(), get_reference_time())
    try:
        report = {
            "reference_utc": env.now().isoformat(),
            "search_comparisons": compare_searches(env),
            "candidates": compare_candidates(env),
            "mock_requests": env.request_count(),
            "index_builds": {
                provider.value: env.service.spatial_cache.stats(provider).index_builds
                for provider in BikeShareProvider
            },
        }
        if report["mock_requests"] != 4 or set(report["index_builds"].values()) != {1}:
            raise AssertionError(report)
        content = json.dumps(report, indent=2, allow_nan=False)
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(content + "\n", encoding="utf-8")
        print(content)
    finally:
        env.close()


if __name__ == "__main__":
    main()
