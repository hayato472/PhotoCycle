"""Serve PhotoCycle frontend and API together."""

import os
from pathlib import Path

from src.main import app as api
from src.owner_web import attach_frontend


ROOT_DIR = Path(__file__).resolve().parents[2]

frontend_dir = Path(
    os.environ.get(
        "FRONTEND_DIST_DIR",
        "/app/web",
    )
).resolve()

app = attach_frontend(api, frontend_dir)
