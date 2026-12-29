import argparse
import hashlib
import json
import math
import sys
import tarfile

from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))


from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.composition.angular_geometry import (
    direction_to_angles,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.silhouette_relationship import (
    calculate_silhouette_relationship,
)

from src.algorithm.scoring.composition_score import (
    calculate_composition_score,
)

from verify_silhouette_convergence import (
    create_disk,
)


EXPECTED_COUNTS = {
    "landmark_tower": 7626,
    "intercontinental_hotel": 6636,
    "cosmo_clock_21": 9216,
    "red_brick_warehouse_1": 7584,
    "red_brick_warehouse_2": 7584,
    "marine_tower": 7584,
    "yokohama_customs": 7584,
    "kanagawa_prefectural_office": 7584,
    "port_opening_memorial": 7584,
    "world_porters": 6162,
    "yokohama_museum_of_art": 7584,
}

BOUNDARY_COUNT = 2048

REFERENCE_SHA256 = (
    "c2428a080b6b0158ecf4787044c43ea711"
    "047fd489b7fbad601a5160056862c4"
)

BACKUP_DIR = (
    Path.home()
    / "photocycle_backups"
    / "historical_v2"
)

ARCHIVE_PATH = (
    BACKUP_DIR
    / "real_composition_scores.tar.gz"
)

OUTPUT_DIR = (
    ROOT_DIR
    / "data"
    / "visualization"
    / "composition_optimization"
)


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def compare(expected, actual, context):

    if isinstance(expected, float):

        require(
            math.isfinite(expected)
            and math.isfinite(actual),
            f"Non-finite value: {context}",
        )

    require(
        type(expected) is type(actual),
        (
            f"Type mismatch: {context}: "
            f"{type(expected)} != {type(actual)}"
        ),
    )

    require(
        expected == actual,
        (
            f"Value mismatch: {context}: "
            f"expected={expected!r}, "
            f"actual={actual!r}"
        ),
    )


def load_historical(landmark_id):

    filename = (
        f"real_composition_scores_{landmark_id}.json"
    )

    with tarfile.open(ARCHIVE_PATH, "r:gz") as archive:

        member = archive.getmember(filename)

        with archive.extractfile(member) as file:
            raw = file.read()

    manifest = {}

    for line in (
        BACKUP_DIR / "SHA256SUMS"
    ).read_text().splitlines():

        digest, name = line.split(maxsplit=1)

        manifest[Path(name.lstrip("*")).name] = digest

    require(
        hashlib.sha256(raw).hexdigest()
        == manifest[filename],
        f"Historical file hash mismatch: {filename}",
    )

    report = json.loads(raw)

    require(
        report["score_v2_sha256"] == REFERENCE_SHA256,
        "Unexpected historical score version",
    )

    require(
        report["boundary_count"] == BOUNDARY_COUNT,
        "Unexpected boundary count",
    )

    require(
        report["quick"] is False,
        "Quick dataset is not allowed",
    )

    require(
        report["landmark_filter"] == landmark_id,
        "Landmark filter mismatch",
    )

    require(
        len(report["records"])
        == EXPECTED_COUNTS[landmark_id]
        == report["test_count"],
        "Historical case count mismatch",
    )

    return report


def build_scene(landmark, distance, azimuth):

    center = (
        landmark.bounds_min
        + landmark.bounds_max
    ) / 2.0

    angle = np.radians(azimuth)

    origin = np.array([
        center[0] + distance * np.sin(angle),
        center[1] + distance * np.cos(angle),
        landmark.bounds_min[2] + 1.5,
    ])

    require(
        not np.all(
            (origin[:2] >= landmark.bounds_min[:2])
            & (origin[:2] <= landmark.bounds_max[:2])
        ),
        "Observer inside landmark bounds",
    )

    camera_azimuth, camera_altitude = (
        direction_to_angles(center - origin)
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

    require(
        not silhouette.is_empty
        and silhouette.geometry.is_valid,
        "Invalid silhouette",
    )

    return frame, silhouette


def normalize(value):

    if hasattr(value, "value"):
        return normalize(value.value)

    if isinstance(value, np.generic):
        return value.item()

    if isinstance(value, dict):
        return {
            key: normalize(item)
            for key, item in value.items()
        }

    if isinstance(value, (tuple, list)):
        return [
            normalize(item)
            for item in value
        ]

    return value


def compare_tree(expected, actual, context):

    if isinstance(expected, dict):

        require(
            isinstance(actual, dict)
            and expected.keys() == actual.keys(),
            f"Dictionary fields differ: {context}",
        )

        return sum(
            compare_tree(
                expected[key],
                actual[key],
                f"{context}.{key}",
            )
            for key in expected
        )

    if isinstance(expected, list):

        require(
            isinstance(actual, list)
            and len(expected) == len(actual),
            f"Sequence mismatch: {context}",
        )

        return sum(
            compare_tree(
                a,
                b,
                f"{context}[{index}]",
            )
            for index, (a, b) in enumerate(
                zip(expected, actual)
            )
        )

    compare(expected, actual, context)

    return 1


def compare_historical_score(
    historical,
    actual,
    context,
):

    actual_fields = normalize(asdict(actual))

    comparisons = 0

    for key, expected in historical.items():

        if key == "components":

            component_names = {
                "near": "near_score",
                "partial_overlap": "partial_overlap_score",
                "opening": "opening_score",
                "partial_opening": "partial_opening_score",
                "scenic": "scenic_score",
            }

            for name, value in expected.items():

                field = component_names.get(name, name)

                require(
                    field in actual_fields,
                    f"Unknown component: {name}",
                )

                comparisons += compare_tree(
                    value,
                    actual_fields[field],
                    f"{context}.components.{name}",
                )

        else:

            require(
                key in actual_fields,
                f"Unknown historical field: {key}",
            )

            comparisons += compare_tree(
                expected,
                actual_fields[key],
                f"{context}.{key}",
            )

    return comparisons


def verify_landmark(landmark, report, smoke):

    groups = defaultdict(list)

    for record in report["records"]:

        require(
            record["landmark_id"] == landmark.landmark_id,
            "Record landmark mismatch",
        )

        key = (
            record["distance_m"],
            record["observer_azimuth_deg"],
        )

        groups[key].append(record)

    require(
        len(groups) == report["silhouette_count"],
        "Silhouette count mismatch",
    )

    counters = Counter()
    classifications = Counter()
    timings = Counter()

    for scene_index, ((distance, azimuth), records) in enumerate(
        groups.items()
    ):

        if smoke and scene_index >= 1:
            break

        start = perf_counter()

        frame, silhouette = build_scene(
            landmark,
            distance,
            azimuth,
        )

        timings["silhouette_ms"] += (
            perf_counter() - start
        ) * 1000

        start = perf_counter()

        prepared = prepare_landmark_geometry(
            silhouette
        )

        timings["preparation_ms"] += (
            perf_counter() - start
        ) * 1000

        counters["silhouettes"] += 1

        for index, record in enumerate(records):

            context = (
                f"{landmark.landmark_id}/"
                f"{distance}/{azimuth}/"
                f"{record['diameter_deg']}/"
                f"{record['position_name']}/{index}"
            )

            start = perf_counter()

            disk = create_disk(
                frame,
                record["image_x"],
                record["image_y"],
                record["diameter_deg"],
            )

            projection = project_celestial_disk(
                frame=frame,
                disk=disk,
                boundary_count=BOUNDARY_COUNT,
            )

            timings["projection_ms"] += (
                perf_counter() - start
            ) * 1000

            compare(
                record["celestial_azimuth_deg"],
                normalize(disk.azimuth_deg),
                f"{context}.celestial_azimuth",
            )

            compare(
                record["celestial_altitude_deg"],
                normalize(disk.altitude_deg),
                f"{context}.celestial_altitude",
            )

            counters["input_comparisons"] += 2

            start = perf_counter()

            automatic = calculate_composition_score(
                silhouette,
                projection,
            )

            timings["automatic_ms"] += (
                perf_counter() - start
            ) * 1000

            start = perf_counter()

            shared = calculate_composition_score(
                silhouette,
                projection,
                prepared=prepared,
            )

            timings["shared_ms"] += (
                perf_counter() - start
            ) * 1000

            automatic_fields = asdict(automatic)
            shared_fields = asdict(shared)

            require(
                len(automatic_fields) == 20,
                "Unexpected score field count",
            )

            require(
                automatic_fields.keys()
                == shared_fields.keys(),
                "Score field definitions differ",
            )

            for name in automatic_fields:

                compare(
                    automatic_fields[name],
                    shared_fields[name],
                    f"{context}.automatic_shared.{name}",
                )

                counters["automatic_shared_fields"] += 1

            counters["historical_score_fields"] += (
                compare_historical_score(
                    record["v2"],
                    shared,
                    context,
                )
            )

            relationship = (
                calculate_silhouette_relationship(
                    silhouette,
                    projection,
                    prepared=prepared,
                )
            )

            for field in (
                "overlap_fraction",
                "opening_fraction",
                "outside_fraction",
                "normalized_boundary_distance",
                "target_visible_fraction",
                "fully_inside_landmark",
                "fully_inside_opening",
            ):

                if field == "target_visible_fraction":

                    actual_value = (
                        relationship.opening_fraction
                        + relationship.outside_fraction
                    )

                else:

                    actual_value = getattr(
                        relationship,
                        field,
                    )

                compare(
                    record[field],
                    normalize(actual_value),
                    f"{context}.relationship.{field}",
                )

                counters["historical_relationship_fields"] += 1

            classifications[
                normalize(shared.composition_type)
            ] += 1

            counters["cases"] += 1

            counters["baseline_cases"] += int(
                record["baseline_case"]
            )

        print(
            f"PASS: distance={distance}, "
            f"azimuth={azimuth}, "
            f"cases={len(records)}, "
            f"openings={prepared.opening_count}, "
            f"segments={prepared.segment_count}",
            flush=True,
        )

    if not smoke:

        require(
            counters["cases"] == report["test_count"],
            "Incomplete historical replay",
        )

        require(
            counters["baseline_cases"]
            == report["baseline_count"],
            "Baseline count mismatch",
        )

        require(
            counters["silhouettes"]
            == report["silhouette_count"],
            "Incomplete silhouette replay",
        )

    shared_total = (
        timings["shared_ms"]
        + timings["preparation_ms"]
    )

    return {
        "landmark_id": landmark.landmark_id,
        "counts": dict(counters),
        "classifications": dict(classifications),
        "timings_ms": dict(timings),
        "shared_total_ms": shared_total,
        "automatic_to_shared_speedup": (
            timings["automatic_ms"] / shared_total
        ),
        "mismatches": 0,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--landmark",
        choices=EXPECTED_COUNTS,
        required=True,
    )

    parser.add_argument(
        "--smoke",
        action="store_true",
    )

    args = parser.parse_args()

    start = perf_counter()

    report = load_historical(args.landmark)

    print(
        "PASS: Historical archive hash",
        flush=True,
    )

    print(
        "Historical cases:",
        report["test_count"],
        flush=True,
    )

    with TestClient(app):

        service = app.state.shooting_service

        require(
            service is not None and service.is_ready,
            "Shooting service unavailable",
        )

        landmarks = [
            landmark
            for landmark in service.landmarks.get_all()
            if landmark.landmark_id == args.landmark
        ]

        require(
            len(landmarks) == 1,
            "Expected exactly one landmark",
        )

        result = verify_landmark(
            landmarks[0],
            report,
            args.smoke,
        )

    result["smoke"] = args.smoke

    result["boundary_count"] = BOUNDARY_COUNT

    result["elapsed_seconds"] = (
        perf_counter() - start
    )

    result["current_score_sha256"] = hashlib.sha256(
        (
            BACKEND_DIR
            / "src/algorithm/scoring/composition_score.py"
        ).read_bytes()
    ).hexdigest()

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    suffix = "_smoke" if args.smoke else ""

    output = OUTPUT_DIR / (
        f"historical_replay_{args.landmark}{suffix}.json"
    )

    temporary = output.with_suffix(".json.part")

    temporary.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    temporary.replace(output)

    print("\n=== Verification summary ===")

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        )
    )

    print("Saved:", output)

    print(
        "\nPASS: Real composition optimization verification"
    )


if __name__ == "__main__":
    main()
