import hashlib
import json
from pathlib import Path

import geopandas as gpd
import numpy as np

from shapely import (
    polygons,
    union_all,
    make_valid,
)
from shapely.affinity import translate
from shapely.geometry import box


ROOT = Path(__file__).resolve().parents[2]

MESH_PATH = (
    ROOT / "data/processed/buildings"
    / "yokohama_hybrid_mesh.npz"
)

REPORT_PATH = (
    ROOT / "data/processed/buildings"
    / "yokohama_hybrid_report.json"
)

OSM_PATH = (
    ROOT / "data/raw/osm/buildings.parquet"
)

OUTPUT_PATH = (
    ROOT / "data/processed/landmarks"
    / "landmarks.json"
)

METADATA_PATH = (
    ROOT / "data/metadata/landmarks.json"
)

TARGETS = [
    (
        "landmark_tower",
        "横浜ランドマークタワー",
        "way", 64891750,
    ),
    (
        "intercontinental_hotel",
        "ヨコハマ グランド インターコンチネンタル ホテル",
        "way", 57932445,
    ),
    (
        "cosmo_clock_21",
        "コスモクロック21",
        "way", 363854124,
    ),
    (
        "red_brick_warehouse_1",
        "横浜赤レンガ倉庫1号館",
        "way", 72998303,
    ),
    (
        "red_brick_warehouse_2",
        "横浜赤レンガ倉庫2号館",
        "way", 72998296,
    ),
    (
        "marine_tower",
        "横浜マリンタワー",
        "way", 319050351,
    ),
    (
        "yokohama_customs",
        "横浜税関",
        "relation", 12432999,
    ),
    (
        "kanagawa_prefectural_office",
        "神奈川県庁本庁舎",
        "relation", 1317667,
    ),
    (
        "port_opening_memorial",
        "横浜市開港記念会館",
        "relation", 12430576,
    ),
    (
        "world_porters",
        "横浜ワールドポーターズ",
        "way", 72665070,
    ),
    (
        "yokohama_museum_of_art",
        "横浜美術館",
        "way", 36213480,
    ),
]

KNOWN_BUILDINGS = {
    "landmark_tower":
        "bldg_69a627f6-25ba-4713-9051-02756aad1fcc",
    "yokohama_customs":
        "bldg_6bf2a8d8-55ff-49ce-8137-d9f9c8c490aa",
    "yokohama_museum_of_art":
        "bldg_9f8d2aae-e08e-46db-8f27-acf1a25c0708",
}
MANUAL_BUILDINGS = {
    "intercontinental_hotel":
        "bldg_c093e09a-37ea-4a19-ba14-cf690d6b622e",

    "marine_tower":
        "bldg_fb40be02-1492-42c7-bf12-ac44329d4585",
}

COSMO_MESH_PATH = (
    OUTPUT_PATH.parent / "cosmo_clock_21.npz"
)

COSMO_METADATA_PATH = (
    METADATA_PATH.parent / "cosmo_clock_21.json"
)

def sha256(path):

    with path.open("rb") as file:
        return hashlib.file_digest(
            file, "sha256"
        ).hexdigest()


def build_face_index(face_building_indices, count):

    order = np.argsort(
        face_building_indices,
        kind="stable",
    )

    counts = np.bincount(
        face_building_indices,
        minlength=count,
    )

    offsets = np.concatenate(
        ([0], np.cumsum(counts))
    )

    return order, offsets


def horizontal_projection(triangles):

    xy = triangles[:, :, :2]

    first = xy[:, 1] - xy[:, 0]
    second = xy[:, 2] - xy[:, 0]

    area2 = np.abs(
        first[:, 0] * second[:, 1]
        - first[:, 1] * second[:, 0]
    )

    xy = xy[area2 > 1e-8]

    if len(xy) == 0:
        return None

    geometry = union_all(polygons(xy))

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    if geometry.is_empty or geometry.area <= 0:
        return None

    return geometry


def main():

    report = json.loads(
        REPORT_PATH.read_text(encoding="utf-8")
    )

    origin = report["origin"]

    origin_east = origin["projected_east"]
    origin_north = origin["projected_north"]

    osm = gpd.read_parquet(OSM_PATH)
    osm = osm.to_crs(6677)

    with np.load(
        MESH_PATH,
        allow_pickle=False,
    ) as mesh:

        vertices = mesh["vertices"]
        faces = mesh["faces"]
        building_ids = mesh["building_ids"]
        building_lods = mesh["building_lods"]

        face_building_indices = (
            mesh["face_building_indices"]
        )

        order, offsets = build_face_index(
            face_building_indices,
            len(building_ids),
        )

        # Building bounding boxes
        minimum = np.full(
            (len(building_ids), 3),
            np.inf,
        )

        maximum = np.full(
            (len(building_ids), 3),
            -np.inf,
        )

        for corner in range(3):

            points = vertices[faces[:, corner]]

            np.minimum.at(
                minimum,
                face_building_indices,
                points,
            )

            np.maximum.at(
                maximum,
                face_building_indices,
                points,
            )

        results = []

        for landmark_id, name, element, osm_id in TARGETS:

            rows = osm[
                (osm["element"] == element)
                & (osm["id"] == osm_id)
            ]

            if len(rows) != 1:
                raise ValueError(
                    f"OSM feature not unique: {landmark_id}"
                )

            row = rows.iloc[0]

            geometry = translate(
                row.geometry,
                xoff=-origin_east,
                yoff=-origin_north,
            )

            if not geometry.is_valid:
                geometry = make_valid(geometry)

            if geometry.is_empty or geometry.area <= 0:
                raise ValueError(
                    f"Invalid OSM geometry: {landmark_id}"
                )

            x1, y1, x2, y2 = geometry.bounds

            nearby = np.flatnonzero(
                (maximum[:, 0] >= x1)
                & (minimum[:, 0] <= x2)
                & (maximum[:, 1] >= y1)
                & (minimum[:, 1] <= y2)
            )

            matches = []

            for index in nearby:

                bounds = box(
                    minimum[index, 0],
                    minimum[index, 1],
                    maximum[index, 0],
                    maximum[index, 1],
                )

                if not bounds.intersects(geometry):
                    continue

                face_indices = order[
                    offsets[index]:offsets[index + 1]
                ]

                triangles = vertices[
                    faces[face_indices]
                ]

                footprint = horizontal_projection(
                    triangles
                )

                if footprint is None:
                    continue

                intersection = geometry.intersection(
                    footprint
                ).area

                if intersection <= 0:
                    continue

                union = (
                    geometry.area
                    + footprint.area
                    - intersection
                )

                iou = intersection / union

                osm_coverage = (
                    intersection / geometry.area
                )

                plateau_coverage = (
                    intersection / footprint.area
                )

                matches.append({
                    "building_id": str(
                        building_ids[index]
                    ),
                    "lod": int(
                        building_lods[index]
                    ),
                    "iou": float(iou),
                    "osm_coverage": float(
                        osm_coverage
                    ),
                    "plateau_coverage": float(
                        plateau_coverage
                    ),
                    "intersection_area_m2": float(
                        intersection
                    ),
                    "bounds_min": minimum[
                        index
                    ].tolist(),
                    "bounds_max": maximum[
                        index
                    ].tolist(),
                    "height_m": float(
                        maximum[index, 2]
                        - minimum[index, 2]
                    ),
                })

            matches.sort(
                key=lambda item: item["iou"],
                reverse=True,
            )

            best = matches[0] if matches else None

            expected = KNOWN_BUILDINGS.get(
                landmark_id
            )

            status = "unmatched"
            selected = None

            if best is not None:

                if expected is not None:

                    known = next(
                        (
                            item for item in matches
                            if item["building_id"] == expected
                        ),
                        None,
                    )

                    if (
                        known is not None
                        and known["iou"] >= 0.20
                    ):
                        selected = known
                        status = "known_id_match"
                    else:
                        status = "review_required"

                elif (
                    best["iou"] >= 0.60
                    and best["osm_coverage"] >= 0.70
                    and best["plateau_coverage"] >= 0.70
                ):

                    second_iou = (
                        matches[1]["iou"]
                        if len(matches) > 1
                        else 0.0
                    )

                    if best["iou"] - second_iou >= 0.15:
                        selected = best
                        status = "strong_spatial_match"
                    else:
                        status = "review_required"

                else:
                    status = "review_required"


            # Individually reviewed PLATEAU models.
            if landmark_id in MANUAL_BUILDINGS:

                expected_id = MANUAL_BUILDINGS[
                    landmark_id
                ]

                selected = next(
                    (
                        item for item in matches
                        if item["building_id"] == expected_id
                    ),
                    None,
                )

                if selected is None:
                    raise ValueError(
                        f"Manual building not found: "
                        f"{landmark_id}"
                    )

                status = "manual_geometry_match"

            # Dedicated synthetic Ferris wheel model.
            if landmark_id == "cosmo_clock_21":

                cosmo_metadata = json.loads(
                    COSMO_METADATA_PATH.read_text(
                        encoding="utf-8"
                    )
                )

                if (
                    sha256(COSMO_MESH_PATH)
                    != cosmo_metadata["file"]["sha256"]
                ):
                    raise ValueError(
                        "Cosmo Clock checksum mismatch"
                    )

                if cosmo_metadata["origin"] != origin:
                    raise ValueError(
                        "Cosmo Clock origin mismatch"
                    )

                if (
                    cosmo_metadata["horizontal_crs"]
                    != "EPSG:6677"
                ):
                    raise ValueError(
                        "Cosmo Clock CRS mismatch"
                    )

                statistics = cosmo_metadata[
                    "statistics"
                ]

                selected = {
                    "building_id": None,
                    "lod": None,
                    "geometry_source": "synthetic_geometry",
                    "geometry_verified": False,
                    "mesh_file": COSMO_MESH_PATH.name,
                    "mesh_sha256": sha256(
                        COSMO_MESH_PATH
                    ),
                    "iou": None,
                    "osm_coverage": None,
                    "plateau_coverage": None,
                    "bounds_min": statistics["bounds_min"],
                    "bounds_max": statistics["bounds_max"],
                    "height_m": (
                        statistics["bounds_max"][2]
                        - statistics["bounds_min"][2]
                    ),
                }

                status = "synthetic_geometry_match"

            elif selected is not None:

                selected = {
                    **selected,
                    "geometry_source": "plateau",
                }


            results.append({
                "landmark_id": landmark_id,
                "name": name,
                "osm_element": element,
                "osm_id": osm_id,
                "status": status,
                "selected": selected,
                "candidates": matches[:10],
            })

            print(f"\n{name}")
            print("Status:", status)

            for match in matches[:3]:

                print(
                    match["building_id"],
                    "LOD:", match["lod"],
                    "IoU:", round(match["iou"], 3),
                    "OSM:", round(
                        match["osm_coverage"], 3
                    ),
                    "PLATEAU:", round(
                        match["plateau_coverage"], 3
                    ),
                    "Height:", round(
                        match["height_m"], 2
                    ),
                )

        accepted = [
            item for item in results
            if item["selected"] is not None
        ]

        selected_ids = [
            item["selected"]["building_id"]
            for item in accepted
            if item["selected"]["building_id"] is not None
        ]

        if len(selected_ids) != len(set(selected_ids)):
            raise ValueError(
                "Duplicate selected building IDs"
            )

        output = {
            "horizontal_crs": "EPSG:6677",
            "origin": origin,
            "landmarks": results,
        }

        OUTPUT_PATH.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        OUTPUT_PATH.write_text(
            json.dumps(
                output,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        metadata = {
            "source": [
                "PLATEAU",
                "OpenStreetMap",
                "GSI DEM5A",
                "synthetic_geometry",
            ],

            "plateau_count": len(selected_ids),

            "synthetic_count": sum(
                item["status"] == "synthetic_geometry_match"
                for item in accepted
            ),

            "manual_match_count": sum(
                item["status"] == "manual_geometry_match"
                for item in accepted
            ),

            "synthetic_mesh_sha256": sha256(
                COSMO_MESH_PATH
            ),
            "mesh_sha256": sha256(MESH_PATH),
            "osm_sha256": sha256(OSM_PATH),
            "output_sha256": sha256(OUTPUT_PATH),
            "target_count": len(results),
            "accepted_count": len(accepted),
            "review_count": (
                len(results) - len(accepted)
            ),
            "geometry_method":
                "union_of_projected_mesh_triangles",
            "manual_geometry_verified": False,
        }

        METADATA_PATH.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        METADATA_PATH.write_text(
            json.dumps(
                metadata,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        print("\n=== Summary ===")
        print("Targets:", len(results))
        print("Accepted:", len(accepted))
        print("Review:", len(results) - len(accepted))
        print("Output:", OUTPUT_PATH)
        print("Metadata:", METADATA_PATH)

        print("\nPASS: Landmark generation")


if __name__ == "__main__":
    main()