"""Diagnose missing DEM pixels along Yokohama sightlines, offline by default."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from pyproj import Transformer
import requests
import shapely as sh
from shapely.ops import polygonize_full

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/cache/photocycle_coast_yokohama.json"
QUERY = ('[out:json][timeout:40];way["natural"="coastline"]'
         '(35.414,139.59,35.496,139.69);out geom;')
GRID = Transformer.from_crs(4326, 6677, always_xy=True).transform
PIXEL_GRID = Transformer.from_crs(3857, 6677, always_xy=True).transform


def harbor(data):
    """Select only the connected harbor face, preserving islands as holes."""
    if data.get("remark") or not data.get("elements"):
        raise ValueError("Incomplete coastline response")
    area = sh.box(*GRID(139.61, 35.43), *GRID(139.67, 35.48))
    edges = [area.boundary]
    for way in data["elements"]:
        if way["tags"].get("natural") != "coastline":
            raise ValueError("Unexpected way")
        line = sh.LineString([GRID(p["lon"], p["lat"]) for p in way["geometry"]])
        edges.append(line.intersection(area))
    faces, *errors = polygonize_full(sh.union_all(edges))
    if any(not g.is_empty for g in errors):
        raise ValueError("Broken coastline")
    seed = sh.Point(GRID(139.659, 35.456))
    inland = sh.Point(GRID(139.62, 35.45))
    for face in faces.geoms:
        if face.contains(seed) and not face.covers(inland) and face.is_valid:
            return face
    raise ValueError("Cannot separate harbor and mainland")


def corners(repo, lat, lon):
    x, y = repo._transformer.transform(lon, lat)
    t = repo._transform
    col = np.floor((x - t.c) / t.a - 0.5).astype(int)
    row = np.floor((y - t.f) / t.e - 0.5).astype(int)
    r = (row[:, None] + [0, 0, 1, 1]).ravel()
    c = (col[:, None] + [0, 1, 0, 1]).ravel()
    if ((r < 0) | (c < 0) | (r >= repo._height) | (c >= repo._width)).any():
        raise ValueError("Profile outside DEM, cannot attribute missing pixels")
    return r, c


def offshore_only(repo, lat, lon, offshore):
    """A sample qualifies only if every missing corner is offshore."""
    r, c = corners(repo, lat, lon)
    missing = repo._codes[r, c] == 0
    if getattr(repo, '_relief', None) is not None:
        missing &= ~np.isfinite(repo._relief[0, r, c])
    x, y = repo._transform @ (c + 0.5, r + 0.5)
    water = sh.contains_xy(offshore, *PIXEL_GRID(x, y))
    return (missing.reshape(-1, 4).any(axis=1)
            & (~missing | water).reshape(-1, 4).all(axis=1))


def missing_pixels(repo, lat, lon):
    r, c = corners(repo, lat, lon)
    gap = repo._codes[r, c] == 0
    if getattr(repo, '_relief', None) is not None:
        gap &= ~np.isfinite(repo._relief[0, r, c])
    return set(zip(r[gap].tolist(), c[gap].tolist()))


def classify(repo, pixels, sea, margin=5):
    if not pixels:
        return 0, 0, 0
    row, col = np.asarray(sorted(pixels)).T
    x, y = repo._transform @ (col + 0.5, row + 0.5)
    points = sh.points(*PIXEL_GRID(x, y))
    if not sh.contains(sh.box(*GRID(139.61, 35.43), *GRID(139.67, 35.48)), points).all():
        raise ValueError("Profile outside coastline study area")
    near = sh.distance(sea.boundary, points) <= margin
    water = sh.contains(sea, points)
    return tuple(int(mask.sum()) for mask in (water & ~near, near, ~water & ~near))


def audit(sea):
    from fastapi.testclient import TestClient
    from unittest.mock import patch
    from src.main import app

    query = dict(latitude=35.4549, longitude=139.6314, radius_m=2000,
                 datetime_value="2026-12-29T16:00:00+09:00", body="sun", limit=50)
    with TestClient(app) as client, patch.object(app.state.shooting_service, "weather", None):
        repo = app.state.dem_repository
        print('relief enabled', repo._relief is not None)
        original = repo.terrain_bounds
        pixels = set()
        offshore = sea.buffer(-5)
        sh.prepare(offshore)

        def observe(lat, lon):
            lo, hi = original(lat, lon)
            bad = np.isnan(lo)
            if bad.any():
                pixels.update(missing_pixels(repo, lat[bad], lon[bad]))
                # Optimistic sensitivity test only. Ignore these samples even
                # if a valid neighboring pixel could obscure the line of sight.
                if optimistic:
                    clear = offshore_only(repo, lat[bad], lon[bad], offshore)
                    idx = np.flatnonzero(bad)[clear]
                    lo[idx] = hi[idx] = -1e6
            return lo, hi

        def post(endpoint, body):
            response = client.post("/api/shooting/" + endpoint, json=body)
            response.raise_for_status()
            return response.json()["results"] if endpoint == "search" else response.json()

        def pair(item):
            return item["candidate"]["candidate_id"], item["landmark"]["landmark_id"]

        rows = post("search", query)
        if not rows:
            raise RuntimeError("No baseline pairs")
        retained = {pair(r) for r in post("search", dict(query, include_terrain=True))}
        print("baseline", len(rows), "terrain", len(retained))
        print("candidate landmark retained unknown optimistic_unknown harbor boundary other")
        for row in rows:
            candidate, landmark = pair(row)
            pixels.clear()
            def evaluate():
                return post("evaluate", dict(
                    candidate_id=candidate, landmark_id=landmark, include_terrain=True,
                    body=query["body"], datetime_value=query["datetime_value"],
                ))
            with patch.object(repo, "terrain_bounds", observe):
                optimistic = False
                result = evaluate()
                optimistic = True
                best = evaluate()
            print(candidate[:8], landmark, pair(row) in retained,
                  result["celestial_visibility"]["unknown_fraction"],
                  best["celestial_visibility"]["unknown_fraction"],
                  *classify(repo, pixels, sea))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Fetch uncached coastline")
    args = parser.parse_args()
    if args.fetch and not CACHE.exists():
        response = requests.post(
            "https://overpass-api.de/api/interpreter", data={"data": QUERY},
            headers={"User-Agent": "PhotoCycle/1.0 (https://github.com/hayato472/PhotoCycle)"},
            timeout=55,
        )
        response.raise_for_status()
        harbor(response.json())
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        with CACHE.open("xb") as target:
            target.write(response.content)
    raw = CACHE.read_bytes()
    data = json.loads(raw)
    print("© OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright")
    print(data["osm3s"]["timestamp_osm_base"], hashlib.sha256(raw).hexdigest())
    audit(harbor(data))


if __name__ == "__main__":
    main()
