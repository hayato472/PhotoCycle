"""Load a verified local OSM road network; no network access at runtime."""
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from src.algorithm.routing.road_network import RoadNetwork
from src.model.routing import TravelMode


class RoadNetworkUnavailableError(RuntimeError):
    pass


def _write_cache(path, digest, graph):
    # Preserve iteration order, isolated nodes and parallel edges.
    payload = json.dumps({
        "source": digest,
        "nodes": [(n, d.get("x"), d.get("y")) for n, d in graph.nodes(data=True)],
        "edges": [(u, v, d["length"]) for u, v, d in graph.edges(data=True)],
    }, separators=(",", ":"), allow_nan=False).encode()
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(hashlib.sha256(payload).digest())
            tmp.write(payload)
            tmp.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _read_cache(path, digest, metadata):
    try:
        with path.open("rb") as source:
            checksum = source.read(32)
            payload = source.read()
        if hashlib.sha256(payload).digest() != checksum:
            return None
        data = json.loads(payload)
        if (data["source"] != digest or len(data["nodes"]) != metadata["node_count"]
                or len(data["edges"]) != metadata["edge_count"]):
            return None
        return data
    except (OSError, ValueError, TypeError, KeyError):
        return None


def load_road_network(directory: Path, mode: TravelMode, *, rebuild_cache=False) -> RoadNetwork:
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
        downloaded = metadata["download_bbox"]
        coverage = metadata["coverage_bbox"]
        if not (len(downloaded) == len(coverage) == 4
                and downloaded[0] <= coverage[0] < coverage[2] <= downloaded[2]
                and downloaded[1] <= coverage[1] < coverage[3] <= downloaded[3]):
            raise ValueError("Road coverage metadata mismatch")
        cache = graph_path.with_suffix(".routing-v1.bin")
        records = None if rebuild_cache else _read_cache(cache, digest, metadata)
        if records is not None:
            return RoadNetwork.from_records(records["nodes"], records["edges"], mode,
                                            coverage_bbox=tuple(coverage))
        import osmnx as ox
        graph = ox.io.load_graphml(graph_path)
        if (graph.number_of_nodes() != metadata["node_count"]
                or graph.number_of_edges() != metadata["edge_count"]):
            raise ValueError("Road graph count mismatch")
        network = RoadNetwork(graph, mode, coverage_bbox=tuple(coverage))
        if rebuild_cache:
            _write_cache(cache, digest, graph)
        return network
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise RoadNetworkUnavailableError(f"Road network unavailable: {mode.value}") from exc
