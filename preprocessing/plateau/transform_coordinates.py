from pathlib import Path
import json

import numpy as np
import argparse

from config import (
    DEFAULT_MESH_CODE,
    get_output_path,
    create_output_directories
)
from pyproj import Transformer


ROOT_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = ROOT_DIR / "data/processed/buildings"

from config import (
    SOURCE_HORIZONTAL_CRS as SOURCE_CRS,
    TARGET_HORIZONTAL_CRS as TARGET_CRS,
    ORIGIN_LATITUDE as ORIGIN_LAT,
    ORIGIN_LONGITUDE as ORIGIN_LON,
    ORIGIN_HEIGHT
)


transformer = Transformer.from_crs(
    SOURCE_CRS,
    TARGET_CRS,
    always_xy=True
)

origin_x, origin_y = transformer.transform(
    ORIGIN_LON,
    ORIGIN_LAT
)


def transform_ring(ring):

    coordinates = np.asarray(
        ring, dtype=np.float64
    )

    latitudes = coordinates[:, 0]
    longitudes = coordinates[:, 1]
    heights = coordinates[:, 2]

    east, north = transformer.transform(
        longitudes,
        latitudes,
        errcheck=True
    )

    result = np.column_stack([
        east - origin_x,
        north - origin_y,
        heights - ORIGIN_HEIGHT
    ])

    if not np.isfinite(result).all():
        raise ValueError("Invalid transformed coordinates")

    return result.tolist()


def transform_polygon(polygon):

    return {
        "exterior": transform_ring(
            polygon["exterior"]
        ),
        "interiors": [
            transform_ring(ring)
            for ring in polygon["interiors"]
        ]
    }


def transform_building(building):

    return {
        **building,
        "polygons": [
            transform_polygon(polygon)
            for polygon in building["polygons"]
        ]
    }


def main():

    parser = argparse.ArgumentParser(
        description="Transform PLATEAU coordinates"
    )

    parser.add_argument(
        "--mesh",
        default=DEFAULT_MESH_CODE
    )

    parser.add_argument(
        "--lod",
        type=int,
        choices=[1, 2],
        default=1
    )

    args = parser.parse_args()

    mesh_code = args.mesh
    lod = args.lod

    create_output_directories()

    input_path = get_output_path(
        mesh_code,
        f"lod{lod}.json"
    )

    output_path = get_output_path(
        mesh_code,
        f"lod{lod}_local.json"
    )

    with input_path.open(
        encoding="utf-8"
    ) as f:
        data = json.load(f)

        source_crs = data.get(
        "source_crs",
        data.get("crs")
    )

    if source_crs != "EPSG:6697":
        raise ValueError("Unexpected source CRS")

    if data["coordinate_order"] != [
        "latitude", "longitude", "height"
    ]:
        raise ValueError("Unexpected coordinate order")
    buildings = [
        transform_building(building)
        for building in data["buildings"]
    ]

    minimum = np.full(3, np.inf)
    maximum = np.full(3, -np.inf)

    for building in buildings:
        for polygon in building["polygons"]:

            rings = [
                polygon["exterior"],
                *polygon["interiors"]
            ]

            for ring in rings:

                coordinates = np.asarray(ring)

                minimum = np.minimum(
                    minimum,
                    coordinates.min(axis=0)
                )

                maximum = np.maximum(
                    maximum,
                    coordinates.max(axis=0)
                )

    if not buildings:
        raise ValueError("No buildings found")

    result = {
        **data,
        "horizontal_crs": TARGET_CRS,
        "coordinate_system": "local_projected",
        "coordinate_order": [
            "east", "north", "up"
        ],
        "coordinate_unit": "metre",
        "origin": {
            "latitude": ORIGIN_LAT,
            "longitude": ORIGIN_LON,
            "height": ORIGIN_HEIGHT,
            "projected_east": origin_x,
            "projected_north": origin_y
        },
        "bounds": {
            "min": minimum.tolist(),
            "max": maximum.tolist()
        },
        "buildings": buildings
    }

    with output_path.open(
        "w", encoding="utf-8"
    ) as f:
        json.dump(
            result,
            f,
            ensure_ascii=False,
            separators=(",", ":")
        )

    print("=== Coordinate transformation ===")
    print("Buildings:", len(buildings))
    print("Horizontal CRS:", TARGET_CRS)
    print("Origin:", origin_x, origin_y)

    print("\n=== Local coordinate bounds ===")
    print("Minimum:", minimum)
    print("Maximum:", maximum)
    print("Extent (m):", maximum - minimum)

    print("\n=== Sample coordinates ===")

    print(
        "Before:",
        data["buildings"][0]["polygons"][0]
        ["exterior"][:3]
    )

    print(
        "After:",
        buildings[0]["polygons"][0]
        ["exterior"][:3]
    )

    print("\nOutput:", output_path)


if __name__ == "__main__":
    main()