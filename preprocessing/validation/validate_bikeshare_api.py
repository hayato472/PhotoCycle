"""Exercise real FastAPI routes with saved GBFS feeds and a fixed clock."""

import json
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient
from numpy import percentile

from benchmark_bikeshare_service import (
    ROOT, BenchmarkEnvironment, get_reference_time, load_payloads,
)
from src.main import app
from src.service.bikeshare_service import BikeShareService

BASE = "/api/bikeshare"
NEAR = BASE + "/stations/nearby"
CANDIDATE = "5b2154e06a7bdcb7119d8514"
OUTPUT = ROOT / "data/cache/bikeshare/performance/api.json"


def check(http, env):
    assert http.get(BASE + "/status").json()["ready"]
    assert len(http.get(BASE + "/providers").json()["providers"]) == 2
    assert env.request_count() == 0
    candidate = app.state.candidate_service.get_candidate(CANDIDATE)
    point = dict(latitude=candidate.latitude, longitude=candidate.longitude)
    started = perf_counter()
    first = http.get(NEAR, params=point)
    cold_ms = (perf_counter() - started) * 1000
    assert first.status_code == 200 and env.request_count() == 4
    data = first.json()
    assert not data["partial"] and data["count"] > 0
    assert sum(p["station_count"] for p in data["providers"]) == 22315
    item = data["stations"][0]
    provider, station = item["station"]["station_key"].split(":", 1)
    detail = http.get(f"{BASE}/stations/{provider}/{station}").json()
    assert detail["station"] == item["station"]
    assert detail["availability"] == item["availability"]
    path = f"{BASE}/candidates/{CANDIDATE}/nearby"
    assert http.get(path).json() == dict(data, candidate_id=CANDIDATE)
    assert http.get(NEAR, params=dict(latitude=0, longitude=0)).json()["count"] == 0
    p95 = {}
    for purpose in ("all", "rent", "return"):
        params = dict(point, purpose=purpose)
        times = []
        reference = http.get(NEAR, params=params).json()
        assert reference["count"] > 0
        for _ in range(100):
            started = perf_counter()
            response = http.get(NEAR, params=params)
            times.append((perf_counter() - started) * 1000)
            assert response.status_code == 200 and response.json() == reference
        p95[purpose] = float(percentile(times, 95))
    assert env.request_count() == 4

    env.clock.advance(61)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda _: http.get(NEAR, params=point), range(16)))
    assert all(r.status_code == 200 and r.json() == results[0].json() for r in results)
    assert env.request_count() == 8
    env.failures.update(env.payloads)
    env.clock.advance(901)
    fallback = http.get(NEAR, params=point).json()
    assert fallback["partial"] and fallback["count"] > 0
    assert all(row["availability"]["freshness"] == "expired" for row in fallback["stations"])
    for purpose in ("rent", "return"):
        assert http.get(NEAR, params=dict(point, purpose=purpose)).json()["count"] == 0
    assert env.request_count() == 12
    env.failures.clear()
    env.clock.advance(61)
    recovered = http.get(NEAR, params=point).json()
    assert not recovered["partial"] and env.request_count() == 16
    return dict(cold_ms=cold_ms, cached_p95_ms=p95, concurrent_requests=16,
                mock_requests=env.request_count(), expired_fallback=True, recovered=True)


def main():
    if not __debug__:
        raise RuntimeError("Run validation with assertions enabled")
    env = BenchmarkEnvironment(load_payloads(), get_reference_time())
    try:
        with (
            patch("src.main.GBFSClient", return_value=env.client),
            patch("src.main.BikeShareRepository", return_value=env.repository),
            patch("src.main.BikeShareService", side_effect=lambda **kw: BikeShareService(now=env.now, **kw)),
            patch.object(env.client, "close", wraps=env.client.close) as close,
            TestClient(app) as http,
        ):
            report = check(http, env)
        close.assert_called_once_with()
        assert app.state.bikeshare_service is None
        report["target_met"] = max(report["cached_p95_ms"].values()) <= 50
        text = json.dumps(report, indent=2, allow_nan=False)
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(text + "\n", encoding="utf-8")
        print(text)
        assert report["target_met"]
    finally:
        env.close()


if __name__ == "__main__":
    main()
