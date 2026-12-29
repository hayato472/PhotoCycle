"""Validate complete projection bounds using real landmark meshes."""

import json
import math
import sys

from pathlib import Path
from time import perf_counter

import numpy as np


ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(ROOT / "backend"),
)

from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.composition.angular_geometry import (
    direction_to_angles,
)

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    project_world_points,
    world_to_camera,
)

from src.algorithm.composition.triangle_clipping import (
    DEFAULT_NEAR_PLANE,
)

from src.algorithm.composition.landmark_projection_bounds import (
    calculate_landmark_projection_bounds,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)


DISTANCES = (100.0, 300.0, 500.0, 1000.0)

AZIMUTHS = tuple(range(0, 360, 45))

RTOL = 1e-12
ATOL = 1e-14

BATCH_SIZE = 4096


# Three edge midpoints, the centroid,
# and three additional interior points.

BARYCENTRIC_WEIGHTS = np.array([
    [0.5, 0.5, 0.0],
    [0.5, 0.0, 0.5],
    [0.0, 0.5, 0.5],
    [1 / 3, 1 / 3, 1 / 3],
    [0.6, 0.2, 0.2],
    [0.2, 0.6, 0.2],
    [0.2, 0.2, 0.6],
], dtype=np.float64)


def verify_containment(points, bounds):

    bounds = np.asarray(
        bounds,
        dtype=np.float64,
    )

    lower = bounds[:2]
    upper = bounds[2:]

    lower_excess = lower - points
    upper_excess = points - upper

    maximum_excess = max(
        0.0,
        float(lower_excess.max()),
        float(upper_excess.max()),
    )

    lower_tolerance = (
        ATOL + RTOL * np.abs(lower)
    )

    upper_tolerance = (
        ATOL + RTOL * np.abs(upper)
    )

    if (
        np.any(lower_excess > lower_tolerance)
        or np.any(upper_excess > upper_tolerance)
    ):

        raise AssertionError(
            f"Point outside projection bounds: "
            f"excess={maximum_excess}"
        )

    return maximum_excess


def verify_landmark(landmark):

    vertices = landmark.vertices
    faces = landmark.faces

    center = (
        landmark.bounds_min
        + landmark.bounds_max
    ) / 2.0

    referenced_indices = np.unique(
        faces.reshape(-1)
    )

    referenced_vertices = vertices[
        referenced_indices
    ]

    summary = {
        "landmark_id": landmark.landmark_id,
        "name": landmark.name,
        "vertex_count": int(len(vertices)),
        "referenced_vertex_count": int(
            len(referenced_indices)
        ),
        "triangle_count": int(len(faces)),
        "attempted": 0,
        "verified": 0,
        "skipped_inside_bounds": 0,
        "outside_projection_domain": 0,
        "interior_points_checked": 0,
        "vertex_points_checked": 0,
        "max_bounds_difference": 0.0,
        "max_containment_excess": 0.0,
        "bounds_elapsed_ms": 0.0,
        "silhouette_elapsed_ms": 0.0,
        "cases": [],
    }

    for distance in DISTANCES:

        for azimuth in AZIMUTHS:

            summary["attempted"] += 1

            angle = math.radians(azimuth)

            origin = np.array([
                center[0] + distance * math.sin(angle),
                center[1] + distance * math.cos(angle),
                landmark.bounds_min[2] + 1.5,
            ], dtype=np.float64)

            case = {
                "distance_m": distance,
                "observer_azimuth_deg": azimuth,
                "origin": origin.tolist(),
            }

            if np.all(
                (origin[:2] >= landmark.bounds_min[:2])
                & (origin[:2] <= landmark.bounds_max[:2])
            ):

                summary["skipped_inside_bounds"] += 1

                case["status"] = "inside_horizontal_bounds"

                summary["cases"].append(case)

                continue

            camera_azimuth, camera_altitude = (
                direction_to_angles(
                    center - origin
                )
            )

            frame = create_camera_frame(
                origin=origin,
                grid_azimuth_deg=camera_azimuth,
                altitude_deg=camera_altitude,
            )

            camera_coordinates = world_to_camera(
                frame,
                referenced_vertices,
            )

            minimum_depth = float(
                camera_coordinates[:, 2].min()
            )

            case["minimum_forward_depth"] = (
                minimum_depth
            )

            if minimum_depth <= DEFAULT_NEAR_PLANE:

                try:

                    calculate_landmark_projection_bounds(
                        frame,
                        vertices,
                        faces,
                    )

                except ValueError as exc:

                    if "forward projection domain" not in str(exc):
                        raise

                else:

                    raise AssertionError(
                        "Invalid depth was accepted"
                    )

                summary["outside_projection_domain"] += 1

                case["status"] = "outside_projection_domain"

                summary["cases"].append(case)

                continue

            started = perf_counter()

            bounds = calculate_landmark_projection_bounds(
                frame,
                vertices,
                faces,
            )

            bounds_ms = (
                perf_counter() - started
            ) * 1000.0

            started = perf_counter()

            silhouette = build_landmark_silhouette(
                frame,
                vertices,
                faces,
            )

            silhouette_ms = (
                perf_counter() - started
            ) * 1000.0

            if silhouette.is_empty:

                raise AssertionError(
                    "Unexpected empty silhouette"
                )

            if silhouette.near_plane_clipped:

                raise AssertionError(
                    "Unexpected near-plane clipping"
                )

            np.testing.assert_allclose(
                bounds.bounds,
                silhouette.bounds,
                rtol=RTOL,
                atol=ATOL,
                err_msg=(
                    f"{landmark.landmark_id}, "
                    f"distance={distance}, "
                    f"azimuth={azimuth}"
                ),
            )

            difference = float(
                np.max(
                    np.abs(
                        np.asarray(bounds.bounds)
                        - np.asarray(silhouette.bounds)
                    )
                )
            )

            assert bounds.referenced_vertex_count == len(
                referenced_indices
            )

            assert bounds.triangle_count == len(faces)

            np.testing.assert_allclose(
                bounds.minimum_forward_depth,
                minimum_depth,
                rtol=RTOL,
                atol=ATOL,
            )

            projected_vertices = project_world_points(
                frame,
                referenced_vertices,
            )

            maximum_excess = verify_containment(
                projected_vertices,
                bounds.bounds,
            )

            checked = 0

            # Check every triangle without subsampling.

            for start in range(
                0,
                len(faces),
                BATCH_SIZE,
            ):

                batch_faces = faces[
                    start:start + BATCH_SIZE
                ]

                triangles = vertices[
                    batch_faces
                ]

                points = np.einsum(
                    "ki,tij->tkj",
                    BARYCENTRIC_WEIGHTS,
                    triangles,
                ).reshape(-1, 3)

                projected = project_world_points(
                    frame,
                    points,
                )

                excess = verify_containment(
                    projected,
                    bounds.bounds,
                )

                maximum_excess = max(
                    maximum_excess,
                    excess,
                )

                checked += len(points)

            assert checked == (
                len(faces)
                * len(BARYCENTRIC_WEIGHTS)
            )

            summary["verified"] += 1

            summary["interior_points_checked"] += (
                checked
            )

            summary["vertex_points_checked"] += (
                len(referenced_indices)
            )

            summary["max_bounds_difference"] = max(
                summary["max_bounds_difference"],
                difference,
            )

            summary["max_containment_excess"] = max(
                summary["max_containment_excess"],
                maximum_excess,
            )

            summary["bounds_elapsed_ms"] += bounds_ms

            summary["silhouette_elapsed_ms"] += (
                silhouette_ms
            )

            case.update({
                "status": "verified",
                "bounds": list(bounds.bounds),
                "silhouette_bounds": list(
                    silhouette.bounds
                ),
                "bounds_difference": difference,
                "max_containment_excess": maximum_excess,
                "interior_points_checked": checked,
                "bounds_elapsed_ms": bounds_ms,
                "silhouette_elapsed_ms": silhouette_ms,
            })

            summary["cases"].append(case)

    assert summary["attempted"] == (
        summary["verified"]
        + summary["skipped_inside_bounds"]
        + summary["outside_projection_domain"]
    )

    assert summary["verified"] > 0

    print(
        f"PASS: {landmark.landmark_id} "
        f"verified={summary['verified']} "
        f"inside={summary['skipped_inside_bounds']} "
        f"outside={summary['outside_projection_domain']} "
        f"points={summary['interior_points_checked']} "
        f"max_diff={summary['max_bounds_difference']:.3e} "
        f"max_excess={summary['max_containment_excess']:.3e}",
        flush=True,
    )

    return summary


def main():

    started = perf_counter()

    with TestClient(app) as client:

        service = client.app.state.shooting_service

        landmarks = service.landmarks.get_all()

        assert len(landmarks) == 11, (
            f"Unexpected landmark count: {len(landmarks)}"
        )

        summaries = [
            verify_landmark(landmark)
            for landmark in landmarks
        ]

    total = {}

    for key in (
        "attempted",
        "verified",
        "skipped_inside_bounds",
        "outside_projection_domain",
        "interior_points_checked",
        "vertex_points_checked",
        "bounds_elapsed_ms",
        "silhouette_elapsed_ms",
    ):

        total[key] = sum(
            item[key]
            for item in summaries
        )

    for key in (
        "max_bounds_difference",
        "max_containment_excess",
    ):

        total[key] = max(
            item[key]
            for item in summaries
        )

    total["landmark_count"] = len(summaries)

    total["elapsed_seconds"] = (
        perf_counter() - started
    )

    report = {
        "status": "PASS",
        "distances_m": list(DISTANCES),
        "observer_azimuths_deg": list(AZIMUTHS),
        "relative_tolerance": RTOL,
        "absolute_tolerance": ATOL,
        "near_plane": DEFAULT_NEAR_PLANE,
        "barycentric_weights": (
            BARYCENTRIC_WEIGHTS.tolist()
        ),
        "total": total,
        "landmarks": summaries,
    }

    output_dir = (
        ROOT
        / "data"
        / "visualization"
        / "camera_framing"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        output_dir
        / "real_landmark_projection_bounds.json"
    )

    output_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print()
    print("=== Real landmark bounds validation ===")

    for key, value in total.items():

        print(f"{key}: {value}")

    print("Report:", output_path)
    print("PASS: Real landmark projection bounds")


if __name__ == "__main__":

    main()
