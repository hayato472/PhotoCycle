"""Opt-in in-process benchmark of the mask API.
Run from backend: python benchmark_celestial_mask.py --iterations 20
"""

import argparse
import math
import statistics
from time import perf_counter

from fastapi.testclient import TestClient
from src.main import app

PATH = "/api/celestial-visibility/mask"
BASE = {"latitude": 35.4549, "longitude": 139.6314, "height_reference": "orthometric", "body": "sun", "datetime_value": "2027-01-01T12:00:00+09:00"}
CASES = {"visible": 400.0, "partial": 287.0}
COUNTS = {16: 208, 32: 812, 64: 3228, 128: 12892}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=20)
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("--iterations must be positive")
    started = perf_counter()
    with TestClient(app) as client:
        startup_ms = (perf_counter() - started) * 1000
        print(f"TestClient lifespan startup: {startup_ms:.1f} ms (imports excluded)")
        for name, height in CASES.items():
            for resolution, expected_count in COUNTS.items():
                payload = {**BASE, "height_m": height, "resolution": resolution}
                samples = []
                service_samples = []
                for i in range(args.iterations + 1):
                    started = perf_counter()
                    response = client.post(PATH, json=payload)
                    elapsed_ms = (perf_counter() - started) * 1000
                    response.raise_for_status()
                    result = response.json()
                    if result["building_model"] != "plateau" or result["sample_count"] != expected_count:
                        raise RuntimeError("unexpected model or sample count")
                    fraction = result["visible_fraction"]
                    if (name == "visible" and fraction != 1.0) or (name == "partial" and not 0 < fraction < 1):
                        raise RuntimeError("unexpected visibility fraction")
                    if i > 0:
                        samples.append(elapsed_ms)
                        service_samples.append(result["elapsed_ms"])
                p95 = sorted(samples)[math.ceil(0.95 * len(samples)) - 1]
                median = statistics.median(samples)
                print(f"{name:7} {resolution:3}: p50={median:.2f} ms p95={p95:.2f} ms fraction={fraction:.3f} n={len(samples)}")
                print(f"  service elapsed p50={statistics.median(service_samples):.2f} ms")

if __name__ == "__main__":
    main()
