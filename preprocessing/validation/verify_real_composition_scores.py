
import argparse
import hashlib
import json
import math
import sys

from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient

from src.main import app

from verify_silhouette_convergence import (
    DISTANCES,
    AZIMUTHS,
    DIAMETERS,
    create_test_positions,
    create_disk,
    direction_to_angles,
    create_camera_frame,
    build_landmark_silhouette,
    project_celestial_disk,
    calculate_silhouette_relationship,
)

from composition_test_positions import (
    create_extended_test_positions,
)

from reference.composition_score_v1 import (
    calculate_composition_score as score_v1,
)

from src.algorithm.scoring.composition_score import (
    calculate_composition_score as score_v2,
)


BOUNDARY_COUNT = 2048

TOLERANCE = 1e-9

OUTPUT_DIR = ROOT_DIR / "data" / "visualization"

SCORE_COMPONENTS = (
    "near_score",
    "partial_overlap_score",
    "opening_score",
    "partial_opening_score",
    "scenic_score",
)


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def sha256_file(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def summarize(values):

    values = np.asarray(
        values,
        dtype=np.float64,
    )

    if len(values) == 0:
        return None

    return {
        "count": int(len(values)),
        "min": float(values.min()),
        "mean": float(values.mean()),
        "median": float(np.median(values)),
        "p95": float(np.percentile(values, 95)),
        "p99": float(np.percentile(values, 99)),
        "max": float(values.max()),
    }


def serialize_score(result):

    return {
        "score": float(result.score),

        "composition_type": (
            result.composition_type.value
        ),

        "dominant_score_type": (
            result.dominant_score_type
        ),

        "classification_reason": (
            result.classification_reason
        ),

        "proximity_score": result.proximity_score,

        "size_score": result.size_score,

        "overlap_score": result.overlap_score,

        "direction_score": result.direction_score,

        "opening_fill_score": (
            result.opening_fill_score
        ),

        "opening_clearance_score": (
            result.opening_clearance_score
        ),

        "components": {
            name: float(getattr(result, name))
            for name in SCORE_COMPONENTS
        },

        "warnings": list(result.warnings),
    }


def evaluate_case(
    landmark,
    silhouette,
    frame,
    distance,
    azimuth,
    diameter,
    position,
    is_baseline,
):

    name, x, y = position

    context = (
        f"{landmark.landmark_id}/"
        f"{distance}/{azimuth}/"
        f"{diameter}/{name}"
    )

    disk = create_disk(
        frame,
        x,
        y,
        diameter,
    )

    start = perf_counter()

    projection = project_celestial_disk(
        frame=frame,
        disk=disk,
        boundary_count=BOUNDARY_COUNT,
    )

    projection_ms = (
        perf_counter() - start
    ) * 1000

    relationship = calculate_silhouette_relationship(
        silhouette,
        projection,
    )

    start = perf_counter()

    old = score_v1(
        silhouette,
        projection,
    )

    old_ms = (
        perf_counter() - start
    ) * 1000

    start = perf_counter()

    new = score_v2(
        silhouette,
        projection,
    )

    new_ms = (
        perf_counter() - start
    ) * 1000

    # Validate both scores.

    for result in (old, new):

        require(
            math.isfinite(result.score),
            f"Non-finite score: {context}",
        )

        require(
            0.0 <= result.score <= 1.0,
            f"Invalid score range: {context}",
        )

    require(
        old.composition_type
        == new.composition_type,
        f"Classification mismatch: {context}",
    )

    require(
        old.classification_reason
        == new.classification_reason,
        f"Classification reason mismatch: {context}",
    )

    # Verify complete occultation.

    if relationship.fully_inside_landmark:

        require(
            old.score <= TOLERANCE,
            f"V1 occultation error: {context}",
        )

        require(
            new.score <= TOLERANCE,
            f"V2 occultation error: {context}",
        )

    # Verify the V2 score decomposition.

    component_sum = math.fsum(
        getattr(new, name)
        for name in SCORE_COMPONENTS
    )

    decomposition_error = abs(
        new.score - component_sum
    )

    require(
        decomposition_error <= TOLERANCE,
        f"V2 decomposition error: {context}",
    )

    # The target-visible image-plane fraction
    # is an upper bound for the V2 score.

    target_visible_fraction = (
        relationship.opening_fraction
        + relationship.outside_fraction
    )

    upper_bound_excess = max(
        0.0,
        new.score - target_visible_fraction,
    )

    require(
        upper_bound_excess <= TOLERANCE,
        f"V2 upper-bound violation: {context}",
    )

    return {
        "landmark_id": landmark.landmark_id,

        "landmark_name": landmark.name,

        "synthetic": bool(
            landmark.is_synthetic
        ),

        "distance_m": distance,

        "observer_azimuth_deg": azimuth,

        "diameter_deg": diameter,

        "position_name": name,

        "baseline_case": is_baseline,

        "image_x": float(x),

        "image_y": float(y),

        "celestial_azimuth_deg": float(
            disk.azimuth_deg
        ),

        "celestial_altitude_deg": float(
            disk.altitude_deg
        ),

        "overlap_fraction": (
            relationship.overlap_fraction
        ),

        "opening_fraction": (
            relationship.opening_fraction
        ),

        "outside_fraction": (
            relationship.outside_fraction
        ),

        "normalized_boundary_distance": (
            relationship.normalized_boundary_distance
        ),

        "target_visible_fraction": (
            target_visible_fraction
        ),

        "fully_inside_landmark": (
            relationship.fully_inside_landmark
        ),

        "fully_inside_opening": (
            relationship.fully_inside_opening
        ),

        "v1": serialize_score(old),

        "v2": serialize_score(new),

        "score_difference": (
            new.score - old.score
        ),

        "decomposition_error": (
            decomposition_error
        ),

        "upper_bound_excess": (
            upper_bound_excess
        ),

        "projection_ms": projection_ms,

        "v1_ms": old_ms,

        "v2_ms": new_ms,
    }


def summarize_records(records):

    differences = [
        item["score_difference"]
        for item in records
    ]

    return {
        "count": len(records),

        "v1_score": summarize([
            item["v1"]["score"]
            for item in records
        ]),

        "v2_score": summarize([
            item["v2"]["score"]
            for item in records
        ]),

        "score_difference": summarize(
            differences
        ),

        "v2_higher": sum(
            value > TOLERANCE
            for value in differences
        ),

        "v2_lower": sum(
            value < -TOLERANCE
            for value in differences
        ),

        "unchanged": sum(
            abs(value) <= TOLERANCE
            for value in differences
        ),

        "v1_timing_ms": summarize([
            item["v1_ms"]
            for item in records
        ]),

        "v2_timing_ms": summarize([
            item["v2_ms"]
            for item in records
        ]),

        "projection_timing_ms": summarize([
            item["projection_ms"]
            for item in records
        ]),

        "max_decomposition_error": max(
            item["decomposition_error"]
            for item in records
        ),

        "max_upper_bound_excess": max(
            item["upper_bound_excess"]
            for item in records
        ),

        "classification_counts": dict(
            Counter(
                item["v2"]["composition_type"]
                for item in records
            )
        ),
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--landmark",
        default=None,
    )

    parser.add_argument(
        "--quick",
        action="store_true",
    )

    args = parser.parse_args()

    distances = (
        [300]
        if args.quick
        else DISTANCES
    )

    azimuths = (
        [0, 90]
        if args.quick
        else AZIMUTHS
    )

    diameters = (
        [0.55]
        if args.quick
        else DIAMETERS
    )

    full_run = (
        not args.quick
        and args.landmark is None
    )

    start = perf_counter()


    records = []

    silhouette_count = 0
    skipped_count = 0
    baseline_count = 0

    landmark_statistics = {}

    with TestClient(app):

        service = app.state.shooting_service

        require(
            service is not None
            and service.is_ready,
            "Shooting service unavailable",
        )

        landmarks = service.landmarks.get_all()

        if args.landmark is not None:

            landmarks = [
                landmark
                for landmark in landmarks
                if landmark.landmark_id
                == args.landmark
            ]

        require(
            len(landmarks) > 0,
            "No matching landmarks",
        )

        for landmark in landmarks:

            landmark_start = perf_counter()

            record_start = len(records)

            center = (
                landmark.bounds_min
                + landmark.bounds_max
            ) / 2.0

            print(
                "\nProcessing:",
                landmark.landmark_id,
                flush=True,
            )

            for distance in distances:

                for azimuth in azimuths:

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

                        grid_azimuth_deg=(
                            camera_azimuth
                        ),

                        altitude_deg=camera_altitude,
                    )

                    silhouette = (
                        build_landmark_silhouette(
                            frame=frame,
                            vertices=landmark.vertices,
                            faces=landmark.faces,
                        )
                    )

                    require(
                        not silhouette.is_empty
                        and silhouette.geometry.is_valid,
                        "Invalid silhouette",
                    )

                    silhouette_count += 1

                    for diameter in diameters:

                        # Preserve the original RNG
                        # sequence and baseline cases.

                        seed_key = (
                            f"42/{landmark.landmark_id}/"
                            f"{distance}/{azimuth}/{diameter}"
                        )

                        seed = int.from_bytes(
                            hashlib.sha256(
                                seed_key.encode("utf-8")
                            ).digest()[:8],
                            byteorder="big",
                        )

                        rng = np.random.default_rng(seed)

                        state = rng.bit_generator.state

                        baseline = create_test_positions(
                            silhouette,
                            diameter,
                            rng,
                        )

                        rng.bit_generator.state = state

                        positions = (
                            create_extended_test_positions(
                                silhouette,
                                diameter,
                                rng,
                            )
                        )

                        require(
                            positions[:len(baseline)]
                            == baseline,
                            "Baseline positions changed",
                        )

                        baseline_count += len(baseline)

                        for index, position in enumerate(
                            positions
                        ):

                            record = evaluate_case(
                                landmark=landmark,

                                silhouette=silhouette,

                                frame=frame,

                                distance=distance,

                                azimuth=azimuth,

                                diameter=diameter,

                                position=position,

                                is_baseline=(
                                    index < len(baseline)
                                ),
                            )

                            records.append(record)

                print(
                    "Distance:", distance,
                    "Completed cases:", len(records),
                    flush=True,
                )

            subset = records[record_start:]

            statistics = summarize_records(subset)

            landmark_statistics[
                landmark.landmark_id
            ] = statistics

            print(
                "Cases:", len(subset),
                "V1 mean:",
                statistics["v1_score"]["mean"],
                "V2 mean:",
                statistics["v2_score"]["mean"],
            )

            print(
                "Elapsed seconds:",
                round(
                    perf_counter() - landmark_start,
                    3,
                ),
                flush=True,
            )

    if full_run:

        require(
            silhouette_count == 342,
            "Unexpected silhouette count",
        )

        require(
            skipped_count == 10,
            "Unexpected skipped count",
        )

        require(
            baseline_count == 5334,
            "Unexpected baseline count",
        )

    require(
        len(records) > 0,
        "No evaluation records",
    )

    overall = summarize_records(records)

    baseline_records = [
        item for item in records
        if item["baseline_case"]
    ]

    by_classification = {}

    for classification in sorted(
        overall["classification_counts"]
    ):

        subset = [
            item for item in records
            if item["v2"]["composition_type"]
            == classification
        ]

        by_classification[classification] = (
            summarize_records(subset)
        )

    elapsed = perf_counter() - start

    report = {
        "full_run": full_run,

        "quick": args.quick,

        "landmark_filter": args.landmark,

        "boundary_count": BOUNDARY_COUNT,

        "silhouette_count": silhouette_count,

        "skipped_count": skipped_count,

        "baseline_count": baseline_count,

        "test_count": len(records),

        "elapsed_seconds": elapsed,

        "score_v1_sha256": sha256_file(
            Path(__file__).parent
            / "reference"
            / "composition_score_v1.py"
        ),

        "score_v2_sha256": sha256_file(
            ROOT_DIR
            / "backend/src/algorithm/scoring"
            / "composition_score.py"
        ),

        "overall": overall,

        "baseline_statistics": (
            summarize_records(baseline_records)
        ),

        "by_landmark": landmark_statistics,

        "by_classification": by_classification,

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

    if args.landmark:

        suffix += f"_{args.landmark}"

    output = OUTPUT_DIR / (
        f"real_composition_scores{suffix}.json"
    )

    temporary = output.with_suffix(".json.part")

    with temporary.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

    temporary.replace(output)

    print("\n=== Overall summary ===")

    print("Silhouettes:", silhouette_count)
    print("Skipped:", skipped_count)
    print("Baseline cases:", baseline_count)
    print("Total cases:", len(records))

    print(
        json.dumps(
            overall,
            ensure_ascii=False,
            indent=2,
        )
    )

    print("Elapsed seconds:", elapsed)

    print("Saved:", output)

    print(
        "\nPASS: All real composition score checks"
    )


if __name__ == "__main__":
    main()
