"""Prepare local walk/bike OSM networks for the initial Yokohama region."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import osmnx as ox

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from src.algorithm.routing.road_network import RoadNetwork
from src.model.routing import TravelMode

# (west, south, east, north): pad the candidate region for detours.
DOWNLOAD_BBOX = (139.605, 35.425, 139.675, 35.485)
COVERAGE_BBOX = (139.615, 35.435, 139.665, 35.475)


def prepare(mode: TravelMode, output: Path):
    graph_path = output / f"{mode.value}.graphml"
    meta_path = output / f"{mode.value}.json"
    if graph_path.exists() or meta_path.exists():
        raise FileExistsError(f"Existing dataset: {mode.value}; choose new output directory")
    graph = ox.graph.graph_from_bbox(DOWNLOAD_BBOX, network_type=mode.value,
                                     simplify=False, retain_all=True,
                                     truncate_by_edge=True)
    RoadNetwork(graph, mode, coverage_bbox=COVERAGE_BBOX)
    with TemporaryDirectory(dir=output) as temporary:
        temp_graph = Path(temporary) / graph_path.name
        temp_meta = Path(temporary) / meta_path.name
        ox.io.save_graphml(graph, temp_graph)
        with temp_graph.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        metadata = {
            "schema_version": 1, "mode": mode.value,
            "source": "OpenStreetMap contributors via Overpass API",
            "license": "ODbL 1.0", "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "osmnx_version": ox.__version__, "download_bbox": DOWNLOAD_BBOX,
            "coverage_bbox": COVERAGE_BBOX, "node_count": graph.number_of_nodes(),
            "edge_count": graph.number_of_edges(), "size_bytes": temp_graph.stat().st_size,
            "sha256": digest,
        }
        temp_meta.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        temp_graph.replace(graph_path)
        temp_meta.replace(meta_path)
    print(json.dumps(metadata, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["walk", "bike", "all"], default="all")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/routing")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(ROOT / "data/cache/routing/overpass")
    ox.settings.requests_timeout = 90
    ox.settings.log_console = True
    modes = tuple(TravelMode) if args.mode == "all" else (TravelMode(args.mode),)
    for mode in modes:
        prepare(mode, args.output)


if __name__ == "__main__":
    main()
