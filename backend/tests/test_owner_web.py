from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.owner_web import attach_frontend


def test_owner_web(tmp_path):
    api = FastAPI()

    @api.get("/api/health")
    def health():
        return {"status": "ok"}

    (tmp_path / "index.html").write_text("PhotoCycle")
    (tmp_path / "worker.js").write_text("worker")
    with TestClient(attach_frontend(api, tmp_path)) as client:
        assert client.get("/").text == "PhotoCycle"
        assert client.get("/plan/123", headers={"accept": "text/html"}).text == "PhotoCycle"
        assert client.get("/worker.js").text == "worker"
        assert client.get("/api/health").json() == {"status": "ok"}
        for path in ("/api", "/api/unknown", "/missing.js", "/.env"):
            assert client.get(path, headers={"accept": "text/html"}).status_code == 404
