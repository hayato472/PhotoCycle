"""Build optional road caches offline from verified local GraphML files."""
from argparse import ArgumentParser
from pathlib import Path

from src.model.routing import TravelMode
from src.repository.road_network_repository import load_road_network


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path("data/processed/routing"))
    args = parser.parse_args()
    for mode in (TravelMode.WALK, TravelMode.BIKE):
        count = load_road_network(args.directory, mode, rebuild_cache=True).node_count
        print(mode.value, count, "nodes")


if __name__ == "__main__":
    main()
