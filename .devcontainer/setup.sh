#!/usr/bin/env bash

set -e

cd "$(dirname "$0")/.."

echo "Setting up PhotoCycle backend..."

cd backend

python3.12 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

deactivate

if [ ! -f .env ]; then
    cp .env.example .env
fi

echo "Setting up PhotoCycle frontend..."

cd ../frontend

npm ci

if [ ! -f .env ]; then
    cp .env.example .env
fi

echo "PhotoCycle setup completed!"