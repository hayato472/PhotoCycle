from pathlib import Path
from collections import Counter
import xml.etree.ElementTree as ET
import json
import argparse

from config import (
    DEFAULT_MESH_CODE,
    SOURCE_CRS,
    get_citygml_path,
    get_output_path,
    create_output_directories
)
from parse_citygml import parse_polygon, parse_height




NS = {
    "gml": "http://www.opengis.net/gml",
    "bldg": "http://www.opengis.net/citygml/building/2.0",
    "xlink": "http://www.w3.org/1999/xlink"
}

GML_ID = f"{{{NS['gml']}}}id"
XLINK_HREF = f"{{{NS['xlink']}}}href"

BUILDING_TAG = f"{{{NS['bldg']}}}Building"
POLYGON_TAG = f"{{{NS['gml']}}}Polygon"


def build_polygon_index(root):

    index = {}

    for polygon in root.iter(POLYGON_TAG):

        polygon_id = polygon.get(GML_ID)

        if polygon_id:

            if polygon_id in index:
                raise ValueError(
                    f"Duplicate polygon ID: {polygon_id}"
                )

            index[polygon_id] = polygon

    return index


def resolve_lod2_polygons(building, polygon_index):

    solids = building.findall(
        ".//bldg:lod2Solid", NS
    )

    polygons = []
    seen_ids = set()

    for solid in solids:

        members = solid.findall(
            ".//gml:surfaceMember", NS
        )

        for member in members:

            href = member.get(XLINK_HREF)

            if href:

                if not href.startswith("#"):
                    raise ValueError(
                        f"External reference: {href}"
                    )

                polygon_id = href[1:]

                polygon = polygon_index.get(
                    polygon_id
                )

                if polygon is None:
                    raise ValueError(
                        f"Unresolved reference: {href}"
                    )

            else:

                polygon = member.find(
                    "gml:Polygon", NS
                )

                if polygon is None:
                    raise ValueError(
                        "Unsupported surfaceMember"
                    )

                polygon_id = polygon.get(GML_ID)

            if polygon_id in seen_ids:
                continue

            polygons.append(
                parse_polygon(polygon)
            )

            if polygon_id is not None:
                seen_ids.add(polygon_id)

    return polygons


def parse_lod2_building(building, polygon_index):

    polygons = resolve_lod2_polygons(
        building,
        polygon_index
    )

    if not polygons:
        return None

    return {
        "id": building.get(GML_ID),

        "name": building.findtext(
            "gml:name", namespaces=NS
        ),

        "height": parse_height(
            building.findtext(
                "bldg:measuredHeight",
                namespaces=NS
            )
        ),

        "lod": 2,
        "polygons": polygons
    }


def main():

    parser = argparse.ArgumentParser(
        description="Parse PLATEAU LOD2 geometry"
    )

    parser.add_argument(
        "--mesh",
        default=DEFAULT_MESH_CODE
    )

    args = parser.parse_args()

    mesh_code = args.mesh

    input_path = get_citygml_path(mesh_code)

    output_path = get_output_path(
        mesh_code,
        "lod2.json"
    )

    if not input_path.is_file():
        raise FileNotFoundError(input_path)

    create_output_directories()

    print("=== LOD2 parsing ===")
    print("Mesh:", mesh_code)
    print("Loading CityGML...")

    root = ET.parse(input_path).getroot()

    polygon_index = build_polygon_index(root)

    print("Indexed polygons:", len(polygon_index))

    counts = Counter()
    buildings = []
    errors = []

    for building in root.iter(BUILDING_TAG):

        counts["total"] += 1

        if building.find(
            ".//bldg:lod2Solid", NS
        ) is None:

            counts["no_lod2"] += 1
            continue

        counts["lod2_candidates"] += 1

        try:

            result = parse_lod2_building(
                building,
                polygon_index
            )

            if result is None:

                counts["no_geometry"] += 1
                continue

            buildings.append(result)

            counts["success"] += 1

            counts["polygons"] += len(
                result["polygons"]
            )

        except Exception as error:

            counts["failed"] += 1

            errors.append({
                "id": building.get(GML_ID),
                "error": str(error)
            })

    output = {
        "mesh_code": mesh_code,
        "lod": 2,
        "crs": SOURCE_CRS,
        "coordinate_order": [
            "latitude",
            "longitude",
            "height"
        ],
        "buildings": buildings,
        "statistics": dict(counts),
        "errors": errors
    }

    with output_path.open(
        "w", encoding="utf-8"
    ) as f:

        json.dump(
            output,
            f,
            ensure_ascii=False,
            separators=(",", ":")
        )

    print("\n=== LOD2 parse result ===")

    for key, value in counts.items():
        print(f"{key}: {value}")

    print("\nErrors:", len(errors))

    for error in errors[:10]:
        print(error)

    print("\nOutput:", output_path)


if __name__ == "__main__":
    main()