"""Real-data shooting search benchmark; weather disabled, no routing."""
import json
import math
import resource
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
from fastapi.testclient import TestClient
from src.main import app
from src.service.shooting_search_service import ShootingSearchService

BASE = {"latitude": 35.45, "longitude": 139.635, "radius_m": 2000, "quality": "fast", "limit": 20}
CASES = []
CASES.append(("sun_dawn", {"body": "sun", "datetime_value": "2026-12-31T07:00:00+09:00"}))
CASES.append(("sun_noon", {"body": "sun", "datetime_value": "2026-12-31T12:00:00+09:00"}))
CASES.append(("sun_sunset", {"body": "sun", "datetime_value": "2026-12-31T15:38:01+09:00"}))
CASES.append(("moon_dawn", {"body": "moon", "datetime_value": "2026-12-31T07:00:00+09:00"}))
CASES.append(("moon_noon", {"body": "moon", "datetime_value": "2026-12-31T12:00:00+09:00"}))
CASES.append(("moon_sunset", {"body": "moon", "datetime_value": "2026-12-31T15:38:01+09:00"}))
CASES.append(("small_radius", CASES[2][1] | {"latitude": 35.4549, "longitude": 139.6314, "radius_m": 500}))
CASES.append(("outside_area", CASES[2][1] | {"latitude": 0, "longitude": 0, "radius_m": 500}))
CASES.append(("wide_pool", CASES[2][1] | {"limit": 50}))

def stats(values):
    return {"min": min(values), "mean": statistics.mean(values), "max": max(values)} if values else None

def metrics(data):
    rows = data["results"]
    scores = [r["score"]["total_score"] for r in rows]
    landmarks = [r["landmark"]["landmark_id"] for r in rows]
    points = [(r["candidate"]["projected_east_m"], r["candidate"]["projected_north_m"]) for r in rows]
    distances = [math.dist(a, b) for i, a in enumerate(points) for b in points[i + 1:]]
    out = {"count": len(rows), "score": stats(scores), "pair_distance_m": stats(distances)}
    out["landmark_count"] = len(set(landmarks))
    out["concentration"] = max((landmarks.count(x) for x in set(landmarks)), default=0) / len(landmarks) if landmarks else None
    return out

def main():
    ShootingSearchService._get_weather = lambda self, when: None
    repeats = max(2, int(sys.argv[2])) if len(sys.argv) > 2 else 3
    started = time.perf_counter()
    with TestClient(app) as client:
        report = {"startup_ms": (time.perf_counter() - started) * 1000, "weather": "disabled", "cases": {}}
        for name, overrides in CASES:
            request = BASE | overrides
            samples = []
            for _ in range(repeats):
                tick = time.perf_counter()
                response = client.post("/api/shooting/search", json=request)
                elapsed = (time.perf_counter() - tick) * 1000
                response.raise_for_status()
                samples.append({"ms": elapsed, "response": response.json()})
            warm = [s["ms"] for s in samples[1:]]
            case = {"request": request, "samples": samples, "metrics": metrics(samples[-1]["response"])}
            case["warm_p50_ms"] = statistics.median(warm)
            case["warm_p95_ms"] = sorted(warm)[math.ceil(0.95 * len(warm)) - 1]
            report["cases"][name] = case
            report["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            Path(sys.argv[1]).write_text(json.dumps(report, ensure_ascii=False, indent=2))
            print(name, case["metrics"], flush=True)

if __name__ == "__main__":
    main()
