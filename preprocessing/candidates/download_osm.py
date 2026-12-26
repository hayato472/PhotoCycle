from pathlib import Path
from datetime import datetime, timezone
import json
import time

import osmnx as ox


ROOT = Path(__file__).resolve().parents[2]

OUTPUT_DIR = ROOT / "data/raw/osm"
CACHE_DIR = ROOT / "data/cache/osm"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

SOUTH = 35.440
NORTH = 35.470
WEST = 139.620
EAST = 139.660

# OSMnx 2.x bbox order:
# left, bottom, right, top
BBOX = (WEST, SOUTH, EAST, NORTH)

ox.settings.use_cache = True
ox.settings.cache_folder = str(CACHE_DIR)
ox.settings.requests_timeout = 180
ox.settings.log_console = True

QUERIES = {
    "pedestrian_paths": {
        "highway": [
            "footway",
            "path",
            "pedestrian",
            "living_street",
            "steps",
        ],
    },
    "public_spaces": {
        "leisure": [
            "park",
            "garden",
            "recreation_ground",
        ],
        "place": "square",
    },
    "viewpoints": {
        "tourism": [
            "viewpoint",
            "attraction",
        ],
    },
    "water": {
        "natural": "water",
        "waterway": "riverbank",
    },
    "buildings": {
        "building": True,
    },
}


def main():
    started = time.perf_counter()
    summary = {}

    for name, tags in QUERIES.items():

        print("\n" + "=" * 65)
        print("Dataset:", name)
        print("=" * 65)

        gdf = ox.features_from_bbox(
            BBOX,
            tags,
        )

        if gdf.empty:
            raise RuntimeError(
                f"No features returned: {name}"
            )

        gdf = gdf.to_crs("EPSG:4326")
        gdf = gdf.reset_index()

        output = OUTPUT_DIR / f"{name}.parquet"

        gdf.to_parquet(
            output,
            index=False,
        )

        geometry_counts = {
            str(key): int(value)
            for key, value in
            gdf.geometry.geom_type.value_counts().items()
        }

        summary[name] = {
            "features": len(gdf),
            "geometry_types": geometry_counts,
            "invalid_geometries": int(
                (~gdf.geometry.is_valid).sum()
            ),
            "size_bytes": output.stat().st_size,
            "file": output.name,
            "tags": tags,
        }

        print("Features:", len(gdf))
        print("Geometry:", geometry_counts)
        print("Saved:", output)

    metadata = {
        "provider": "OpenStreetMap contributors",
        "license": "ODbL-1.0",
        "attribution_url":
            "https://www.openstreetmap.org/copyright",
        "downloaded_at":
            datetime.now(timezone.utc).isoformat(),
        "osmnx_version": ox.__version__,
        "bbox": {
            "south": SOUTH,
            "north": NORTH,
            "west": WEST,
            "east": EAST,
        },
        "datasets": summary,
    }

    manifest = OUTPUT_DIR / "download_manifest.json"

    manifest.write_text(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 65)
    print("OSM DOWNLOAD SUMMARY")
    print("=" * 65)

    for name, info in summary.items():
        print(
            f"{name:25s}",
            f"{info['features']:7d} features",
        )

    print(
        "Elapsed:",
        round(time.perf_counter() - started, 2),
        "seconds",
    )

    print("PASS: OSM download completed")


if __name__ == "__main__":
    main()
