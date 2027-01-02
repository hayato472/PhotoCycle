# Offline order diagnostic: per-route plan segment/tree cache hit and miss deltas.
import json
import sys
import time
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "preprocessing" / "validation"))
import validate_integrated_routing as data
from fastapi.testclient import TestClient
from src.main import app
import src.controller.shooting_controller as controller
import src.service.shooting_search_service as search_module
from src.service.routing_service import RoutingService
from src.service.routing_service import _plan_routes
from src.algorithm.routing.routing_trees import current_tree
from src.service.shooting_search_service import ShootingSearchService
now = data.get_reference_time()
env = data.BenchmarkEnvironment(data.load_payloads(), now)
original_route = RoutingService.search
current_search, current_plan = search_module.rerank, controller.rerank
trace = []
def timed_route(self, *args, **kwargs):
    segment, tree = _plan_routes.get(), current_tree.get()
    before_s = segment.cache_info() if segment else None
    before_t = tree.cache_info() if tree else None
    started = time.perf_counter()
    try:
        return original_route(self, *args, **kwargs)
    finally:
        after_s = segment.cache_info() if segment else None
        after_t = tree.cache_info() if tree else None
        destination = kwargs.get("destination", args[1] if len(args) > 1 else None)
        trace.append({"destination": repr(destination), "ms": (time.perf_counter() - started) * 1000})
        trace[-1]["segment"] = [after_s.hits - before_s.hits, after_s.misses - before_s.misses] if before_s else None
        trace[-1]["tree"] = [after_t.hits - before_t.hits, after_t.misses - before_t.misses] if before_t else None
def reverse_order(rows, limit):
    ordered = current_plan(rows, limit)
    key = lambda row: (row["candidate"]["latitude"], row["candidate"]["longitude"])
    keys = list(dict.fromkeys(map(key, ordered)))[:5]
    return [row for k in reversed(keys) for row in ordered if key(row) == k] + [row for row in ordered if key(row) not in keys]
shot_time = now + timedelta(hours=19.5)
shot = dict(body="sun", datetime_value=shot_time.isoformat(), latitude=35.45, longitude=139.635, radius_m=2000, quality="fast", limit=20)
base = dict(origin=dict(latitude=35.45, longitude=139.63), departure_at_utc=now.isoformat(), shooting=shot, max_locations=5)
cases = {"regular": base}
cases["short_slack"] = base | {"departure_at_utc": (shot_time - timedelta(minutes=6)).isoformat()}
cases["landmark"] = base | {"shooting": shot | {"landmark_ids": ["red_brick_warehouse_1"]}}
cases["moon_dawn"] = base | {"shooting": shot | {"body": "moon", "datetime_value": "2026-12-31T07:00:00+09:00"}}
repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 20
report = {"reference_time": now.isoformat(), "repeats": repeats, "cases": {}}
try:
    with patch.object(ShootingSearchService, "_get_weather", lambda self, when: None), patch.object(RoutingService, "search", timed_route):
        with TestClient(app) as client:
            app.state.bikeshare_service = env.service
            for name, request in cases.items():
                samples = []
                for i in range(repeats + 1):
                    order = ("reverse", "forward") if i % 2 == 0 else ("forward", "reverse")
                    for variant in order:
                        trace.clear()
                        search_fn = current_search
                        plan_fn = reverse_order if variant == "reverse" else current_plan
                        with patch.object(search_module, "rerank", search_fn), patch.object(controller, "rerank", plan_fn):
                            started = time.perf_counter()
                            response = client.post("/api/shooting/plan", json=request)
                            elapsed = (time.perf_counter() - started) * 1000
                        response.raise_for_status()
                        samples.append({"round": i, "warmup": i == 0, "variant": variant, "ms": elapsed, "routes": list(trace), "response": response.json()})
                report["cases"][name] = samples
                print(name, len(samples), flush=True)
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/photocycle-plan-cache.json")
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
finally:
    env.close()
