import json
import sys

from pathlib import Path
from collections import defaultdict
from time import perf_counter

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))


from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    unproject_directions,
)

from src.algorithm.composition.angular_geometry import (
    direction_to_angles,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from src.algorithm.composition.silhouette_relationship import (
    calculate_silhouette_relationship,
    extract_openings,
)


DISTANCES = [100, 300, 500, 1000]

AZIMUTHS = list(range(0, 360, 45))

DIAMETERS = [0.50, 0.55, 0.57]

BOUNDARY_COUNTS = [
    128,
    256,
    512,
    1024,
    2048,
    4096,
]

REFERENCE_COUNT = 16384

FRACTION_TOLERANCE = 1e-4
DISTANCE_TOLERANCE = 1e-4
CONSERVATION_TOLERANCE = 1e-9

OUTPUT_DIR = ROOT_DIR / "data" / "visualization"


def create_test_positions(
    silhouette,
    diameter_deg,
    rng,
):

    geometry = silhouette.geometry

    xmin, ymin, xmax, ymax = silhouette.bounds

    xmid = (xmin + xmax) / 2
    ymid = (ymin + ymax) / 2

    radius = np.tan(
        np.radians(diameter_deg / 2)
    )

    positions = [
        (
            "top",
            xmid,
            ymax + radius * 0.5,
        ),
        (
            "left",
            xmin - radius * 0.5,
            ymid,
        ),
        (
            "right",
            xmax + radius * 0.5,
            ymid,
        ),
    ]

    # Sample actual silhouette boundaries.
    boundary = geometry.boundary

    for index in range(2):

        point = boundary.interpolate(
            float(rng.uniform(0, 1)),
            normalized=True,
        )

        positions.append((
            f"boundary_{index}",
            point.x,
            point.y,
        ))

    # Test meaningful openings without
    # modifying the original geometry.
    openings = extract_openings(geometry)

    if not openings.is_empty:

        polygons = (
            [openings]
            if openings.geom_type == "Polygon"
            else [
                item
                for item in openings.geoms
                if item.geom_type == "Polygon"
            ]
        )

        polygons = [
            polygon
            for polygon in polygons
            if polygon.area > 0
        ]

        if polygons:

            largest = max(
                polygons,
                key=lambda polygon: polygon.area,
            )

            # Exclude negligible numerical holes
            # from test-position generation only.
            disk_area = np.pi * radius ** 2

            if largest.area >= disk_area * 0.01:

                point = largest.representative_point()

                positions.append((
                    "opening_center",
                    point.x,
                    point.y,
                ))

                point = largest.boundary.interpolate(
                    0.37,
                    normalized=True,
                )

                positions.append((
                    "opening_boundary",
                    point.x,
                    point.y,
                ))

    return positions


def create_disk(
    frame,
    x,
    y,
    diameter_deg,
):

    direction = unproject_directions(
        frame,
        np.array([[x, y]], dtype=np.float64),
    )[0]

    azimuth, altitude = direction_to_angles(
        direction
    )

    return CelestialDisk(
        azimuth_deg=azimuth,
        altitude_deg=altitude,
        angular_diameter_deg=diameter_deg,
    )


def calculate_relationship(
    frame,
    silhouette,
    disk,
    count,
):

    start = perf_counter()

    projection = project_celestial_disk(
        frame=frame,
        disk=disk,
        boundary_count=count,
    )

    relationship = (
        calculate_silhouette_relationship(
            landmark=silhouette,
            celestial=projection,
        )
    )

    elapsed_ms = (
        perf_counter() - start
    ) * 1000

    return relationship, elapsed_ms


def calculate_errors(
    actual,
    reference,
):

    return {
        "overlap": abs(
            actual.overlap_fraction
            - reference.overlap_fraction
        ),
        "opening": abs(
            actual.opening_fraction
            - reference.opening_fraction
        ),
        "outside": abs(
            actual.outside_fraction
            - reference.outside_fraction
        ),
        "distance": abs(
            actual.normalized_boundary_distance
            - reference.normalized_boundary_distance
        ),
        "conservation": abs(
            actual.overlap_fraction
            + actual.opening_fraction
            + actual.outside_fraction
            - 1.0
        ),
    }


def summarize(values):

    values = np.asarray(
        values,
        dtype=np.float64,
    )

    return {
        "mean": float(values.mean()),
        "median": float(np.median(values)),
        "p95": float(np.percentile(values, 95)),
        "p99": float(np.percentile(values, 99)),
        "max": float(values.max()),
    }


def main():

    start = perf_counter()

    rng = np.random.default_rng(42)

    measurements = defaultdict(
        lambda: defaultdict(list)
    )

    worst_cases = defaultdict(dict)

    silhouette_count = 0
    skipped_count = 0
    test_count = 0

    reference_times = []

    with TestClient(app):

        service = app.state.shooting_service

        assert service is not None
        assert service.is_ready

        for landmark in service.landmarks.get_all():

            landmark_start = perf_counter()

            landmark_tests = 0

            center = (
                landmark.bounds_min
                + landmark.bounds_max
            ) / 2

            print(
                "\nProcessing:",
                landmark.landmark_id,
                flush=True,
            )

            for distance in DISTANCES:

                for azimuth in AZIMUTHS:

                    angle = np.radians(azimuth)

                    origin = np.array([
                        center[0]
                        + distance * np.sin(angle),

                        center[1]
                        + distance * np.cos(angle),

                        landmark.bounds_min[2] + 1.5,
                    ])

                    if np.all(
                        (
                            origin[:2]
                            >= landmark.bounds_min[:2]
                        )
                        & (
                            origin[:2]
                            <= landmark.bounds_max[:2]
                        )
                    ):

                        skipped_count += 1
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

                    silhouette = (
                        build_landmark_silhouette(
                            frame=frame,
                            vertices=landmark.vertices,
                            faces=landmark.faces,
                        )
                    )

                    assert not silhouette.is_empty
                    assert silhouette.geometry.is_valid

                    silhouette_count += 1

                    for diameter in DIAMETERS:

                        positions = create_test_positions(
                            silhouette,
                            diameter,
                            rng,
                        )

                        for name, x, y in positions:

                            disk = create_disk(
                                frame,
                                x,
                                y,
                                diameter,
                            )

                            reference, elapsed = (
                                calculate_relationship(
                                    frame,
                                    silhouette,
                                    disk,
                                    REFERENCE_COUNT,
                                )
                            )

                            reference_times.append(
                                elapsed
                            )

                            context = {
                                "landmark": landmark.landmark_id,
                                "distance_m": distance,
                                "observer_azimuth_deg": azimuth,
                                "diameter_deg": diameter,
                                "position": name,
                                "image_x": float(x),
                                "image_y": float(y),
                                "celestial_azimuth_deg": float(
                                    disk.azimuth_deg
                                ),
                                "celestial_altitude_deg": float(
                                    disk.altitude_deg
                                ),
                            }

                            for count in BOUNDARY_COUNTS:

                                actual, elapsed = (
                                    calculate_relationship(
                                        frame,
                                        silhouette,
                                        disk,
                                        count,
                                    )
                                )

                                errors = calculate_errors(
                                    actual,
                                    reference,
                                )

                                for key, error in errors.items():

                                    values = measurements[count][key]

                                    if (
                                        not values
                                        or error > max(
                                            worst_cases[count]
                                            .get(key, {})
                                            .get("error", 0.0),
                                            0.0,
                                        )
                                    ):

                                        worst_cases[count][key] = {
                                            **context,
                                            "error": float(error),
                                        }

                                    values.append(error)

                                measurements[count][
                                    "elapsed_ms"
                                ].append(elapsed)

                            test_count += 1
                            landmark_tests += 1

            print(
                "Cases:",
                landmark_tests,
                "Seconds:",
                round(
                    perf_counter() - landmark_start,
                    3,
                ),
                flush=True,
            )

    print("\n=== Overall summary ===")

    print("Silhouettes:", silhouette_count)
    print("Skipped:", skipped_count)
    print("Test cases:", test_count)
    print("Reference count:", REFERENCE_COUNT)

    assert silhouette_count == 342
    assert skipped_count == 10
    assert test_count > 0

    report = {}

    passing_counts = []

    for count in BOUNDARY_COUNTS:

        statistics = {
            key: summarize(values)
            for key, values
            in measurements[count].items()
        }

        passed = (
            statistics["overlap"]["max"]
            <= FRACTION_TOLERANCE

            and statistics["opening"]["max"]
            <= FRACTION_TOLERANCE

            and statistics["outside"]["max"]
            <= FRACTION_TOLERANCE

            and statistics["distance"]["max"]
            <= DISTANCE_TOLERANCE

            and statistics["conservation"]["max"]
            <= CONSERVATION_TOLERANCE
        )

        if passed:
            passing_counts.append(count)

        print(f"\n=== Boundary count: {count} ===")

        for key, values in statistics.items():

            print(
                key,
                "Mean:", f'{values["mean"]:.10g}',
                "P95:", f'{values["p95"]:.10g}',
                "P99:", f'{values["p99"]:.10g}',
                "Max:", f'{values["max"]:.10g}',
            )

        print(
            "Accuracy:",
            "PASS" if passed else "FAIL",
        )

        report[str(count)] = {
            "passed": passed,
            "statistics": statistics,
            "worst_cases": worst_cases[count],
        }

    elapsed = perf_counter() - start

    print("\n=== Final result ===")

    print("Passing counts:", passing_counts)

    print(
        "Minimum passing count:",
        min(passing_counts)
        if passing_counts
        else None,
    )

    print(
        "Reference timing:",
        summarize(reference_times),
    )

    print("Total seconds:", elapsed)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output = (
        OUTPUT_DIR
        / "silhouette_convergence.json"
    )

    output.write_text(
        json.dumps(
            {
                "silhouette_count": silhouette_count,
                "skipped_count": skipped_count,
                "test_count": test_count,
                "reference_count": REFERENCE_COUNT,
                "passing_counts": passing_counts,
                "reference_timing": summarize(
                    reference_times
                ),
                "elapsed_seconds": elapsed,
                "results": report,
            },
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("Saved:", output)

    print("\nPASS: Convergence diagnostics completed")


if __name__ == "__main__":
    main()