"""Exhaustive and resumable real framing stability validation."""

import argparse
import math
import statistics
import warnings

from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np

from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    project_world_points,
    project_directions,
)

from src.algorithm.composition.celestial_projection import (
    generate_boundary_directions,
)

from real_framing_cases import (
    RealFramingCase,
    generate_landmark_cases,
)

from real_framing_selection import (
    select_reference_cases,
)

from real_framing_verification import (
    RTOL,
    ATOL,
    BOUNDARY_COUNT,
    require,
    verify_close,
    verify_point_containment,
)

from verify_real_framing_quality import (
    create_manifest as create_phase_b_manifest,
    describe_case as describe_phase_b_case,
    evaluate_local,
    validate_saved_record as validate_phase_b_record,
)

from framing_validation_store import (
    ValidationStore,
    collect_source_hashes,
    hash_json,
    read_json,
)


ROOT = Path(__file__).resolve().parents[2]

QUALITY_ROOT = (
    ROOT
    / "data/visualization/framing_optimization"
    / "real_quality"
)

PHASE_B_ROOT = QUALITY_ROOT / "phase_b_v1"

DEFAULT_OUTPUT = QUALITY_ROOT / "phase_c_v1"

EXPECTED_CASE_COUNT = 6156
EXPECTED_LANDMARK_COUNT = 11
EXPECTED_REFERENCE_COUNT = 132
EXPECTED_SKIPPED_OBSERVERS = 10
EXPECTED_BELOW_HORIZON_COUNT = 1026

EXCESS_KEYS = (
    "minimum_landmark_excess",
    "minimum_celestial_excess",
    "recommended_landmark_excess",
    "recommended_celestial_excess",
)


def describe_case(case):

    return {
        "case_id": case.case_id,
        "landmark_id": case.landmark_id,
        "distance_m": case.distance_m,
        "observer_azimuth_deg": (
            case.observer_azimuth_deg
        ),
        "placement": case.placement,
        "origin": case.origin.tolist(),
        "celestial_azimuth_deg": (
            case.disk.azimuth_deg
        ),
        "celestial_altitude_deg": (
            case.disk.altitude_deg
        ),
        "angular_diameter_deg": (
            case.disk.angular_diameter_deg
        ),
        "aspect_ratio": case.aspect_ratio,
        "margin_ratio": case.margin_ratio,
    }


def deterministic_local_result(result):

    return {
        key: value
        for key, value in result.items()
        if key != "elapsed_ms"
    }


def verify_phase_b_baseline(
    landmarks,
    selected_cases,
):

    manifest = create_phase_b_manifest(
        landmarks,
        selected_cases,
    )

    store = ValidationStore(PHASE_B_ROOT)

    require(
        store.manifest_path.is_file(),
        "Phase B manifest missing",
    )

    require(
        store.summary_path.is_file(),
        "Phase B summary missing",
    )

    with store.locked():

        store.initialize(manifest)

        records = store.load_all()

        summary = read_json(
            store.summary_path
        )

        require(
            len(records)
            == EXPECTED_REFERENCE_COUNT,
            "Unexpected Phase B record count",
        )

        require(
            summary["manifest_hash"]
            == store.manifest_hash,
            "Phase B summary manifest mismatch",
        )

        require(
            summary["expected_count"]
            == EXPECTED_REFERENCE_COUNT
            and summary["completed_count"]
            == EXPECTED_REFERENCE_COUNT
            and summary["passed_count"]
            == EXPECTED_REFERENCE_COUNT
            and summary["failed_count"] == 0
            and summary["passed"] is True,
            "Phase B is not fully passed",
        )

        require(
            summary["record_hashes"] == {
                case_id: hash_json(record)
                for case_id, record
                in records.items()
            },
            "Phase B summary record hashes mismatch",
        )

        for selected in selected_cases:

            record = records[
                selected.case.case_id
            ]

            validate_phase_b_record(
                selected,
                record,
            )

            require(
                record["passed"],
                "Failed Phase B baseline",
            )

        baseline = {
            case_id: deterministic_local_result(
                record["local"]
            )
            for case_id, record
            in records.items()
        }

        baseline_metadata = {
            "manifest_hash": store.manifest_hash,
            "summary_hash": hash_json(summary),
            "record_hashes": summary[
                "record_hashes"
            ],
        }

    return baseline, baseline_metadata, manifest


def generate_cases(landmarks):

    cases = []

    skipped = []

    for landmark in landmarks:

        for item in generate_landmark_cases(
            landmark
        ):

            if isinstance(item, RealFramingCase):

                cases.append(item)

            else:

                require(
                    isinstance(item, dict)
                    and item.get("status")
                    == "inside_horizontal_bounds",
                    "Unexpected skipped condition",
                )

                skipped.append(item)

    require(
        len(cases) == EXPECTED_CASE_COUNT,
        "Unexpected generated case count",
    )

    require(
        len(skipped)
        == EXPECTED_SKIPPED_OBSERVERS,
        "Unexpected skipped observer count",
    )

    require(
        len({
            case.case_id
            for case in cases
        }) == len(cases),
        "Duplicate generated case IDs",
    )

    require(
        sum(
            case.disk.altitude_deg < 0.0
            for case in cases
        ) == EXPECTED_BELOW_HORIZON_COUNT,
        "Unexpected below-horizon count",
    )

    return tuple(cases), skipped


def create_manifest(
    cases,
    skipped,
    baseline_metadata,
    phase_b_manifest,
):

    source_hashes = collect_source_hashes(
        ROOT,
        [
            *phase_b_manifest[
                "source_hashes"
            ].keys(),
            "preprocessing/validation/"
            "verify_real_framing_stability.py",
        ],
    )

    for path, expected in phase_b_manifest[
        "source_hashes"
    ].items():

        require(
            source_hashes[path] == expected,
            f"Phase B source changed: {path}",
        )

    return {
        "validation": (
            "real_framing_stability_phase_c"
        ),
        "case_ids": [
            case.case_id
            for case in cases
        ],
        "conditions": [
            describe_case(case)
            for case in cases
        ],
        "skipped_observers": skipped,
        "expected_below_horizon_count": (
            EXPECTED_BELOW_HORIZON_COUNT
        ),
        "local_method": "Nelder-Mead",
        "boundary_count": BOUNDARY_COUNT,
        "relative_tolerance": RTOL,
        "absolute_tolerance": ATOL,
        "fov_roundtrip_enabled": True,
        "phase_b_exact_comparison": True,
        "phase_b_baseline": baseline_metadata,
        "environment": phase_b_manifest[
            "environment"
        ],
        "mesh_hashes": phase_b_manifest[
            "mesh_hashes"
        ],
        "source_hashes": source_hashes,
    }


def verify_fov_roundtrip(case, local):

    framing = local["framing"]

    frame = create_camera_frame(
        case.origin,
        local["grid_azimuth_deg"],
        local["altitude_deg"],
    )

    referenced = case.vertices[
        np.unique(
            case.faces.reshape(-1)
        )
    ]

    landmark_points = project_world_points(
        frame,
        referenced,
    )

    celestial_points = project_directions(
        frame,
        generate_boundary_directions(
            case.disk,
            boundary_count=BOUNDARY_COUNT,
        ),
    )

    result = {}

    for prefix in (
        "minimum",
        "recommended",
    ):

        extents = {}

        for axis in (
            "horizontal",
            "vertical",
        ):

            fov = framing[
                f"{prefix}_{axis}_fov_deg"
            ]

            expected = framing[
                f"{prefix}_{axis}_half_extent"
            ]

            require(
                math.isfinite(fov)
                and 0.0 < fov < 180.0,
                "Invalid FOV",
            )

            recovered = math.tan(
                math.radians(fov) / 2.0
            )

            verify_close(
                recovered,
                expected,
                f"{prefix} {axis} FOV roundtrip",
            )

            result[
                f"{prefix}_{axis}_extent_error"
            ] = abs(
                recovered - expected
            )

            extents[axis] = recovered

        verify_close(
            extents["horizontal"]
            / extents["vertical"],
            case.aspect_ratio,
            f"{prefix} recovered aspect ratio",
        )

        result[
            f"{prefix}_landmark_excess"
        ] = verify_point_containment(
            landmark_points,
            extents["horizontal"],
            extents["vertical"],
        )

        result[
            f"{prefix}_celestial_excess"
        ] = verify_point_containment(
            celestial_points,
            extents["horizontal"],
            extents["vertical"],
        )

    result.update({
        "referenced_vertex_count": len(
            referenced
        ),
        "celestial_boundary_count": len(
            celestial_points
        ),
        "verified": True,
    })

    return result


def compare_baseline(case_id, local, baseline):

    if case_id not in baseline:

        return {
            "applicable": False,
            "matched": None,
            "different_fields": [],
        }

    expected = baseline[case_id]

    actual = deterministic_local_result(
        local
    )

    matched = (
        hash_json(actual)
        == hash_json(expected)
    )

    different_fields = sorted(
        key
        for key in (
            set(actual) | set(expected)
        )
        if key not in actual
        or key not in expected
        or hash_json(actual[key])
        != hash_json(expected[key])
    )

    return {
        "applicable": True,
        "matched": matched,
        "different_fields": different_fields,
    }


def evaluate_case(case, baseline):

    started = perf_counter()

    with warnings.catch_warnings(
        record=True
    ) as captured:

        warnings.simplefilter(
            "always",
            RuntimeWarning,
        )

        local = evaluate_local(case)

        roundtrip = verify_fov_roundtrip(
            case,
            local,
        )

    additional_warnings = [
        str(item.message)
        for item in captured
        if issubclass(
            item.category,
            RuntimeWarning,
        )
    ]

    comparison = compare_baseline(
        case.case_id,
        local,
        baseline,
    )

    issues = []

    if local["runtime_warnings"]:

        issues.append(
            "nelder_mead_runtime_warning"
        )

    if additional_warnings:

        issues.append(
            "verification_runtime_warning"
        )

    if local["successful_runs"] == 0:

        issues.append(
            "no_successful_optimization_runs"
        )

    if (
        comparison["applicable"]
        and not comparison["matched"]
    ):

        issues.append(
            "phase_b_exact_comparison_failed"
        )

    return {
        "case_id": case.case_id,
        "condition": describe_case(case),
        "local": local,
        "fov_roundtrip": roundtrip,
        "phase_b_comparison": comparison,
        "additional_runtime_warnings": (
            additional_warnings
        ),
        "issues": issues,
        "passed": not issues,
        "elapsed_ms": (
            perf_counter() - started
        ) * 1000.0,
    }


def validate_saved_record(
    case,
    record,
    baseline,
):

    require(
        record["condition"]
        == describe_case(case),
        "Saved condition mismatch",
    )

    require(
        record["passed"]
        == (not record["issues"]),
        "Saved status mismatch",
    )

    require(
        record["local"]["method"]
        == "Nelder-Mead",
        "Saved method mismatch",
    )

    require(
        record["phase_b_comparison"]
        == compare_baseline(
            case.case_id,
            record["local"],
            baseline,
        ),
        "Saved Phase B comparison mismatch",
    )

    require(
        record["local"]["verification"][
            "framing_verified"
        ],
        "Saved framing not verified",
    )

    require(
        record["fov_roundtrip"]["verified"],
        "Saved FOV roundtrip not verified",
    )

    require(
        record["fov_roundtrip"][
            "celestial_boundary_count"
        ] == BOUNDARY_COUNT,
        "Saved boundary count mismatch",
    )


def summarize(records, skipped):

    records = list(records)

    local_results = [
        record["local"]
        for record in records
    ]

    comparisons = [
        record["phase_b_comparison"]
        for record in records
        if record["phase_b_comparison"][
            "applicable"
        ]
    ]

    require(
        len(comparisons)
        == EXPECTED_REFERENCE_COUNT,
        "Unexpected Phase B comparison count",
    )

    timings = [
        result["elapsed_ms"]
        for result in local_results
    ]

    improvements = [
        1.0
        - result["objective"]
        / result["initial_objective"]
        for result in local_results
    ]

    landmark_counts = Counter(
        record["condition"]["landmark_id"]
        for record in records
    )

    landmark_summary = {}

    for landmark_id in sorted(
        landmark_counts
    ):

        subset = [
            record
            for record in records
            if record["condition"][
                "landmark_id"
            ] == landmark_id
        ]

        elapsed = [
            record["local"]["elapsed_ms"]
            for record in subset
        ]

        landmark_summary[landmark_id] = {
            "count": len(subset),
            "passed": sum(
                record["passed"]
                for record in subset
            ),
            "mean_elapsed_ms": (
                statistics.mean(elapsed)
            ),
            "median_elapsed_ms": (
                statistics.median(elapsed)
            ),
            "max_elapsed_ms": max(elapsed),
        }

    vertices_checked = sum(
        result["verification"][
            "referenced_vertex_count"
        ]
        for result in local_results
    )

    celestial_points_checked = sum(
        result["verification"][
            "celestial_boundary_count"
        ]
        for result in local_results
    )

    roundtrip_vertices = sum(
        record["fov_roundtrip"][
            "referenced_vertex_count"
        ]
        for record in records
    )

    roundtrip_celestial = sum(
        record["fov_roundtrip"][
            "celestial_boundary_count"
        ]
        for record in records
    )

    require(
        vertices_checked == roundtrip_vertices,
        "Roundtrip vertex count mismatch",
    )

    require(
        celestial_points_checked
        == roundtrip_celestial,
        "Roundtrip celestial count mismatch",
    )

    return {
        "local_optimizations": len(records),
        "landmark_count": len(
            landmark_counts
        ),
        "skipped_observer_count": len(skipped),
        "below_horizon_count": sum(
            record["condition"][
                "celestial_altitude_deg"
            ] < 0.0
            for record in records
        ),
        "phase_b_comparisons": len(
            comparisons
        ),
        "phase_b_exact_matches": sum(
            item["matched"]
            for item in comparisons
        ),
        "objective_non_degradation_count": sum(
            result["objective"]
            <= result["initial_objective"]
            for result in local_results
        ),
        "successful_optimization_cases": sum(
            result["successful_runs"] > 0
            for result in local_results
        ),
        "successful_internal_runs": sum(
            result["successful_runs"]
            for result in local_results
        ),
        "total_internal_runs": sum(
            result["total_runs"]
            for result in local_results
        ),
        "runtime_warning_count": sum(
            len(result["runtime_warnings"])
            for result in local_results
        ) + sum(
            len(record[
                "additional_runtime_warnings"
            ])
            for record in records
        ),
        "total_evaluations": sum(
            result["evaluations"]
            for result in local_results
        ),
        "total_elapsed_ms": math.fsum(timings),
        "mean_elapsed_ms": (
            statistics.mean(timings)
        ),
        "median_elapsed_ms": (
            statistics.median(timings)
        ),
        "p95_elapsed_ms": float(
            np.percentile(timings, 95)
        ),
        "p99_elapsed_ms": float(
            np.percentile(timings, 99)
        ),
        "max_elapsed_ms": max(timings),
        "mean_improvement_fraction": (
            statistics.mean(improvements)
        ),
        "minimum_improvement_fraction": (
            min(improvements)
        ),
        "maximum_improvement_fraction": (
            max(improvements)
        ),
        "referenced_vertices_checked": (
            vertices_checked
        ),
        "celestial_boundary_points_checked": (
            celestial_points_checked
        ),
        "fov_roundtrip_verified_count": sum(
            record["fov_roundtrip"][
                "verified"
            ]
            for record in records
        ),
        "point_containment_checks": (
            2 * (
                vertices_checked
                + celestial_points_checked
                + roundtrip_vertices
                + roundtrip_celestial
            )
        ),
        "maximum_containment_excess": {
            key: max(
                result["verification"][key]
                for result in local_results
            )
            for key in EXCESS_KEYS
        },
        "maximum_roundtrip_containment_excess": {
            key: max(
                record["fov_roundtrip"][key]
                for record in records
            )
            for key in EXCESS_KEYS
        },
        "maximum_roundtrip_extent_error": {
            key: max(
                record["fov_roundtrip"][key]
                for record in records
            )
            for key in (
                "minimum_horizontal_extent_error",
                "minimum_vertical_extent_error",
                "recommended_horizontal_extent_error",
                "recommended_vertical_extent_error",
            )
        },
        "landmark_summary": landmark_summary,
        "issue_counts": dict(
            Counter(
                issue
                for record in records
                for issue in record["issues"]
            )
        ),
        "failed_cases": [
            {
                "case_id": record["case_id"],
                "issues": record["issues"],
                "phase_b_comparison": (
                    record["phase_b_comparison"]
                ),
            }
            for record in records
            if not record["passed"]
        ],
        "global_optimum_verified": False,
        "visibility_verified": False,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    parser.add_argument(
        "--max-new-cases",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    if (
        args.max_new_cases is not None
        and args.max_new_cases < 0
    ):

        parser.error(
            "--max-new-cases must be nonnegative"
        )

    with TestClient(app) as client:

        landmarks = tuple(
            client.app.state.shooting_service
            .landmarks.get_all()
        )

        require(
            len(landmarks)
            == EXPECTED_LANDMARK_COUNT,
            "Unexpected landmark count",
        )

        selected_cases = tuple(
            selected
            for landmark in landmarks
            for selected in select_reference_cases(
                landmark
            )
        )

        (
            baseline,
            baseline_metadata,
            phase_b_manifest,
        ) = verify_phase_b_baseline(
            landmarks,
            selected_cases,
        )

        cases, skipped = generate_cases(
            landmarks
        )

        case_map = {
            case.case_id: case
            for case in cases
        }

        require(
            set(baseline).issubset(case_map),
            "Phase B cases missing from Phase C",
        )

        for selected in selected_cases:

            generated = case_map[
                selected.case.case_id
            ]

            require(
                describe_case(generated)
                == describe_case(selected.case),
                "Phase B generated condition mismatch",
            )

        manifest = create_manifest(
            cases,
            skipped,
            baseline_metadata,
            phase_b_manifest,
        )

        store = ValidationStore(
            args.output
        )

        with store.locked():

            store.initialize(manifest)

            existing = store.load_all()

            for case_id, record in existing.items():

                validate_saved_record(
                    case_map[case_id],
                    record,
                    baseline,
                )

            print()
            print("=== Phase C validation ===")
            print("Expected cases:", len(cases))
            print("Already completed:", len(existing))
            print("Phase B baseline:", len(baseline))
            print("Skipped observers:", len(skipped))
            print("Manifest hash:", store.manifest_hash)
            print("Output:", args.output)

            new_count = 0

            for index, case in enumerate(
                cases,
                start=1,
            ):

                case_id = case.case_id

                if case_id in existing:

                    continue

                if (
                    args.max_new_cases is not None
                    and new_count >= args.max_new_cases
                ):

                    break

                record = evaluate_case(
                    case,
                    baseline,
                )

                store.save_case(
                    case_id,
                    record,
                )

                existing[case_id] = record

                new_count += 1

                local = record["local"]

                status = (
                    "PASS"
                    if record["passed"]
                    else "REVIEW"
                )

                print(
                    f"[{index}/{len(cases)}] "
                    f"{status}: {case_id} "
                    f"objective={local['objective']:.17g} "
                    f"elapsed={local['elapsed_ms']:.3f}ms "
                    f"phase_b="
                    f"{record['phase_b_comparison']['matched']}",
                    flush=True,
                )

                if record["issues"]:

                    print(
                        "Issues:",
                        record["issues"],
                        flush=True,
                    )

            records = store.load_all()

            (
                current_baseline,
                current_metadata,
                current_phase_b_manifest,
            ) = verify_phase_b_baseline(
                landmarks,
                selected_cases,
            )

            require(
                hash_json(current_baseline)
                == hash_json(baseline),
                "Phase B baseline changed",
            )

            current_manifest = create_manifest(
                cases,
                skipped,
                current_metadata,
                current_phase_b_manifest,
            )

            require(
                hash_json(current_manifest)
                == hash_json(manifest),
                "Source or data changed during validation",
            )

            print()
            print("=== Progress ===")
            print("New cases:", new_count)
            print("Completed:", len(records))
            print(
                "Remaining:",
                len(cases) - len(records),
            )

            if len(records) != len(cases):

                print(
                    "PARTIAL: Results saved. "
                    "Run again to resume."
                )

                return

            summary = store.save_summary(
                summarize(
                    records.values(),
                    skipped,
                )
            )

            print()
            print("=== Phase C summary ===")

            for key, value in summary.items():

                if key == "record_hashes":

                    continue

                print(f"{key}: {value}")

            print("Summary:", store.summary_path)

            require(
                summary["passed"],
                "Phase C requires review",
            )

            require(
                summary["phase_b_exact_matches"]
                == EXPECTED_REFERENCE_COUNT,
                "Phase B exact comparison failed",
            )

            print(
                "PASS: Real framing stability verified"
            )


if __name__ == "__main__":

    main()
