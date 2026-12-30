"""Load a verified local OSM road network; no network access at runtime."""
import hashlib
import json
from pathlib import Path

from src.algorithm.routing.road_network import RoadNetwork
from src.model.routing import TravelMode


class RoadNetworkUnavailableError(RuntimeError):
    pass


def load_road_network(directory: Path, mode: TravelMode) -> RoadNetwork:
    mode = TravelMode(mode)
    directory = Path(directory)
    graph_path = directory / f"{mode.value}.graphml"
    metadata_path = directory / f"{mode.value}.json"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata["schema_version"] != 1 or metadata["mode"] != mode.value:
            raise ValueError("Invalid road metadata")
        if metadata["size_bytes"] != graph_path.stat().st_size:
            raise ValueError("Road graph size mismatch")
        with graph_path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if digest != metadata["sha256"]:
            raise ValueError("Road graph checksum mismatch")
        import osmnx as ox
        graph = ox.io.load_graphml(graph_path)
        if (graph.number_of_nodes() != metadata["node_count"]
                or graph.number_of_edges() != metadata["edge_count"]):
            raise ValueError("Road graph count mismatch")
        downloaded = metadata["download_bbox"]
        coverage = metadata["coverage_bbox"]
        if not (len(downloaded) == len(coverage) == 4
                and downloaded[0] <= coverage[0] < coverage[2] <= downloaded[2]
                and downloaded[1] <= coverage[1] < coverage[3] <= downloaded[3]):
            raise ValueError("Road coverage metadata mismatch")
        return RoadNetwork(graph, mode, coverage_bbox=tuple(coverage))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise RoadNetworkUnavailableError(f"Road network unavailable: {mode.value}") from exc
