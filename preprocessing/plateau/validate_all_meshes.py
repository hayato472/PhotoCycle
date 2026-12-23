from collections import Counter, defaultdict
import json

import numpy as np

from config import (
    PROCESSED_DIR,
    TARGET_MESH_CODES,
    TARGET_HORIZONTAL_CRS,
    ORIGIN_LATITUDE,
    ORIGIN_LONGITUDE,
    ORIGIN_HEIGHT,
    get_available_mesh_codes,
    get_missing_mesh_codes,
    get_output_path
)

from transform_coordinates import origin_x, origin_y


def load_json(path):

    with path.open(encoding="utf-8") as f:
        return json.load(f)


def require(condition, message):

    if not condition:
        raise ValueError(message)


def validate_mesh(mesh_code):

    npz_path = get_output_path(
        mesh_code, "hybrid_mesh.npz"
    )

    report_path = get_output_path(
        mesh_code, "hybrid_report.json"
    )

    require(
        npz_path.is_file(),
        f"Missing NPZ: {npz_path}"
    )

    require(
        report_path.is_file(),
        f"Missing report: {report_path}"
    )

    report = load_json(report_path)

    require(
        report["mesh_code"] == mesh_code,
        "Mesh code mismatch"
    )

    require(
        report["horizontal_crs"] == TARGET_HORIZONTAL_CRS,
        "Horizontal CRS mismatch"
    )

    require(
        report["coordinate_order"] == [
            "east", "north", "up"
        ],
        "Coordinate order mismatch"
    )

    require(
        report["coordinate_unit"] == "metre",
        "Coordinate unit mismatch"
    )

    expected_origin = {
        "latitude": ORIGIN_LATITUDE,
        "longitude": ORIGIN_LONGITUDE,
        "height": ORIGIN_HEIGHT,
        "projected_east": origin_x,
        "projected_north": origin_y
    }

    for key, expected in expected_origin.items():

        require(
            np.isclose(
                report["origin"][key],
                expected,
                rtol=0,
                atol=1e-8
            ),
            f"Origin mismatch: {key}"
        )

    with np.load(
        npz_path,
        allow_pickle=False
    ) as data:

        vertices = data["vertices"]
        faces = data["faces"]

        face_building_indices = data[
            "face_building_indices"
        ]

        face_lods = data["face_lods"]

        building_ids = data["building_ids"]
        building_lods = data["building_lods"]

    # Validate array shapes

    require(
        vertices.ndim == 2
        and vertices.shape[1] == 3,
        "Invalid vertex shape"
    )

    require(
        faces.ndim == 2
        and faces.shape[1] == 3,
        "Invalid face shape"
    )

    for array in (
        face_building_indices,
        face_lods,
        building_ids,
        building_lods
    ):

        require(
            array.ndim == 1,
            "Invalid metadata array shape"
        )

    # Validate vertex coordinates

    require(
        np.isfinite(vertices).all(),
        "Non-finite vertices"
    )

    # Validate face indices

    require(
        np.issubdtype(faces.dtype, np.integer),
        "Invalid face index dtype"
    )

    if len(faces):

        require(
            faces.min() >= 0,
            "Negative face index"
        )

        require(
            faces.max() < len(vertices),
            "Face index out of range"
        )

    # Validate metadata lengths

    require(
        len(face_building_indices) == len(faces),
        "Face building index length mismatch"
    )

    require(
        len(face_lods) == len(faces),
        "Face LOD length mismatch"
    )

    require(
        len(building_ids) == len(building_lods),
        "Building metadata length mismatch"
    )

    # Validate building IDs

    require(
        len(set(building_ids.tolist()))
        == len(building_ids),
        "Duplicate building IDs within mesh"
    )

    require(
        all(
            isinstance(bid, str)
            and bid.strip()
            and bid != "None"
            for bid in building_ids.tolist()
        ),
        "Invalid building ID"
    )

    # Validate LOD values

    require(
        np.isin(building_lods, [1, 2]).all(),
        "Invalid building LOD"
    )

    require(
        np.isin(face_lods, [1, 2]).all(),
        "Invalid face LOD"
    )

    require(
        np.issubdtype(
            face_building_indices.dtype,
            np.integer
        ),
        "Invalid face building index dtype"
    )

    # Validate face-to-building mapping

    if len(faces):

        require(
            face_building_indices.min() >= 0,
            "Negative building index"
        )

        require(
            face_building_indices.max()
            < len(building_ids),
            "Building index out of range"
        )

        require(
            np.array_equal(
                face_lods,
                building_lods[face_building_indices]
            ),
            "Face and building LOD mismatch"
        )

    face_counts = np.bincount(
        face_building_indices,
        minlength=len(building_ids)
    )

    require(
        np.all(face_counts > 0),
        "Building without faces"
    )

    # Validate report statistics

    stats = report["statistics"]

    require(
        stats["buildings_total"] == len(building_ids),
        "Building count mismatch"
    )

    require(
        stats["lod1_buildings"]
        == int(np.count_nonzero(building_lods == 1)),
        "LOD1 building count mismatch"
    )

    require(
        stats["lod2_buildings"]
        == int(np.count_nonzero(building_lods == 2)),
        "LOD2 building count mismatch"
    )

    require(
        report["vertices"] == len(vertices),
        "Vertex count mismatch"
    )

    require(
        report["triangles"] == len(faces),
        "Triangle count mismatch"
    )

    for lod in (1, 2):

        require(
            stats[f"lod{lod}_triangles"]
            == int(np.count_nonzero(face_lods == lod)),
            f"LOD{lod} triangle count mismatch"
        )

    # Validate coordinate bounds

    if len(vertices):

        bounds = np.array([
            vertices.min(axis=0),
            vertices.max(axis=0)
        ])

        require(
            np.allclose(
                bounds,
                report["bounds"],
                rtol=0,
                atol=1e-6
            ),
            "Coordinate bounds mismatch"
        )

        bounds = bounds.tolist()

    else:

        bounds = None

        require(
            report["bounds"] is None,
            "Invalid empty mesh bounds"
        )

    result = {
        "mesh_code": mesh_code,
        "status": "success",
        "buildings": len(building_ids),
        "lod1_buildings": stats["lod1_buildings"],
        "lod2_buildings": stats["lod2_buildings"],
        "vertices": len(vertices),
        "triangles": len(faces),
        "bounds": bounds,
        "npz_size_bytes": npz_path.stat().st_size
    }

    return result, building_ids.tolist()


def main():

    available = get_available_mesh_codes()
    missing = get_missing_mesh_codes()

    summary = load_json(
        PROCESSED_DIR / "build_summary.json"
    )

    require(
        summary["status"] == "success",
        "Batch processing was not successful"
    )

    require(
        set(summary["requested_meshes"])
        == set(available),
        "Batch mesh coverage mismatch"
    )

    require(
        summary["failed_meshes"] == 0,
        "Batch contains failed meshes"
    )

    counts = Counter()
    building_locations = defaultdict(list)

    results = []
    errors = []

    print("=== Region mesh validation ===")
    print("Available meshes:", len(available))
    print("Missing meshes:", missing)

    for mesh_code in available:

        try:

            result, building_ids = validate_mesh(
                mesh_code
            )

            results.append(result)

            for building_id in building_ids:

                building_locations[
                    building_id
                ].append(mesh_code)

            for key in (
                "buildings",
                "lod1_buildings",
                "lod2_buildings",
                "vertices",
                "triangles",
                "npz_size_bytes"
            ):

                counts[key] += result[key]

            print(
                f"{mesh_code}: PASS "
                f"({result['buildings']} buildings)"
            )

        except Exception as error:

            errors.append({
                "mesh_code": mesh_code,
                "error": str(error)
            })

            print(
                f"{mesh_code}: FAIL: {error}"
            )

    # Detect duplicate building IDs across meshes

    duplicates = [
        {
            "building_id": building_id,
            "meshes": meshes
        }
        for building_id, meshes
        in building_locations.items()
        if len(meshes) > 1
    ]

    # Calculate regional coordinate bounds

    valid_bounds = [
        result["bounds"]
        for result in results
        if result["bounds"] is not None
    ]

    if valid_bounds:

        bounds_array = np.asarray(valid_bounds)

        minimum = bounds_array[:, 0, :].min(axis=0)
        maximum = bounds_array[:, 1, :].max(axis=0)

        region_bounds = {
            "min": minimum.tolist(),
            "max": maximum.tolist(),
            "extent": (maximum - minimum).tolist()
        }

    else:

        region_bounds = None

    # Compare aggregate counts with batch summary

    summary_keys = {
        "buildings": "total_buildings",
        "lod1_buildings": "total_lod1_buildings",
        "lod2_buildings": "total_lod2_buildings",
        "vertices": "total_vertices",
        "triangles": "total_triangles"
    }

    for key, summary_key in summary_keys.items():

        if counts[key] != summary[summary_key]:

            errors.append({
                "stage": "aggregate_validation",
                "error": (
                    f"{key} mismatch: "
                    f"{counts[key]} != "
                    f"{summary[summary_key]}"
                )
            })

    if errors:
        status = "failed"

    elif duplicates:
        status = "duplicates_detected"

    else:
        status = "success"

    report = {
        "status": status,
        "target_meshes": list(TARGET_MESH_CODES),
        "available_meshes": available,
        "missing_meshes": missing,
        "validated_meshes": len(results),
        "statistics": dict(counts),
        "unique_building_ids": len(building_locations),
        "duplicate_building_ids": len(duplicates),
        "duplicates": duplicates,
        "region_bounds": region_bounds,
        "results": results,
        "errors": errors
    }

    report_path = (
        PROCESSED_DIR
        / "region_validation_report.json"
    )

    with report_path.open(
        "w", encoding="utf-8"
    ) as f:

        json.dump(
            report,
            f,
            ensure_ascii=False,
            indent=2
        )

    print("\n=== Region statistics ===")

    for key, value in counts.items():
        print(f"{key}: {value}")

    print(
        "Unique building IDs:",
        len(building_locations)
    )

    print(
        "Duplicate building IDs:",
        len(duplicates)
    )

    print("\n=== Duplicate examples ===")

    for duplicate in duplicates[:10]:
        print(duplicate)

    print("\n=== Region bounds ===")
    print(region_bounds)

    print("\n=== Validation errors ===")

    for error in errors[:10]:
        print(error)

    print("\nStatus:", status)
    print("Report:", report_path)

    if status != "success":
        raise SystemExit(1)


if __name__ == "__main__":
    main()