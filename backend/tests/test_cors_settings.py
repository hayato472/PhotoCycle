"""Tests for CORS configuration."""

import subprocess
import sys
import os

from src.config.settings import Settings


def test_empty_cors_origins():

    settings = Settings(
        cors_allowed_origins="",
    )

    assert settings.resolved_cors_origins == []


def test_multiple_cors_origins():

    settings = Settings(
        cors_allowed_origins=(
            "http://localhost:5173,"
            "https://example.com"
        ),
    )

    assert settings.resolved_cors_origins == [
        "http://localhost:5173",
        "https://example.com",
    ]


def test_cors_normalization():

    settings = Settings(
        cors_allowed_origins=(
            " https://example.com/ ,"
            "https://example.com,"
            ","
            "http://localhost:5173 "
        ),
    )

    assert settings.resolved_cors_origins == [
        "https://example.com",
        "http://localhost:5173",
    ]


def test_application_cors():

    script = """
from fastapi.testclient import TestClient
from src.main import app

client = TestClient(app)

allowed = client.options(
    "/api/health",
    headers={
        "Origin": "https://example.com",
        "Access-Control-Request-Method": "GET",
    },
)

assert allowed.status_code == 200
assert allowed.headers["access-control-allow-origin"] == (
    "https://example.com"
)

denied = client.options(
    "/api/health",
    headers={
        "Origin": "https://untrusted.example",
        "Access-Control-Request-Method": "GET",
    },
)

assert denied.status_code == 400
assert "access-control-allow-origin" not in denied.headers
"""

    environment = os.environ.copy()

    environment["CORS_ALLOWED_ORIGINS"] = (
        "https://example.com"
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr