#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"

cd "$ROOT_DIR"

echo "Installing system rendering libraries..."

sudo apt-get update

sudo apt-get install -y \
    libegl1 \
    libegl-mesa0 \
    libgl1 \
    libgl1-mesa-dri \
    libosmesa6 \
    libxcursor1

echo "Installing Python visualization libraries..."

backend/.venv/bin/python -m pip install \
    -r preprocessing/plateau/requirements-visualization.txt

backend/.venv/bin/python -m pip check

echo "Visualization setup completed!"