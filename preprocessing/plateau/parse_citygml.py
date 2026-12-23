from pathlib import Path
import xml.etree.ElementTree as ET
from collections import Counter
import json
import math
import argparse

from config import (
    DEFAULT_MESH_CODE,
    SOURCE_CRS,
    get_citygml_path,
    get_output_path,
    create_output_directories
)

ROOT_DIR = Path(__file__).resolve().parents[2]

INPUT_DIR = ROOT_DIR / "data/raw/plateau/extracted/bldg"
OUTPUT_DIR = ROOT_DIR / "data/processed/buildings"

NS = {
    "gml": "http://www.opengis.net/gml",
    "core": "http://www.opengis.net/citygml/2.0",
    "bldg": "http://www.opengis.net/citygml/building/2.0"
}

GML_ID = f"{{{NS['gml']}}}id"
BUILDING_TAG = f"{{{NS['bldg']}}}Building"


def parse_ring(ring):

    pos_list = ring.find("gml:posList", NS)

    if pos_list is None or not pos_list.text:
        raise ValueError("posList not found")

    values = list(map(float, pos_list.text.split()))

    if len(values) % 3 != 0:
        raise ValueError("Invalid coordinate count")

    coordinates = [
        values[i:i + 3]
        for i in range(0, len(values), 3)
    ]

    if not all(math.isfinite(v) for v in values):
        raise ValueError("Non-finite coordinate")

    if len(coordinates) < 4:
        raise ValueError("Too few ring coordinates")

    if coordinates[0] != coordinates[-1]:
        raise ValueError("Ring is not closed")

    return coordinates


def parse_polygon(polygon):

    exterior = polygon.find(
        "gml:exterior/gml:LinearRing", NS
    )

    if exterior is None:
        raise ValueError("Exterior ring not found")

    interiors = polygon.findall(
        "gml:interior/gml:LinearRing", NS
    )

    return {
        "exterior": parse_ring(exterior),
        "interiors": [
            parse_ring(ring) for ring in interiors
        ]
    }


def parse_height(value):

    if value is None:
        return None

    height = float(value)

    if not math.isfinite(height) or height < 0:
        return None

    return height


def collect_lod1_polygons(element):

    polygons = []

    # Prefer geometry defined directly on this object.
    lod1 = element.find("bldg:lod1Solid", NS)

    if lod1 is not None:

        for polygon in lod1.findall(
            ".//gml:Polygon", NS
        ):
            polygons.append(
                parse_polygon(polygon)
            )

    if polygons:
        return polygons

    # Search nested BuildingPart objects.
    parts = element.findall(
        "bldg:consistsOfBuildingPart/bldg:BuildingPart",
        NS
    )

    for part in parts:

        part_polygons = collect_lod1_polygons(part)

        if not part_polygons:
            raise ValueError(
                "BuildingPart has no supported LOD1 geometry: "
                + str(part.get(GML_ID))
            )

        polygons.extend(part_polygons)

    return polygons


def parse_building(element):

    building_id = element.get(GML_ID)

    name = element.findtext(
        "gml:name", namespaces=NS
    )

    height = element.findtext(
        "bldg:measuredHeight", namespaces=NS
    )

    polygons = collect_lod1_polygons(element)

    return {
        "id": building_id,
        "name": name,
        "height": parse_height(height),
        "lod": 1,
        "polygons": polygons
    }
def parse_citygml(input_path):

    buildings = []
    counts = Counter()
    errors = []

    for event, element in ET.iterparse(
        input_path, events=("end",)
    ):

        if element.tag != BUILDING_TAG:
            continue

        counts["total"] += 1

        try:
            building = parse_building(element)

            if building["polygons"]:

                buildings.append(building)
                counts["success"] += 1

                counts["polygons"] += len(
                    building["polygons"]
                )

            else:
                counts["no_geometry"] += 1

        except ValueError as error:

            counts["failed"] += 1

            errors.append({
                "id": element.get(GML_ID),
                "error": str(error)
            })

        element.clear()

    return buildings, counts, errors


def main():

    parser = argparse.ArgumentParser(
        description="Parse PLATEAU LOD1 geometry"
    )

    parser.add_argument(
        "--mesh",
        default=DEFAULT_MESH_CODE,
        help="Target mesh code"
    )

    args = parser.parse_args()

    mesh_code = args.mesh

    input_path = get_citygml_path(mesh_code)

    output_path = get_output_path(
        mesh_code,
        "lod1.json"
    )

    if not input_path.is_file():
        raise FileNotFoundError(input_path)

    create_output_directories()

    print("=== LOD1 parsing ===")
    print("Mesh:", mesh_code)
    print("Input:", input_path)

    buildings, statistics, errors = parse_citygml(
        input_path
    )

    output = {
        "mesh_code": mesh_code,
        "source_crs": SOURCE_CRS,
        "coordinate_order": [
            "latitude",
            "longitude",
            "height"
        ],
        "lod": 1,
        "statistics": dict(statistics),
        "errors": errors,
        "buildings": buildings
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

    print("\n=== Parse result ===")

    for key, value in statistics.items():
        print(f"{key}: {value}")

    print("\nErrors:", len(errors))

    for error in errors[:5]:
        print(error)

    print("Output:", output_path)


if __name__ == "__main__":
    main()