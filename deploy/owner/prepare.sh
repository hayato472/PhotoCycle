#!/usr/bin/env bash
# Only prepare a local, reviewable build context. Never submit here.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
stage=$(mktemp -d)
echo "Local staging directory: $stage"
git archive HEAD frontend | tar -x -C "$stage"
git archive HEAD backend/src backend/requirements.txt Dockerfile cloudbuild.yaml | tar -x -C "$stage"
cd "$stage"
python - <<'PY'
from pathlib import Path

for p in Path(".").rglob("*"):
    if p.is_symlink():
        raise SystemExit(f"Unexpected symlink: {p}")
    if p.name == ".env.example":
        p.unlink()
    elif p.name.startswith(".env") or p.suffix in {".key",".pem",".p12",".bsp",".npz",".tif",".graphml",".parquet",".bin"} or p.name in {".npmrc","node_modules","dist","__pycache__"}:
        raise SystemExit(f"Review unexpected path: {p}")

docker = Path("Dockerfile")
source = docker.read_text()
copy = "COPY --chown=photocycle:photocycle " + chr(92) + chr(10) + "    data /app/data"
if source.count(copy) != 1 or source.count("src.main:app") != 1:
    raise SystemExit("Dockerfile changed; review before preparing")
if not Path("backend/src/owner_app.py").is_file():
    raise SystemExit("Commit the owner preview files first")
ui = """FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/ ./
ENV VITE_API_BASE_URL=/api
RUN npm ci && npm run build && test -s dist/index.html

"""
source = source.replace(copy, "COPY --from=ui /ui/dist/ /app/web/")
docker.write_text(ui + source.replace("src.main:app","src.owner_app:app").rstrip() + chr(10))
cfg = Path("cloudbuild.yaml")
config = cfg.read_text()
if "_TAG: initial" not in config or "photocycle-builder@" not in config:
    raise SystemExit("Review build config")
cfg.write_text(config.replace("_TAG: initial", "_TAG: owner-smoke").replace("photocycle-backend:", "photocycle-owner-smoke:"))
Path(".gcloudignore").write_text(".git/\\n**/.env*\\n".replace(chr(92)+"n",chr(10)))
print("No runtime data directory:", not Path("data").exists())
print("Inspect all staged files before any upload. No build submitted.")
PY
