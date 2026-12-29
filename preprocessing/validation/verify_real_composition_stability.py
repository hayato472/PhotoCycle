import argparse
import json
import math
import sys

from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(ROOT_DIR / "backend"),
)

from fastapi.testclient import TestClient

from src.main import app

from verify_real_composition_scores import (
    direction_to_angles,
    create_camera_frame,
    build_landmark_silhouette,
)

from continuity_test_positions import (
    create_continuity_test_positions,
)

from composition_continuity import (
    evaluate_continuity,
    EPSILON_VALUES,
    CONTINUITY_TOLERANCE,
)

from composition_symmetry import (
    evaluate_symmetry,
    SYMMETRY_TOLERANCE,
)


OUTPUT_DIR = ROOT_DIR / "data/visualization"

DISTANCES = (100, 300, 500, 1000)

AZIMUTHS = tuple(range(0, 360, 45))

DIAMETERS = (0.50, 0.55, 0.57)

BOUNDARY_COUNT = 2048

OUTER_SAMPLES = 4

OPENING_SAMPLES = 2

MAX_OPENINGS = 3


def json_safe(value):

    if isinstance(value, dict):

        return {
            key: json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):

        return [
            json_safe(item)
            for item in value
        ]

    if isinstance(value, np.generic):

        return json_safe(value.item())

    if isinstance(value, float):

        if not math.isfinite(value):

            return None

    return value


def build_silhouette(
    landmark,
    distance,
    azimuth,
):

    center = (
        landmark.bounds_min
        + landmark.bounds_max
    ) / 2.0

    angle = np.radians(azimuth)

    origin = np.array([
        center[0]
        + distance * np.sin(angle),

        center[1]
        + distance * np.cos(angle),

        landmark.bounds_min[2] + 1.5,
    ])

    inside_bounds = np.all(
        (
            origin[:2]
            >= landmark.bounds_min[:2]
        )
        & (
            origin[:2]
            <= landmark.bounds_max[:2]
        )
    )

    if inside_bounds:

        return None, None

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

    silhouette = build_landmark_silhouette(
        frame=frame,
        vertices=landmark.vertices,
        faces=landmark.faces,
    )

    if (
        silhouette.is_empty
        or not silhouette.geometry.is_valid
        or silhouette.area <= 0.0
    ):

        raise ValueError(
            "Invalid landmark silhouette"
        )

    return silhouette, frame


def summarize(records):

    if not records:

        raise ValueError(
            "No validation records"
        )

    continuity_errors = [
        item["continuity"]["final_error"]
        for item in records
    ]

    symmetry_errors = [
        item["symmetry"]["score_error"]
        for item in records
    ]

    component_errors = [
        item["symmetry"]["maximum_component_error"]
        for item in records
    ]

    continuity_failures = sum(
        not item["continuity"]["passed"]
        for item in records
    )

    symmetry_failures = sum(
        not item["symmetry"]["passed"]
        for item in records
    )

    classification_mismatches = sum(
        not item["symmetry"][
            "classification_consistent"
        ]
        for item in records
    )

    convergence = {}

    for index, epsilon in enumerate(
        EPSILON_VALUES
    ):

        convergence[str(epsilon)] = max(
            item["continuity"][
                "measurements"
            ][index]["maximum_error"]

            for item in records
        )

    return {
        "position_count": len(records),

        "score_evaluation_count": (
            len(records)
            * (3 + 2 * len(EPSILON_VALUES))
        ),

        "max_continuity_error": max(
            continuity_errors
        ),

        "max_symmetry_error": max(
            symmetry_errors
        ),

        "max_component_error": max(
            component_errors
        ),

        "max_landmark_area_error": max(
            item["symmetry"][
                "landmark_area_error"
            ]
            for item in records
        ),

        "max_celestial_area_error": max(
            item["symmetry"][
                "celestial_area_error"
            ]
            for item in records
        ),

        "continuity_failures": (
            continuity_failures
        ),

        "symmetry_failures": (
            symmetry_failures
        ),

        "classification_mismatches": (
            classification_mismatches
        ),

        "continuity_classification_changes": sum(
            item["continuity"][
                "classification_change_count"
            ]
            for item in records
        ),

        "error_convergence": convergence,

        "passed": (
            continuity_failures == 0
            and symmetry_failures == 0
            and classification_mismatches == 0
        ),
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--landmark",
        required=True,
    )

    parser.add_argument(
        "--quick",
        action="store_true",
    )

    args = parser.parse_args()

    distances = (
        (300,)
        if args.quick
        else DISTANCES
    )

    azimuths = (
        (0, 90)
        if args.quick
        else AZIMUTHS
    )

    diameters = (
        (0.55,)
        if args.quick
        else DIAMETERS
    )

    records = []

    silhouette_count = 0

    skipped_count = 0

    start = perf_counter()

    with TestClient(app):

        service = app.state.shooting_service

        if (
            service is None
            or not service.is_ready
        ):

            raise RuntimeError(
                "Shooting service unavailable"
            )

        landmarks = [
            landmark
            for landmark in service.landmarks.get_all()
            if landmark.landmark_id == args.landmark
        ]

        if len(landmarks) != 1:

            raise ValueError(
                "Expected exactly one landmark"
            )

        landmark = landmarks[0]

        print(
            "\nProcessing:",
            landmark.landmark_id,
            flush=True,
        )

        for distance in distances:

            for azimuth in azimuths:

                case_start = perf_counter()

                silhouette, frame = (
                    build_silhouette(
                        landmark,
                        distance,
                        azimuth,
                    )
                )

                if silhouette is None:

                    skipped_count += 1

                    print(
                        "Skipped:",
                        distance,
                        azimuth,
                        flush=True,
                    )

                    continue

                silhouette_count += 1

                case_record_start = len(records)

                for diameter in diameters:

                    positions = (
                        create_continuity_test_positions(
                            silhouette,
                            diameter,
                            outer_samples=OUTER_SAMPLES,
                            opening_samples=OPENING_SAMPLES,
                            max_openings=MAX_OPENINGS,
                        )
                    )

                    for position in positions:

                        continuity = (
                            evaluate_continuity(
                                silhouette,
                                frame,
                                position,
                                diameter,
                                boundary_count=BOUNDARY_COUNT,
                            )
                        )

                        symmetry = (
                            evaluate_symmetry(
                                silhouette,
                                frame,
                                position,
                                diameter,
                                boundary_count=BOUNDARY_COUNT,
                            )
                        )

                        records.append({
                            "landmark_id": (
                                landmark.landmark_id
                            ),

                            "distance_m": distance,

                            "observer_azimuth_deg": (
                                azimuth
                            ),

                            "diameter_deg": diameter,

                            "position": asdict(position),

                            "continuity": asdict(
                                continuity
                            ),

                            "symmetry": asdict(
                                symmetry
                            ),
                        })

                case_records = records[
                    case_record_start:
                ]

                statistics = summarize(
                    case_records
                )

                print(
                    "Distance:", distance,
                    "Azimuth:", azimuth,
                    "Positions:", len(case_records),
                    "Continuity error:",
                    f"{statistics['max_continuity_error']:.3e}",
                    "Symmetry error:",
                    f"{statistics['max_symmetry_error']:.3e}",
                    "Passed:", statistics["passed"],
                    "Seconds:",
                    round(
                        perf_counter() - case_start,
                        3,
                    ),
                    flush=True,
                )

    if (
        silhouette_count + skipped_count
        != len(distances) * len(azimuths)
    ):

        raise RuntimeError(
            "Unexpected silhouette count"
        )

    summary = summarize(records)

    elapsed = perf_counter() - start

    worst_continuity = sorted(
        records,
        key=lambda item: item[
            "continuity"
        ]["final_error"],
        reverse=True,
    )[:20]

    worst_symmetry = sorted(
        records,
        key=lambda item: item[
            "symmetry"
        ]["maximum_component_error"],
        reverse=True,
    )[:20]

    failed_records = [
        item
        for item in records
        if (
            not item["continuity"]["passed"]
            or not item["symmetry"]["passed"]
            or not item["symmetry"][
                "classification_consistent"
            ]
        )
    ]

    report = {
        "landmark_id": args.landmark,

        "quick": args.quick,

        "silhouette_count": silhouette_count,

        "skipped_count": skipped_count,

        "boundary_count": BOUNDARY_COUNT,

        "continuity_tolerance": (
            CONTINUITY_TOLERANCE
        ),

        "symmetry_tolerance": (
            SYMMETRY_TOLERANCE
        ),

        "elapsed_seconds": elapsed,

        "summary": summary,

        "worst_continuity": worst_continuity,

        "worst_symmetry": worst_symmetry,

        "failed_records": failed_records,

        "records": records,
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    suffix = (
        "_quick"
        if args.quick
        else ""
    )

    output = OUTPUT_DIR / (
        "real_composition_stability"
        f"{suffix}_{args.landmark}.json"
    )

    temporary = output.with_suffix(
        ".json.part"
    )

    with temporary.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            json_safe(report),
            file,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

    temporary.replace(output)

    print("\n=== Overall summary ===")

    print("Silhouettes:", silhouette_count)

    print("Skipped:", skipped_count)

    print(
        json.dumps(
            json_safe(summary),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
    )

    print("Elapsed seconds:", elapsed)

    print("Saved:", output)

    if not summary["passed"]:

        print(
            "\nFAIL: Stability validation"
        )

        raise SystemExit(1)

    print(
        "\nPASS: All real composition stability checks"
    )


if __name__ == "__main__":

    main()