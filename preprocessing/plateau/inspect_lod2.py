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
    "bldg": "http://www.opengis.net/citygml/building/2.0",
    "xlink": "http://www.w3.org/1999/xlink"
}

GML_ID = f"{{{NS['gml']}}}id"
XLINK_HREF = f"{{{NS['xlink']}}}href"
BUILDING_TAG = f"{{{NS['bldg']}}}Building"


def local_name(tag):

    return tag.split("}")[-1]


def main():

    counts = Counter()
    reference_types = Counter()
    references = set()
    id_types = {}

    landmark = None

    for event, element in ET.iterparse(
        GML_PATH, events=("end",)
    ):

        element_id = element.get(GML_ID)

        if element_id:
            id_types[element_id] = local_name(
                element.tag
            )

        if element.tag != BUILDING_TAG:
            continue

        counts["buildings_total"] += 1

        lod2_solids = element.findall(
            ".//bldg:lod2Solid", NS
        )

        lod2_surfaces = element.findall(
            ".//bldg:lod2MultiSurface", NS
        )

        if lod2_solids or lod2_surfaces:
            counts["buildings_with_lod2"] += 1

        counts["lod2_solids"] += len(
            lod2_solids
        )

        counts["lod2_multi_surfaces"] += len(
            lod2_surfaces
        )

        for solid in lod2_solids:

            polygons = solid.findall(
                ".//gml:Polygon", NS
            )

            counts["inline_solid_polygons"] += len(
                polygons
            )

            for node in solid.iter():

                href = node.get(XLINK_HREF)

                if href:

                    counts["solid_xlinks"] += 1

                    reference_types[
                        local_name(node.tag)
                    ] += 1

                    references.add(href)

        for surface in lod2_surfaces:

            polygons = surface.findall(
                ".//gml:Polygon", NS
            )

            counts["inline_surface_polygons"] += len(
                polygons
            )

            for node in surface.iter():

                if node.get(XLINK_HREF):
                    counts["surface_xlinks"] += 1

        name = element.findtext(
            "gml:name", namespaces=NS
        )

        if name == "横浜ランドマークタワー":

            landmark = {
                "id": element.get(GML_ID),
                "name": name,
                "lod2_solids": len(lod2_solids),
                "lod2_multi_surfaces": len(
                    lod2_surfaces
                ),
                "solid_polygons": sum(
                    len(s.findall(".//gml:Polygon", NS))
                    for s in lod2_solids
                ),
                "surface_polygons": sum(
                    len(s.findall(".//gml:Polygon", NS))
                    for s in lod2_surfaces
                ),
                "solid_xlinks": sum(
                    1
                    for s in lod2_solids
                    for node in s.iter()
                    if node.get(XLINK_HREF)
                )
            }

        element.clear()

    target_types = Counter()
    unresolved = []
    external = []

    for href in sorted(references):

        if not href.startswith("#"):
            external.append(href)
            continue

        target_id = href[1:]

        if target_id in id_types:
            target_types[
                id_types[target_id]
            ] += 1
        else:
            unresolved.append(href)

    print("=== LOD2 statistics ===")

    for key, value in counts.items():
        print(f"{key}: {value}")

    print("\n=== XLink element types ===")

    for key, value in reference_types.items():
        print(f"{key}: {value}")

    print("\n=== XLink target types ===")

    for key, value in target_types.items():
        print(f"{key}: {value}")

    print("\n=== Reference resolution ===")

    print("Unique references:", len(references))
    print("Resolved:", sum(target_types.values()))
    print("Unresolved:", len(unresolved))
    print("External:", len(external))

    print("\nUnresolved examples:", unresolved[:5])
    print("External examples:", external[:5])

    print("\n=== Landmark Tower ===")
    print(landmark)


if __name__ == "__main__":
    main()