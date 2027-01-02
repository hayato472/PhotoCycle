"""Offline plan benchmark with saved GBFS snapshot and disabled weather."""
import json
import math
import resource
import statistics
import sys
import time
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "preprocessing" / "validation"))
from benchmark_shooting_search import metrics
import validate_integrated_routing as data
from fastapi.testclient import TestClient
from src.main import app
from src.service.routing_service import RoutingService
from src.service.shooting_search_service import ShootingSearchService

now = data.get_reference_time()
env = data.BenchmarkEnvironment(data.load_payloads(), now)
calls = [0]
original_search = RoutingService.search

def counted(self, *args, **kwargs):
    calls[0] += 1
    return original_search(self, *args, **kwargs)

shot_time = now + timedelta(hours=19.5)
shot = dict(body="sun", datetime_value=shot_time.isoformat(), latitude=35.45, longitude=139.635, radius_m=2000, quality="fast", limit=20)
base = dict(origin=dict(latitude=35.45, longitude=139.63), departure_at_utc=now.isoformat(), shooting=shot, max_locations=5)
cases = {}
cases["regular"] = base
cases["landmark"] = base | {"shooting": shot | {"landmark_ids": ["red_brick_warehouse_1"]}}

cases["short_slack"] = base | {"departure_at_utc": (shot_time - timedelta(minutes=6)).isoformat()}
cases["small_radius"] = base | {"shooting": shot | {"radius_m": 500}}
cases["moon_dawn"] = base | {"shooting": shot | {"body": "moon", "datetime_value": "2026-12-31T07:00:00+09:00"}}
cases["outside_area"] = base | {"shooting": shot | {"latitude": 0, "longitude": 0, "radius_m": 500}}
report = {"reference_time": now.isoformat(), "weather": "disabled", "cases": {}}
repeats = max(2, int(sys.argv[2])) if len(sys.argv) > 2 else 3
try:
    with patch.object(ShootingSearchService, "_get_weather", lambda self, when: None), patch.object(RoutingService, "search", counted), TestClient(app) as client:
        app.state.bikeshare_service = env.service
        for name, request in cases.items():
            samples = []
            for _ in range(repeats):
                calls[0] = 0
                started = time.perf_counter()
                response = client.post("/api/shooting/plan", json=request)
                elapsed = (time.perf_counter() - started) * 1000
                response.raise_for_status()
                samples.append({"ms": elapsed, "route_calls": calls[0], "response": response.json()})
            rows = samples[-1]["response"]["results"]
            warm = [s["ms"] for s in samples[1:]]
            durations = [r["route"].get("estimated_duration_seconds") for r in rows]
            durations = [d for d in durations if d is not None]
            case = {"request": request, "samples": samples, "metrics": metrics({"results": [r["shooting"] for r in rows]})}
            case["mean_travel_seconds"] = statistics.mean(durations) if durations else None
            case["warm_p50_ms"] = statistics.median(warm)
            case["warm_p95_ms"] = sorted(warm)[math.ceil(0.95 * len(warm)) - 1]
            case["peak_rss_kib_cumulative"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            report["cases"][name] = case
            print(name, case["metrics"], "route_calls", [s["route_calls"] for s in samples], flush=True)
            Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/photocycle-plan-diversity.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
finally:
    env.close()
