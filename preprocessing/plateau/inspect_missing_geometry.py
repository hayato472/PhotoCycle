from pathlib import Path
from collections import Counter
import xml.etree.ElementTree as ET
import json


ROOT_DIR = Path(__file__).resolve().parents[2]

GML_PATH = (
    ROOT_DIR
    / "data/raw/plateau/extracted/bldg"
    / "53391540_bldg_6697_op.gml"
)

JSON_PATH = (
    ROOT_DIR
    / "data/processed/buildings"
    / "53391540_lod1.json"
)

NS = {
    "gml": "http://www.opengis.net/gml",
    "bldg": "http://www.opengis.net/citygml/building/2.0",
    "xlink": "http://www.w3.org/1999/xlink"
}

GML_ID = f"{{{NS['gml']}}}id"
XLINK_HREF = f"{{{NS['xlink']}}}href"
BUILDING_TAG = f"{{{NS['bldg']}}}Building"


def main():

    with JSON_PATH.open(encoding="utf-8") as f:
        data = json.load(f)

    parsed_ids = {
        building["id"]
        for building in data["buildings"]
    }

    missing_count = 0

    for event, element in ET.iterparse(
        GML_PATH, events=("end",)
    ):

        if element.tag != BUILDING_TAG:
            continue

        building_id = element.get(GML_ID)

        if building_id in parsed_ids:
            element.clear()
            continue

        missing_count += 1

        print(f"\n=== Missing building {missing_count} ===")

        print("ID:", building_id)

        print(
            "Name:",
            element.findtext(
                "gml:name", namespaces=NS
            )
        )

        print(
            "Height:",
            element.findtext(
                "bldg:measuredHeight",
                namespaces=NS
            )
        )

        print("\nDirect child elements:")

        for child in element:
            print(" ", child.tag.split("}")[-1])

        counts = Counter(
            node.tag.split("}")[-1]
            for node in element.iter()
        )

        print("\nGeometry statistics:")

        for tag in [
            "BuildingPart",
            "lod1Solid",
            "lod1MultiSurface",
            "lod2Solid",
            "lod2MultiSurface",
            "Solid",
            "CompositeSurface",
            "MultiSurface",
            "Polygon",
            "LinearRing",
            "posList",
            "pos"
        ]:
            print(f"  {tag}: {counts[tag]}")

        references = [
            node.get(XLINK_HREF)
            for node in element.iter()
            if node.get(XLINK_HREF)
        ]

        print("\nXLink references:", len(references))

        for reference in references[:10]:
            print(" ", reference)

        element.clear()

    print("\n=== Summary ===")
    print("Parsed buildings:", len(parsed_ids))
    print("Missing buildings:", missing_count)


if __name__ == "__main__":
    main()