from pathlib import Path
from collections import Counter
import xml.etree.ElementTree as ET


ROOT_DIR = Path(__file__).resolve().parents[2]

GML_PATH = (
    ROOT_DIR
    / "data/raw/plateau/extracted/bldg"
    / "53391540_bldg_6697_op.gml"
)

NS = {
    "gml": "http://www.opengis.net/gml",
    "core": "http://www.opengis.net/citygml/2.0",
    "bldg": "http://www.opengis.net/citygml/building/2.0"
}


def inspect_citygml():
    counts = Counter()
    named_buildings = []
    sample_buildings = []
    coordinate_systems = set()
    namespaces = set()

    context = ET.iterparse(
        GML_PATH,
        events=("start", "end", "start-ns")
    )

    for event, element in context:

        if event == "start-ns":
            namespaces.add(element)
            continue

        if event == "start":
            srs = element.get("srsName")

            if srs:
                coordinate_systems.add(srs)

            continue

        if element.tag == f"{{{NS['bldg']}}}Building":

            counts["buildings"] += 1

            building_id = element.get(
                f"{{{NS['gml']}}}id"
            )

            name = element.findtext(
                "gml:name", namespaces=NS
            )

            height = element.findtext(
                "bldg:measuredHeight", namespaces=NS
            )

            has_lod1 = any(
                node.tag.split("}")[-1].startswith("lod1")
                for node in element.iter()
            )

            has_lod2 = any(
                node.tag.split("}")[-1].startswith("lod2")
                for node in element.iter()
            )

            if has_lod1:
                counts["lod1"] += 1

            if has_lod2:
                counts["lod2"] += 1

            if height is not None:
                counts["height"] += 1

            if name:
                counts["name"] += 1

                named_buildings.append({
                    "name": name,
                    "height": height,
                    "id": building_id
                })

            if len(sample_buildings) < 5:
                sample_buildings.append({
                    "id": building_id,
                    "name": name,
                    "height": height,
                    "lod1": has_lod1,
                    "lod2": has_lod2
                })

            element.clear()

    print("=== Namespaces ===")
    for prefix, uri in sorted(namespaces):
        print(prefix, uri)

    print("\n=== Coordinate systems ===")
    for srs in sorted(coordinate_systems):
        print(srs)

    print("\n=== Building statistics ===")
    print("Total buildings:", counts["buildings"])
    print("LOD1 buildings:", counts["lod1"])
    print("LOD2 buildings:", counts["lod2"])
    print("Buildings with height:", counts["height"])
    print("Buildings with name:", counts["name"])

    print("\n=== Sample buildings ===")
    for building in sample_buildings:
        print(building)

    print("\n=== Named buildings (first 30) ===")
    for building in named_buildings[:30]:
        print(building)


if __name__ == "__main__":
    inspect_citygml()