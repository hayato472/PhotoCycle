
"""Validate road-node connectivity of shooting candidates and GBFS stations."""

import gc
import json
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from src.model.routing import GeoPoint, TravelMode
from src.algorithm.routing.road_network import RouteNotFoundError
from src.repository.road_network_repository import load_road_network


DATA = ROOT / "data"

OUTPUT = (
    DATA / "cache/routing/performance/connectivity.json"
)

WEST, SOUTH, EAST, NORTH = (
    139.615, 35.435, 139.665, 35.475
)

PROVIDERS = ("hellocycling", "docomo-cycle")
THRESHOLDS = (10, 25, 50, 75, 100)


def inside_coverage(lat, lon):
    return (
        SOUTH <= lat <= NORTH
        and WEST <= lon <= EAST
    )


def load_candidates():
    frame = pd.read_parquet(
        DATA / "processed/candidates/shooting_candidates.parquet"
    )

    records = []

    for row in frame.to_dict("records"):
        lat = float(row["latitude"])
        lon = float(row["longitude"])

        if inside_coverage(lat, lon):
            records.append({
                "id": str(row["candidate_id"]),
                "point": GeoPoint(lat, lon),
            })

    return records


def load_stations(provider):
    path = (
        DATA / "cache/bikeshare/raw"
        / provider / "station_information.json"
    )

    payload = json.loads(
        path.read_text(encoding="utf-8")
    )

    records = []

    for row in payload["data"]["stations"]:
        lat = float(row["lat"])
        lon = float(row["lon"])

        if inside_coverage(lat, lon):
            records.append({
                "id": str(row["station_id"]),
                "point": GeoPoint(lat, lon),
            })

    return records


def evaluate_connectivity(network, records):
    started = perf_counter()

    distances = []
    unavailable = []

    for record in records:
        try:
            candidates = network._snap_candidates(
                record["point"]
            )

            if not candidates:
                unavailable.append(record["id"])
                continue

            distance = min(
                distance
                for _, distance in candidates
            )

            distances.append(float(distance))

        except RouteNotFoundError:
            unavailable.append(record["id"])

    total = len(records)
    connected = len(distances)

    assert connected + len(unavailable) == total

    values = np.asarray(distances, dtype=float)

    thresholds = {}

    for threshold in THRESHOLDS:
        count = int(np.sum(values <= threshold))

        thresholds[str(threshold)] = {
            "count": count,
            "percentage": (
                count / total * 100 if total else None
            ),
        }

    return {
        "total": total,
        "connected": connected,
        "unavailable": len(unavailable),
        "connection_rate_percent": (
            connected / total * 100 if total else None
        ),
        "distance_statistics_m": {
            "min": float(np.min(values)),
            "mean": float(np.mean(values)),
            "median": float(np.median(values)),
            "p95": float(np.percentile(values, 95)),
            "max": float(np.max(values)),
        } if connected else None,
        "thresholds_m": thresholds,
        "unavailable_ids": unavailable,
        "elapsed_ms": (
            perf_counter() - started
        ) * 1000,
    }


def main():
    groups = {
        "shooting_candidates": load_candidates(),
    }

    for provider in PROVIDERS:
        groups[provider] = load_stations(provider)

    print("=== Input data ===")

    for name, records in groups.items():
        print(f"{name}: {len(records)}")

    report = {
        "coverage_bbox": [WEST, SOUTH, EAST, NORTH],
        "max_snap_distance_m": 100,
        "results": {},
    }

    for mode in TravelMode:
        print(
            f"\n=== {mode.value.upper()} ===",
            flush=True,
        )

        network = load_road_network(
            DATA / "processed/routing",
            mode,
        )

        results = {}

        for name, records in groups.items():
            result = evaluate_connectivity(
                network,
                records,
            )

            results[name] = result

            summary = {
                key: value
                for key, value in result.items()
                if key != "unavailable_ids"
            }

            print(f"\n--- {name} ---")

            print(
                json.dumps(summary, indent=2),
                flush=True,
            )

        report["results"][mode.value] = results

        del network
        gc.collect()

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(f"\nSaved: {OUTPUT}")
    print("CONNECTIVITY VALIDATION COMPLETED")


if __name__ == "__main__":
    main()
