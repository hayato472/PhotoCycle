from pathlib import Path
from collections import Counter
import json


ROOT_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = ROOT_DIR / "data/processed/buildings"

LOD1_PATH = DATA_DIR / "53391540_lod1.json"
LOD2_PATH = DATA_DIR / "53391540_lod2.json"


def load_json(path):

    with path.open(encoding="utf-8") as f:
        return json.load(f)


def main():

    lod1 = load_json(LOD1_PATH)
    lod2 = load_json(LOD2_PATH)

    lod1_buildings = lod1["buildings"]
    lod2_buildings = lod2["buildings"]

    lod1_ids = Counter(
        b["id"] for b in lod1_buildings
    )

    lod2_ids = Counter(
        b["id"] for b in lod2_buildings
    )

    lod1_polygons = sum(
        len(b["polygons"])
        for b in lod1_buildings
    )

    lod2_polygons = sum(
        len(b["polygons"])
        for b in lod2_buildings
    )

    duplicate_lod1 = [
        k for k, v in lod1_ids.items()
        if v > 1
    ]

    duplicate_lod2 = [
        k for k, v in lod2_ids.items()
        if v > 1
    ]

    unmatched = set(lod2_ids) - set(lod1_ids)

    empty_lod2 = [
        b["id"]
        for b in lod2_buildings
        if not b["polygons"]
    ]

    print("=== LOD1 ===")
    print("Buildings:", len(lod1_buildings))
    print("Polygons:", lod1_polygons)
    print("Duplicate IDs:", len(duplicate_lod1))

    print("\n=== LOD2 ===")
    print("Buildings:", len(lod2_buildings))
    print("Polygons:", lod2_polygons)
    print("Duplicate IDs:", len(duplicate_lod2))
    print("Empty geometries:", len(empty_lod2))
    print("Parse errors:", len(lod2["errors"]))

    print("\n=== ID matching ===")
    print(
        "Matched:",
        len(set(lod1_ids) & set(lod2_ids))
    )
    print("Unmatched:", len(unmatched))

    print("\n=== Landmark Tower ===")

    for buildings in [
        lod1_buildings,
        lod2_buildings
    ]:

        for building in buildings:

            if building["name"] == "横浜ランドマークタワー":

                print({
                    "id": building["id"],
                    "lod": building["lod"],
                    "polygons": len(
                        building["polygons"]
                    )
                })

    checks = {
        "LOD1 building count": len(lod1_buildings) == 601,
        "LOD1 polygon count": lod1_polygons == 7131,
        "LOD2 building count": len(lod2_buildings) == 152,
        "LOD2 polygon count": lod2_polygons == 13464,
        "LOD1 unique IDs": not duplicate_lod1,
        "LOD2 unique IDs": not duplicate_lod2,
        "Valid IDs": None not in lod1_ids and None not in lod2_ids,
        "All LOD2 IDs matched": not unmatched,
        "No empty LOD2 geometry": not empty_lod2,
        "No parse errors": not lod2["errors"]
    }

    print("\n=== Validation ===")

    for name, passed in checks.items():

        result = "PASS" if passed else "FAIL"

        print(f"{name}: {result}")

    if not all(checks.values()):
        raise SystemExit("Validation failed")

    print("\nOverall result: PASS")


if __name__ == "__main__":
    main()