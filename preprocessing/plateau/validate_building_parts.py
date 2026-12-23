from collections import Counter
import argparse
import xml.etree.ElementTree as ET
import json

from config import (
    DEFAULT_MESH_CODE,
    get_citygml_path,
    get_output_path,
    create_output_directories
)


NS = {
    "gml": "http://www.opengis.net/gml",
    "bldg": "http://www.opengis.net/citygml/building/2.0"
}

GML_ID = f"{{{NS['gml']}}}id"
BUILDING_TAG = f"{{{NS['bldg']}}}Building"


def has_lod1(element):

    return element.find(
        "bldg:lod1Solid", NS
    ) is not None


def has_lod2(element):

    return element.find(
        "bldg:lod2Solid", NS
    ) is not None


def get_parts(element):

    return element.findall(
        "bldg:consistsOfBuildingPart/bldg:BuildingPart",
        NS
    )


def inspect_parts(element):

    parts = get_parts(element)

    if not parts:

        return [{
            "id": element.get(GML_ID),
            "lod1": has_lod1(element),
            "lod2": has_lod2(element)
        }]

    results = []

    for part in parts:
        results.extend(inspect_parts(part))

    return results


def has_mixed_geometry(element):

    parts = get_parts(element)

    if not parts:
        return False

    if has_lod1(element) or has_lod2(element):
        return True

    return any(
        has_mixed_geometry(part)
        for part in parts
    )


def main():

    parser = argparse.ArgumentParser(
        description="Validate BuildingPart coverage"
    )

    parser.add_argument(
        "--mesh",
        default=DEFAULT_MESH_CODE
    )

    args = parser.parse_args()
    mesh_code = args.mesh

    create_output_directories()

    gml_path = get_citygml_path(mesh_code)

    report_path = get_output_path(
        mesh_code,
        "building_parts_report.json"
    )

    if not gml_path.is_file():
        raise FileNotFoundError(gml_path)

    counts = Counter({
        "buildings_total": 0,
        "buildings_without_parts": 0,
        "buildings_with_parts": 0,
        "parts_total": 0,
        "parts_with_lod2": 0,
        "buildings_no_part_lod2": 0,
        "buildings_complete_part_lod2": 0,
        "buildings_partial_part_lod2": 0,
        "parent_geometry_with_parts": 0
    })

    incomplete = []
    complete = []
    no_part_lod2 = []
    mixed_parent_geometry = []

    for event, building in ET.iterparse(
        gml_path,
        events=("end",)
    ):

        if building.tag != BUILDING_TAG:
            continue

        counts["buildings_total"] += 1

        parts = get_parts(building)

        if not parts:

            counts["buildings_without_parts"] += 1

            building.clear()
            continue

        counts["buildings_with_parts"] += 1

        part_results = inspect_parts(building)

        lod2_count = sum(
            part["lod2"]
            for part in part_results
        )

        counts["parts_total"] += len(part_results)
        counts["parts_with_lod2"] += lod2_count

        record = {
            "building_id": building.get(GML_ID),
            "name": building.findtext(
                "gml:name",
                namespaces=NS
            ),
            "parent_lod1": has_lod1(building),
            "parent_lod2": has_lod2(building),
            "parts_total": len(part_results),
            "parts_with_lod2": lod2_count,
            "parts": part_results
        }

        if has_mixed_geometry(building):

            mixed_parent_geometry.append(record)

            counts["parent_geometry_with_parts"] += 1

        if lod2_count == 0:

            counts["buildings_no_part_lod2"] += 1

            no_part_lod2.append(record)

        elif lod2_count == len(part_results):

            counts["buildings_complete_part_lod2"] += 1

            complete.append(record)

        else:

            counts["buildings_partial_part_lod2"] += 1

            incomplete.append(record)

        building.clear()

    unsafe_lod2_ids = sorted({
        record["building_id"]
        for record in (
            incomplete
            + no_part_lod2
            + mixed_parent_geometry
        )
        if record["building_id"] is not None
    })

    report = {
        "mesh_code": mesh_code,
        "statistics": dict(counts),
        "complete": complete,
        "incomplete": incomplete,
        "no_part_lod2": no_part_lod2,
        "parent_geometry_with_parts": mixed_parent_geometry,
        "unsafe_lod2_building_ids": unsafe_lod2_ids
    }

    with report_path.open(
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            report,
            f,
            ensure_ascii=False,
            indent=2
        )

    print("=== BuildingPart validation ===")
    print("Mesh:", mesh_code)

    for key, value in counts.items():
        print(f"{key}: {value}")

    print("\n=== Incomplete LOD2 buildings ===")

    for record in incomplete[:10]:
        print(record)

    print("\n=== Parent geometry with parts ===")

    for record in mixed_parent_geometry[:10]:
        print(record)

    print("\nIncomplete buildings:", len(incomplete))

    print(
        "Buildings without part LOD2:",
        len(no_part_lod2)
    )

    print(
        "Unsafe LOD2 candidates:",
        len(unsafe_lod2_ids)
    )

    print("Report:", report_path)


if __name__ == "__main__":
    main()