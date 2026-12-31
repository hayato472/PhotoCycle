"""Offline HTTP benchmark. Run from the project root with PYTHONPATH=backend."""
from datetime import timedelta
from hashlib import sha256
import json
from time import perf_counter
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

import validate_integrated_routing as data
from src.main import app
from src.service.routing_service import RoutingService


def main():
    now = data.get_reference_time()
    env = data.BenchmarkEnvironment(data.load_payloads(), now)
    stats = {}
    signatures = {}
    measurements = []

    def timed(fn, name):
        def wrapped(*args, **kwargs):
            start = perf_counter()
            result = fn(*args, **kwargs)
            stats[name] += (perf_counter() - start) * 1000
            return result
        return wrapped

    try:
        with TestClient(app) as client:
            app.state.bikeshare_service = env.service
            shooting = app.state.shooting_service
            with patch.object(shooting, "search", timed(shooting.search, "shoot")), \
                 patch.object(RoutingService, "search", timed(RoutingService.search, "route")):
                for i in range(13):
                    k = i % 3
                    stats.update(shoot=0, route=0)
                    shot = dict(body="sun", datetime_value=(now + timedelta(hours=19.5)).isoformat(),
                                latitude=35.45, longitude=139.635, radius_m=2000,
                                quality="fast", limit=10)
                    body = dict(origin=dict(latitude=35.45+k*0.002, longitude=139.63),
                                departure_at_utc=now.isoformat(), shooting=shot, max_locations=5)
                    start = perf_counter()
                    response = client.post("/api/shooting/plan", json=body)
                    elapsed = (perf_counter() - start) * 1000
                    response.raise_for_status()
                    result = response.json()
                    assert result["results"] and result["checked_locations"] > 1
                    digest = sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
                    assert signatures.setdefault(k, digest) == digest
                    if i:
                        measurements.append([elapsed, stats["shoot"], stats["route"]])
                    else:
                        print("cold_ms", round(elapsed), "locations", result["checked_locations"])
                    if i <= 3:
                        print(k, round(elapsed), stats, flush=True)
    finally:
        env.close()
    print("mean total/shoot/route", np.mean(measurements, axis=0).round(2))
    print("median/p95", np.percentile(measurements, [50, 95], axis=0)[:, 0].round(2))
    print("digest", sha256(json.dumps(signatures).encode()).hexdigest())


if __name__ == "__main__":
    main()
