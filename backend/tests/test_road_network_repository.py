import hashlib
import json

import networkx as nx
import osmnx as ox
import pytest

from src.model.routing import GeoPoint, TravelMode
from src.repository.road_network_repository import (
    load_road_network, RoadNetworkUnavailableError,
)


@pytest.fixture
def dataset(tmp_path):
    graph = nx.MultiDiGraph(crs="EPSG:4326", simplified=False)
    graph.add_node(1, x=139.630, y=35.450)
    graph.add_node(2, x=139.631, y=35.450)
    graph.add_edge(1, 2, length=100.0)
    path = tmp_path / "walk.graphml"
    ox.io.save_graphml(graph, path)
    metadata = {
        "schema_version": 1, "mode": "walk", "size_bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "node_count": 2, "edge_count": 1,
        "download_bbox": [139.60, 35.42, 139.68, 35.49],
        "coverage_bbox": [139.61, 35.43, 139.67, 35.48],
    }
    (tmp_path / "walk.json").write_text(json.dumps(metadata))
    return tmp_path


def test_load(dataset):
    engine = load_road_network(dataset, TravelMode.WALK)
    result = engine.route(GeoPoint(35.450, 139.630), GeoPoint(35.450, 139.631))
    assert result.network_distance_m == 100


def test_missing_mode(dataset):
    with pytest.raises(RoadNetworkUnavailableError):
        load_road_network(dataset, TravelMode.BIKE)


@pytest.mark.parametrize("field,value", [("sha256", "bad"), ("size_bytes", 0),
    ("mode", "bike"), ("schema_version", 2), ("node_count", 3), ("edge_count", 2),
    ("coverage_bbox", [0,0,1,1])])
def test_invalid_metadata(dataset, field, value):
    path = dataset / "walk.json"
    metadata = json.loads(path.read_text())
    metadata[field] = value
    path.write_text(json.dumps(metadata))
    with pytest.raises(RoadNetworkUnavailableError):
        load_road_network(dataset, TravelMode.WALK)
