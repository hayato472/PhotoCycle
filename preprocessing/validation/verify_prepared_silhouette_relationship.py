
import argparse
import hashlib
import importlib.util
import json
import math
import sys

from dataclasses import fields
from pathlib import Path
from time import perf_counter

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.silhouette_relationship import (
    calculate_silhouette_relationship,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from verify_real_composition_stability import (
    build_silhouette,
)

from verify_silhouette_convergence import (
    create_disk,
)

from composition_test_positions import (
    create_extended_test_positions,
)


OUTPUT_DIR = ROOT_DIR / "data" / "visualization"

REFERENCE_PATH = Path(
    "/tmp/photocycle_composition_before_optimization"
    "/composition/silhouette_relationship.py"
)

DISTANCES = (100, 300, 500, 1000)

AZIMUTHS = tuple(range(0, 360, 45))

DIAMETERS = (0.50, 0.55, 0.57)

BOUNDARY_COUNT = 2048

RANDOM_SEED = 2026


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def load_reference():

    require(
        REFERENCE_PATH.is_file(),
        "Original implementation not found",
    )

    name = "photocycle_relationship_reference"

    spec = importlib.util.spec_from_file_location(
        name,
        REFERENCE_PATH,
    )

    require(
        spec is not None and spec.loader is not None,
        "Unable to load reference implementation",
    )

    module = importlib.util.module_from_spec(spec)

    sys.modules[name] = module

    spec.loader.exec_module(module)

    return module.calculate_silhouette_relationship


def compare_results(reference, actual, context):

    expected_fields = tuple(
        field.name for field in fields(reference)
    )

    actual_fields = tuple(
        field.name for field in fields(actual)
    )

    require(
        expected_fields == actual_fields,
        f"Field definitions differ: {context}",
    )

    require(
        len(expected_fields) == 19,
        "Unexpected field count",
    )

    for name in expected_fields:

        expected = getattr(reference, name)

        value = getattr(actual, name)

        if isinstance(expected, float):

            require(
                math.isfinite(expected)
                and math.isfinite(value),
                f"Non-finite value: {context}, {name}",
            )

        require(
            type(expected) is type(value),
            f"Type mismatch: {context}, {name}",
        )

        require(
            expected == value,
            (
                f"Mismatch: {context}, "
                f"field={name}, "
                f"expected={expected!r}, "
                f"actual={value!r}"
            ),
        )

    return len(expected_fields)


def verify_silhouette(
    silhouette,
    frame,
    landmark_id,
    distance,
    azimuth,
    diameters,
    reference_function,
):

    start = perf_counter()

    prepared = prepare_landmark_geometry(
        silhouette
    )

    preparation_ms = (
        perf_counter() - start
    ) * 1000.0

    original_wkb = silhouette.geometry.wkb

    seed = np.random.SeedSequence([
        RANDOM_SEED,
        distance,
        azimuth,
        *landmark_id.encode("utf-8"),
    ])

    rng = np.random.default_rng(seed)

    case_count = 0
    comparison_count = 0

    reference_ms = 0.0
    unprepared_ms = 0.0
    prepared_ms = 0.0
    projection_ms = 0.0

    max_partition_error = 0.0

    for diameter in diameters:

        positions = create_extended_test_positions(
            silhouette,
            diameter,
            rng,
        )

        require(
            bool(positions),
            "No test positions generated",
        )

        for name, x, y in positions:

            context = (
                f"{landmark_id}, "
                f"distance={distance}, "
                f"azimuth={azimuth}, "
                f"diameter={diameter}, "
                f"position={name}"
            )

            start = perf_counter()

            disk = create_disk(
                frame,
                x,
                y,
                diameter,
            )

            projection = project_celestial_disk(
                frame=frame,
                disk=disk,
                boundary_count=BOUNDARY_COUNT,
            )

            projection_ms += (
                perf_counter() - start
            ) * 1000.0

            # A: Original implementation.

            start = perf_counter()

            reference = reference_function(
                silhouette,
                projection,
            )

            reference_ms += (
                perf_counter() - start
            ) * 1000.0

            # B: Current implementation without preparation.

            start = perf_counter()

            unprepared = calculate_silhouette_relationship(
                silhouette,
                projection,
            )

            unprepared_ms += (
                perf_counter() - start
            ) * 1000.0

            # C: Current implementation with preparation.

            start = perf_counter()

            optimized = calculate_silhouette_relationship(
                silhouette,
                projection,
                prepared=prepared,
            )

            prepared_ms += (
                perf_counter() - start
            ) * 1000.0

            comparison_count += compare_results(
                reference,
                unprepared,
                context + ", unprepared",
            )

            comparison_count += compare_results(
                reference,
                optimized,
                context + ", prepared",
            )

            fractions = (
                optimized.overlap_fraction,
                optimized.opening_fraction,
                optimized.outside_fraction,
            )

            require(
                all(
                    0.0 <= value <= 1.0
                    for value in fractions
                ),
                f"Invalid fractions: {context}",
            )

            partition_error = abs(
                sum(fractions) - 1.0
            )

            require(
                partition_error <= 1e-9,
                f"Invalid area partition: {context}",
            )

            max_partition_error = max(
                max_partition_error,
                partition_error,
            )

            case_count += 1

    require(
        silhouette.geometry.wkb == original_wkb,
        "Original geometry changed",
    )

    require(
        case_count > 0,
        "No completed cases",
    )

    array_bytes = sum(
        array.nbytes
        for array in (
            prepared.segment_starts,
            prepared.segment_vectors,
            prepared.segment_squared_lengths,
            prepared.opening_areas,
        )
    )

    return {
        "landmark_id": landmark_id,
        "distance_m": distance,
        "observer_azimuth_deg": azimuth,

        "opening_count": prepared.opening_count,
        "segment_count": prepared.segment_count,

        "case_count": case_count,
        "comparison_count": comparison_count,

        "preparation_ms": preparation_ms,
        "reference_ms": reference_ms,
        "unprepared_ms": unprepared_ms,
        "prepared_ms": prepared_ms,
        "projection_ms": projection_ms,

        "speedup": (
            unprepared_ms / prepared_ms
        ),

        "speedup_including_preparation": (
            unprepared_ms
            / (prepared_ms + preparation_ms)
        ),

        "array_bytes": array_bytes,

        "max_partition_error": max_partition_error,

        "passed": True,
    }


def summarize(records):

    require(
        bool(records),
        "No completed silhouettes",
    )

    case_count = sum(
        item["case_count"]
        for item in records
    )

    comparison_count = sum(
        item["comparison_count"]
        for item in records
    )

    require(
        comparison_count == case_count * 19 * 2,
        "Unexpected comparison count",
    )

    preparation_ms = sum(
        item["preparation_ms"]
        for item in records
    )

    reference_ms = sum(
        item["reference_ms"]
        for item in records
    )

    unprepared_ms = sum(
        item["unprepared_ms"]
        for item in records
    )

    prepared_ms = sum(
        item["prepared_ms"]
        for item in records
    )

    projection_ms = sum(
        item["projection_ms"]
        for item in records
    )

    return {
        "silhouette_count": len(records),
        "case_count": case_count,
        "comparison_count": comparison_count,

        "max_partition_error": max(
            item["max_partition_error"]
            for item in records
        ),

        "maximum_opening_count": max(
            item["opening_count"]
            for item in records
        ),

        "maximum_segment_count": max(
            item["segment_count"]
            for item in records
        ),

        "maximum_array_bytes": max(
            item["array_bytes"]
            for item in records
        ),

        "total_preparation_ms": preparation_ms,

        "reference_ms": reference_ms,
        "unprepared_ms": unprepared_ms,
        "prepared_ms": prepared_ms,
        "projection_ms": projection_ms,

        "mean_reference_ms": (
            reference_ms / case_count
        ),

        "mean_unprepared_ms": (
            unprepared_ms / case_count
        ),

        "mean_prepared_ms": (
            prepared_ms / case_count
        ),

        "speedup": (
            unprepared_ms / prepared_ms
        ),

        "speedup_including_preparation": (
            unprepared_ms
            / (prepared_ms + preparation_ms)
        ),

        "failures": 0,
        "passed": True,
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

    reference_function = load_reference()

    reference_sha256 = hashlib.sha256(
        REFERENCE_PATH.read_bytes()
    ).hexdigest()

    print(
        "Reference SHA256:",
        reference_sha256,
        flush=True,
    )

    records = []
    skipped = []

    start = perf_counter()

    with TestClient(app):

        service = app.state.shooting_service

        require(
            service is not None
            and service.is_ready,
            "Shooting service unavailable",
        )

        landmarks = sorted(
            service.landmarks.get_all(),
            key=lambda item: item.landmark_id,
        )

        if args.landmark is not None:

            landmarks = [
                item
                for item in landmarks
                if item.landmark_id == args.landmark
            ]

            require(
                len(landmarks) == 1,
                "Expected exactly one landmark",
            )

        else:

            require(
                len(landmarks) == 11,
                "Unexpected landmark count",
            )

        planned_count = (
            len(landmarks)
            * len(distances)
            * len(azimuths)
        )

        for landmark in landmarks:

            print(
                "\nProcessing:",
                landmark.landmark_id,
                flush=True,
            )

            for distance in distances:

                for azimuth in azimuths:

                    silhouette, frame = build_silhouette(
                        landmark,
                        distance,
                        azimuth,
                    )

                    if silhouette is None:

                        skipped.append({
                            "landmark_id": landmark.landmark_id,
                            "distance_m": distance,
                            "observer_azimuth_deg": azimuth,
                        })

                        print(
                            "Skipped:",
                            distance,
                            azimuth,
                            flush=True,
                        )

                        continue

                    result = verify_silhouette(
                        silhouette=silhouette,
                        frame=frame,
                        landmark_id=landmark.landmark_id,
                        distance=distance,
                        azimuth=azimuth,
                        diameters=diameters,
                        reference_function=reference_function,
                    )

                    records.append(result)

                    print(
                        "Distance:", distance,
                        "Azimuth:", azimuth,
                        "Cases:", result["case_count"],
                        "Comparisons:", result["comparison_count"],
                        "Speedup:",
                        round(result["speedup"], 3),
                        "Including preparation:",
                        round(
                            result["speedup_including_preparation"],
                            3,
                        ),
                        "PASS",
                        flush=True,
                    )

                    del silhouette, frame

    require(
        len(records) + len(skipped) == planned_count,
        "Unexpected silhouette count",
    )

    if not args.quick and args.landmark is None:

        require(
            len(records) == 342
            and len(skipped) == 10,
            "Unexpected full-validation coverage",
        )

    summary = summarize(records)

    summary["planned_count"] = planned_count

    summary["skipped_count"] = len(skipped)

    by_landmark = {}

    for landmark_id in sorted({
        item["landmark_id"]
        for item in records
    }):

        by_landmark[landmark_id] = summarize([
            item
            for item in records
            if item["landmark_id"] == landmark_id
        ])

    report = {
        "quick": args.quick,
        "landmark_id": args.landmark,

        "reference_path": str(REFERENCE_PATH),
        "reference_sha256": reference_sha256,

        "boundary_count": BOUNDARY_COUNT,
        "random_seed": RANDOM_SEED,

        "diameters": list(diameters),

        "elapsed_seconds": perf_counter() - start,

        "summary": summary,
        "by_landmark": by_landmark,
        "skipped": skipped,
        "records": records,
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    mode = "_quick" if args.quick else ""

    name = args.landmark or "all"

    output = OUTPUT_DIR / (
        f"prepared_silhouette_relationship{mode}_{name}.json"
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
            indent=2,
        )

    temporary.replace(output)

    print("\n=== Overall summary ===")

    print(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
    )

    print(
        "Elapsed seconds:",
        report["elapsed_seconds"],
    )

    print("Saved:", output)

    print(
        "\nPASS: All prepared silhouette relationship checks"
    )


if __name__ == "__main__":

    main()
