"""Run from the project root with saved local GBFS and Yokohama data."""
from dataclasses import asdict

from fastapi import FastAPI
from fastapi.testclient import TestClient

import validate_integrated_routing as data
from src.controller.routing_controller import configure_routing, router


def main():
    now = data.get_reference_time()
    env = data.BenchmarkEnvironment(data.load_payloads(), now)
    try:
        app = FastAPI()
        app.include_router(router)
        app.state.bikeshare_service = env.service
        configure_routing(app, data.DATA / "processed/routing")
        stations = {p: data.load_stations(p) for p in data.PROVIDERS}
        cases = data.build_queries(data.load_candidates(), stations)["station_to_candidate"][:20]
        assert len(cases) == 20
        count = 0
        with TestClient(app) as client:
            assert not client.get("/api/routing/status").json()["ready"]
            for origin, destination, _ in cases:
                query = dict(origin=asdict(origin["point"]), destination=asdict(destination["point"]),
                             departure_at_utc=now.isoformat())
                response = client.post("/api/routing/search", json=query)
                assert response.status_code == 200, response.text[:200]
                body = response.json()
                assert body["origin"] == query["origin"]
                assert body["destination"] == query["destination"]
                routes = list(body["bikeshare_routes"])
                if body["walking_route"]:
                    routes.append(body["walking_route"])
                for route in routes:
                    assert all(s["network_path"] for s in route["segments"])
                    assert route["estimated_duration_seconds"] >= 0
                count += len(routes)
            assert client.get("/api/routing/status").json()["ready"]
        assert count and env.request_count() == 4
        print(f"HTTP validation passed: {len(cases)} queries, {count} routes, 4 mock requests")
    finally:
        env.close()


if __name__ == "__main__":
    main()
