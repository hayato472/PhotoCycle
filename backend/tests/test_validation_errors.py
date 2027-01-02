import pytest
from fastapi.testclient import TestClient
from src.main import app

@pytest.mark.parametrize("payload", [
    '{"station_radius_m": 1e999}',
    '{"station_radius_m": -1e999}',
    '{"station_radius_m": NaN}',
    '{"unknown": {"values": [1e999, NaN]}}',
])
def test_nonfinite_validation_errors_are_json(payload):
    response = TestClient(app).post("/api/routing/search", content=payload, headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)

def test_finite_validation_error_keeps_detail():
    response = TestClient(app).post("/api/routing/search", json={"station_radius_m": -1})
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert any(e["loc"] == ["body", "station_radius_m"] and e["input"] == -1 for e in errors)


def test_nested_nonfinite_input_is_stringified():
    payload = '{"unknown":{"values":[1e999,-1e999,NaN,3.5]}}'
    response = TestClient(app).post("/api/routing/search", content=payload, headers={"content-type": "application/json"})
    error = next(e for e in response.json()["detail"] if e["loc"] == ["body", "unknown"])
    assert response.status_code == 422
    assert error["input"] == {"values": ["inf", "-inf", "nan", 3.5]}
