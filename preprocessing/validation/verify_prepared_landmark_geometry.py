
import argparse
import json
import math
import sys

from pathlib import Path
from time import perf_counter

import numpy as np

from shapely.geometry import Point, Polygon

ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.silhouette_relationship import (
    extract_openings,
)

from src.algorithm.composition.contour_direction import (
    _get_segments,
)

from verify_real_composition_stability import (
    build_silhouette,
)


OUTPUT_DIR = ROOT_DIR / "data" / "visualization"

DISTANCES = (100, 300, 500, 1000)

AZIMUTHS = tuple(range(0, 360, 45))

QUERY_COUNT = 100

RANDOM_SEED = 42


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def verify_geometry(silhouette, prepared):

    geometry = silhouette.geometry

    require(
        prepared.geometry is geometry,
        "Original geometry was replaced",
    )

    require(
        prepared.geometry.wkb == geometry.wkb,
        "Original geometry changed",
    )

    require(
        prepared.area == geometry.area,
        "Area mismatch",
    )

    require(
        prepared.bounds == geometry.bounds,
        "Bounds mismatch",
    )

    require(
        prepared.boundary.equals(geometry.boundary),
        "Boundary mismatch",
    )

    xmin, ymin, xmax, ymax = geometry.bounds

    width = xmax - xmin
    height = ymax - ymin

    require(
        prepared.width == width,
        "Width mismatch",
    )

    require(
        prepared.height == height,
        "Height mismatch",
    )

    expected_diameter = (
        2.0 * math.sqrt(geometry.area / math.pi)
    )

    require(
        prepared.equivalent_diameter == expected_diameter,
        "Equivalent diameter mismatch",
    )

    expected_fill = min(
        1.0,
        geometry.area / (width * height),
    )

    require(
        prepared.fill_ratio == expected_fill,
        "Fill ratio mismatch",
    )

    expected_openings = extract_openings(geometry)

    require(
        prepared.openings.equals(expected_openings),
        "Opening geometry mismatch",
    )

    if expected_openings.is_empty:

        expected_components = ()

    elif isinstance(expected_openings, Polygon):

        expected_components = (expected_openings,)

    else:

        expected_components = tuple(
            expected_openings.geoms
        )

    require(
        prepared.opening_count == len(expected_components),
        "Opening count mismatch",
    )

    require(
        len(prepared.opening_boundaries)
        == len(expected_components),
        "Opening boundary count mismatch",
    )

    require(
        len(prepared.opening_areas)
        == len(expected_components),
        "Opening area count mismatch",
    )

    for index, component in enumerate(
        expected_components
    ):

        require(
            prepared.opening_components[index].wkb
            == component.wkb,
            "Opening component mismatch",
        )

        require(
            prepared.opening_areas[index]
            == component.area,
            "Opening area mismatch",
        )

        require(
            prepared.opening_boundaries[index].equals(
                component.boundary
            ),
            "Opening boundary mismatch",
        )

    require(
        prepared.filled_geometry.equals(
            geometry.union(expected_openings)
        ),
        "Filled geometry mismatch",
    )

    return expected_components


def verify_segments(silhouette, prepared):

    # Use the original contour-direction implementation
    # as the reference.

    starts, ends = _get_segments(
        silhouette.geometry
    )

    vectors = ends - starts

    squared_lengths = np.einsum(
        "ij,ij->i",
        vectors,
        vectors,
    )

    valid = squared_lengths > 0.0

    starts = starts[valid]
    vectors = vectors[valid]
    squared_lengths = squared_lengths[valid]

    np.testing.assert_array_equal(
        prepared.segment_starts,
        starts,
    )

    np.testing.assert_array_equal(
        prepared.segment_vectors,
        vectors,
    )

    np.testing.assert_array_equal(
        prepared.segment_squared_lengths,
        squared_lengths,
    )

    require(
        prepared.segment_count == len(starts),
        "Segment count mismatch",
    )

    arrays = (
        prepared.segment_starts,
        prepared.segment_vectors,
        prepared.segment_squared_lengths,
        prepared.opening_areas,
    )

    for array in arrays:

        require(
            array.dtype == np.float64,
            "Unexpected array dtype",
        )

        require(
            not array.flags.writeable,
            "Writable prepared array",
        )

        require(
            np.isfinite(array).all(),
            "Non-finite prepared array",
        )

    expected_length = silhouette.geometry.boundary.length

    actual_length = float(
        np.sqrt(
            prepared.segment_squared_lengths
        ).sum()
    )

    require(
        math.isclose(
            expected_length,
            actual_length,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ),
        "Boundary length mismatch",
    )

    return abs(
        actual_length - expected_length
    )


def create_query_geometries(
    prepared,
    rng,
    query_count,
):

    xmin, ymin, xmax, ymax = prepared.bounds

    width = prepared.width
    height = prepared.height

    scale = max(width, height)

    targets = []

    # 1. Random positions around the silhouette.

    random_count = query_count // 2

    for _ in range(random_count):

        x = rng.uniform(
            xmin - width * 0.25,
            xmax + width * 0.25,
        )

        y = rng.uniform(
            ymin - height * 0.25,
            ymax + height * 0.25,
        )

        radius = scale * rng.uniform(
            0.001,
            0.15,
        )

        targets.append(
            Point(x, y).buffer(
                radius,
                quad_segs=32,
            )
        )

    # 2. Positions on actual landmark boundaries.

    boundary_count = query_count // 4

    for index in range(boundary_count):

        fraction = (
            (index + 0.5) / boundary_count
        )

        point = prepared.boundary.interpolate(
            fraction,
            normalized=True,
        )

        radius = scale * rng.uniform(
            0.001,
            0.05,
        )

        targets.append(
            point.buffer(
                radius,
                quad_segs=32,
            )
        )

    # 3. Opening-specific queries.

    components = prepared.opening_components

    remaining = query_count - len(targets)

    if components:

        for index in range(remaining):

            opening = components[
                index % len(components)
            ]

            if index % 2 == 0:

                point = opening.representative_point()

                radius = math.sqrt(
                    opening.area / math.pi
                ) * 0.5

                targets.append(
                    point.buffer(
                        radius,
                        quad_segs=32,
                    )
                )

            else:

                # Include exact boundary-point contact.

                targets.append(
                    opening.boundary.interpolate(
                        0.37,
                        normalized=True,
                    )
                )

    else:

        for _ in range(remaining):

            x = rng.uniform(xmin, xmax)
            y = rng.uniform(ymin, ymax)

            targets.append(
                Point(x, y).buffer(
                    scale * 0.01,
                    quad_segs=32,
                )
            )

    require(
        len(targets) == query_count,
        "Unexpected query count",
    )

    return targets


def verify_queries(
    prepared,
    expected_components,
    rng,
    query_count,
):

    targets = create_query_geometries(
        prepared,
        rng,
        query_count,
    )

    exhaustive_ms = 0.0
    indexed_ms = 0.0

    matched_count = 0
    empty_count = 0

    for target in targets:

        start = perf_counter()

        expected = [
            index
            for index, opening in enumerate(
                expected_components
            )
            if opening.intersects(target)
        ]

        exhaustive_ms += (
            perf_counter() - start
        ) * 1000.0

        start = perf_counter()

        actual = prepared.query_opening_indices(
            target
        )

        indexed_ms += (
            perf_counter() - start
        ) * 1000.0

        require(
            actual.tolist() == expected,
            "STRtree query mismatch",
        )

        require(
            actual.dtype == np.int64,
            "Unexpected index dtype",
        )

        require(
            not actual.flags.writeable,
            "Writable query result",
        )

        matched_count += len(expected)

        if not expected:
            empty_count += 1

    return {
        "query_count": query_count,
        "matched_count": matched_count,
        "empty_count": empty_count,
        "exhaustive_ms": exhaustive_ms,
        "indexed_ms": indexed_ms,
        "speedup": (
            exhaustive_ms / indexed_ms
            if indexed_ms > 0.0
            else None
        ),
    }


def verify_silhouette(
    silhouette,
    rng,
    query_count,
):

    prepared = prepare_landmark_geometry(
        silhouette
    )

    expected_components = verify_geometry(
        silhouette,
        prepared,
    )

    boundary_error = verify_segments(
        silhouette,
        prepared,
    )

    queries = verify_queries(
        prepared,
        expected_components,
        rng,
        query_count,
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
        "area": prepared.area,
        "opening_count": prepared.opening_count,
        "segment_count": prepared.segment_count,
        "boundary_length_error": boundary_error,
        "preparation_ms": prepared.elapsed_ms,
        "array_bytes": array_bytes,
        **queries,
        "passed": True,
    }


def summarize(records):

    require(
        bool(records),
        "No validation records",
    )

    exhaustive_ms = sum(
        item["exhaustive_ms"]
        for item in records
    )

    indexed_ms = sum(
        item["indexed_ms"]
        for item in records
    )

    preparation_ms = sum(
        item["preparation_ms"]
        for item in records
    )

    return {
        "silhouette_count": len(records),

        "query_count": sum(
            item["query_count"]
            for item in records
        ),

        "matched_count": sum(
            item["matched_count"]
            for item in records
        ),

        "empty_count": sum(
            item["empty_count"]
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

        "maximum_boundary_length_error": max(
            item["boundary_length_error"]
            for item in records
        ),

        "maximum_array_bytes": max(
            item["array_bytes"]
            for item in records
        ),

        "mean_preparation_ms": (
            preparation_ms / len(records)
        ),

        "maximum_preparation_ms": max(
            item["preparation_ms"]
            for item in records
        ),

        "total_preparation_ms": preparation_ms,

        "exhaustive_query_ms": exhaustive_ms,

        "indexed_query_ms": indexed_ms,

        "query_speedup": (
            exhaustive_ms / indexed_ms
            if indexed_ms > 0.0
            else None
        ),

        "speedup_including_preparation": (
            exhaustive_ms
            / (indexed_ms + preparation_ms)
            if indexed_ms + preparation_ms > 0.0
            else None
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

    records = []
    skipped = []

    start = perf_counter()

    with TestClient(app):

        service = app.state.shooting_service

        require(
            service is not None and service.is_ready,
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

                    case = {
                        "landmark_id": landmark.landmark_id,
                        "distance_m": distance,
                        "observer_azimuth_deg": azimuth,
                    }

                    if silhouette is None:

                        skipped.append(case)

                        print(
                            "Skipped:",
                            distance,
                            azimuth,
                            flush=True,
                        )

                        continue

                    # Deterministic random stream per case.

                    seed = np.random.SeedSequence([
                        RANDOM_SEED,
                        distance,
                        azimuth,
                        *landmark.landmark_id.encode("utf-8"),
                    ])

                    rng = np.random.default_rng(seed)

                    result = verify_silhouette(
                        silhouette,
                        rng,
                        QUERY_COUNT,
                    )

                    records.append({
                        **case,
                        **result,
                    })

                    print(
                        "Distance:", distance,
                        "Azimuth:", azimuth,
                        "Openings:", result["opening_count"],
                        "Segments:", result["segment_count"],
                        "Preparation ms:",
                        round(result["preparation_ms"], 3),
                        "Query speedup:",
                        round(result["speedup"], 3),
                        "PASS",
                        flush=True,
                    )

                    del silhouette, frame

    require(
        len(records) + len(skipped) == planned_count,
        "Unexpected silhouette count",
    )

    summary = summarize(records)

    summary["planned_count"] = planned_count
    summary["skipped_count"] = len(skipped)

    if not args.quick and args.landmark is None:

        require(
            len(records) == 342
            and len(skipped) == 10,
            "Unexpected full-validation coverage",
        )

    report = {
        "quick": args.quick,
        "landmark_id": args.landmark,
        "random_seed": RANDOM_SEED,
        "elapsed_seconds": perf_counter() - start,
        "summary": summary,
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
        f"prepared_landmark_geometry{mode}_{name}.json"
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
        )
    )

    print("Elapsed seconds:", report["elapsed_seconds"])

    print("Saved:", output)

    print(
        "\nPASS: All prepared landmark geometry checks"
    )


if __name__ == "__main__":

    main()
