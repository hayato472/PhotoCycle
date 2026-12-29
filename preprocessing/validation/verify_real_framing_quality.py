"""Resumable numerical quality validation for real landmarks."""

import argparse
import math
import warnings

from collections import Counter
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.optimization.framing_optimizer import (
    optimize_camera_framing,
)

from global_framing_reference import (
    calculate_global_reference,
)

from real_framing_selection import (
    select_reference_cases,
)

from real_framing_verification import (
    QUALITY_TOLERANCE,
    RTOL,
    ATOL,
    BOUNDARY_COUNT,
    SEEDS,
    require,
    verify_local_result,
    verify_framing_geometry,
)

from framing_validation_store import (
    ValidationStore,
    collect_source_hashes,
    get_environment,
    hash_array,
    hash_json,
)


ROOT = Path(__file__).resolve().parents[2]

DEFAULT_OUTPUT = (
    ROOT
    / "data/visualization/framing_optimization"
    / "real_quality/phase_b_v1"
)

EXPECTED_CASE_COUNT = 132

DE_MAX_ITERATIONS = 1000

DE_POPULATION_SIZE = 30


def describe_case(selected):

    case = selected.case

    return {
        "case_id": case.case_id,
        "condition_index": selected.condition_index,
        "requested_distance_m": (
            selected.requested_distance_m
        ),
        "distance_substituted": (
            selected.distance_substituted
        ),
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


def create_manifest(landmarks, selected_cases):

    mesh_hashes = {}

    for landmark in landmarks:

        mesh_hashes[landmark.landmark_id] = {
            "vertices": hash_array(
                landmark.vertices
            ),
            "faces": hash_array(
                landmark.faces
            ),
            "vertex_count": len(
                landmark.vertices
            ),
            "face_count": len(
                landmark.faces
            ),
            "geometry_source": (
                landmark.geometry_source
            ),
            "geometry_verified": (
                landmark.geometry_verified
            ),
        }

    return {
        "validation": "real_framing_quality_phase_b",
        "case_ids": [
            item.case.case_id
            for item in selected_cases
        ],
        "conditions": [
            describe_case(item)
            for item in selected_cases
        ],
        "quality_tolerance": QUALITY_TOLERANCE,
        "relative_tolerance": RTOL,
        "absolute_tolerance": ATOL,
        "boundary_count": BOUNDARY_COUNT,
        "local_method": "Nelder-Mead",
        "global_method": "Differential Evolution",
        "global_seeds": list(SEEDS),
        "global_max_iterations": DE_MAX_ITERATIONS,
        "global_population_size": DE_POPULATION_SIZE,
        "environment": get_environment(),
        "mesh_hashes": mesh_hashes,
        "source_hashes": collect_source_hashes(
            ROOT,
            [
                "backend/src",
                "backend/requirements.txt",
                "preprocessing/validation/"
                "real_framing_cases.py",
                "preprocessing/validation/"
                "real_framing_selection.py",
                "preprocessing/validation/"
                "real_framing_verification.py",
                "preprocessing/validation/"
                "global_framing_reference.py",
                "preprocessing/validation/"
                "framing_validation_store.py",
                "preprocessing/validation/"
                "verify_real_framing_quality.py",
            ],
        ),
    }


def runtime_warning_messages(captured):

    return [
        str(item.message)
        for item in captured
        if issubclass(
            item.category,
            RuntimeWarning,
        )
    ]


def evaluate_local(case):

    started = perf_counter()

    with warnings.catch_warnings(
        record=True
    ) as captured:

        warnings.simplefilter(
            "always",
            RuntimeWarning,
        )

        result = optimize_camera_framing(
            *case.scene,
            method="Nelder-Mead",
            **case.options,
        )

    elapsed_ms = (
        perf_counter() - started
    ) * 1000.0

    verification = verify_local_result(
        case,
        result,
    )

    return {
        "method": result.method,
        "initial_objective": (
            result.initial_objective
        ),
        "objective": result.final_objective,
        "grid_azimuth_deg": (
            result.camera_grid_azimuth_deg
        ),
        "altitude_deg": (
            result.camera_altitude_deg
        ),
        "evaluations": result.evaluation_count,
        "feasible_evaluations": (
            result.feasible_evaluation_count
        ),
        "infeasible_evaluations": (
            result.infeasible_evaluation_count
        ),
        "successful_runs": sum(
            run.success
            for run in result.runs
        ),
        "total_runs": len(result.runs),
        "elapsed_ms": elapsed_ms,
        "runtime_warnings": (
            runtime_warning_messages(captured)
        ),
        "framing": asdict(result.framing),
        "verification": verification,
        "global_optimum_verified": False,
    }


def evaluate_global(case, seed):

    started = perf_counter()

    with warnings.catch_warnings(
        record=True
    ) as captured:

        warnings.simplefilter(
            "always",
            RuntimeWarning,
        )

        result = calculate_global_reference(
            *case.scene,
            seed=seed,
            max_iterations=DE_MAX_ITERATIONS,
            population_size=DE_POPULATION_SIZE,
            **case.options,
        )

    elapsed_ms = (
        perf_counter() - started
    ) * 1000.0

    require(
        math.isfinite(result.objective)
        and result.objective > 0.0,
        "Invalid global objective",
    )

    require(
        result.objective
        == result.framing.minimum_vertical_half_extent,
        "Global objective mismatch",
    )

    require(
        result.evaluations
        == result.feasible_evaluations
        + result.infeasible_evaluations,
        "Global evaluation count mismatch",
    )

    require(
        not result.global_optimum_verified,
        "Unexpected global optimum claim",
    )

    frame = create_camera_frame(
        case.origin,
        result.grid_azimuth_deg,
        result.altitude_deg,
    )

    verification = verify_framing_geometry(
        case,
        frame,
        result.framing,
    )

    return {
        "seed": seed,
        "objective": result.objective,
        "grid_azimuth_deg": (
            result.grid_azimuth_deg
        ),
        "altitude_deg": result.altitude_deg,
        "evaluations": result.evaluations,
        "feasible_evaluations": (
            result.feasible_evaluations
        ),
        "infeasible_evaluations": (
            result.infeasible_evaluations
        ),
        "optimizer_success": (
            result.optimizer_success
        ),
        "optimizer_message": (
            result.optimizer_message
        ),
        "elapsed_ms": elapsed_ms,
        "runtime_warnings": (
            runtime_warning_messages(captured)
        ),
        "framing": asdict(result.framing),
        "verification": verification,
        "global_optimum_verified": False,
    }


def evaluate_case(selected):

    case = selected.case

    started = perf_counter()

    local = evaluate_local(case)

    print(
        f"Nelder-Mead objective="
        f"{local['objective']:.17g} "
        f"elapsed={local['elapsed_ms']:.3f}ms",
        flush=True,
    )

    global_results = []

    for seed in SEEDS:

        result = evaluate_global(
            case,
            seed,
        )

        global_results.append(result)

        print(
            f"DE seed={seed} "
            f"objective={result['objective']:.17g} "
            f"success={result['optimizer_success']} "
            f"elapsed={result['elapsed_ms']:.3f}ms",
            flush=True,
        )

    global_values = [
        result["objective"]
        for result in global_results
    ]

    global_best = min(global_values)

    global_worst = max(global_values)

    best_observed = min(
        local["objective"],
        global_best,
    )

    local_gap = (
        local["objective"] / best_observed
        - 1.0
    )

    global_gap = (
        global_best / best_observed
        - 1.0
    )

    seed_spread = (
        global_worst / global_best
        - 1.0
    )

    issues = []

    if local_gap > QUALITY_TOLERANCE:

        issues.append(
            "nelder_mead_quality"
        )

    if global_gap > QUALITY_TOLERANCE:

        issues.append(
            "global_reference_quality"
        )

    if seed_spread > QUALITY_TOLERANCE:

        issues.append(
            "global_reference_seed_spread"
        )

    if local["runtime_warnings"]:

        issues.append(
            "nelder_mead_runtime_warning"
        )

    if local["successful_runs"] == 0:

        issues.append(
            "nelder_mead_no_successful_runs"
        )

    if not all(
        item["optimizer_success"]
        for item in global_results
    ):

        issues.append(
            "global_reference_convergence"
        )

    if any(
        item["runtime_warnings"]
        for item in global_results
    ):

        issues.append(
            "global_reference_runtime_warning"
        )

    return {
        "case_id": case.case_id,
        "condition": describe_case(selected),
        "local": local,
        "global_results": global_results,
        "best_observed_objective": best_observed,
        "nelder_mead_relative_gap": local_gap,
        "global_relative_gap": global_gap,
        "global_seed_spread": seed_spread,
        "issues": issues,
        "passed": not issues,
        "elapsed_ms": (
            perf_counter() - started
        ) * 1000.0,
    }


def validate_saved_record(selected, record):

    require(
        record["condition"]
        == describe_case(selected),
        "Saved condition mismatch",
    )

    require(
        [
            item["seed"]
            for item in record["global_results"]
        ] == list(SEEDS),
        "Saved seed mismatch",
    )

    require(
        record["passed"]
        == (not record["issues"]),
        "Saved pass status mismatch",
    )

    require(
        record["local"]["method"]
        == "Nelder-Mead",
        "Saved method mismatch",
    )


def summarize(records):

    records = list(records)

    local_results = [
        item["local"]
        for item in records
    ]

    global_results = [
        result
        for item in records
        for result in item["global_results"]
    ]

    all_results = (
        local_results + global_results
    )

    issue_counts = Counter(
        issue
        for item in records
        for issue in item["issues"]
    )

    excess_keys = (
        "minimum_landmark_excess",
        "minimum_celestial_excess",
        "recommended_landmark_excess",
        "recommended_celestial_excess",
    )

    maximum_excess = {
        key: max(
            item["verification"][key]
            for item in all_results
        )
        for key in excess_keys
    }

    return {
        "quality_tolerance": QUALITY_TOLERANCE,
        "local_optimizations": len(local_results),
        "global_optimizations": len(global_results),
        "global_converged": sum(
            item["optimizer_success"]
            for item in global_results
        ),
        "nelder_mead_quality_passed": sum(
            item["nelder_mead_relative_gap"]
            <= QUALITY_TOLERANCE
            for item in records
        ),
        "global_quality_passed": sum(
            item["global_relative_gap"]
            <= QUALITY_TOLERANCE
            for item in records
        ),
        "global_seed_consistency_passed": sum(
            item["global_seed_spread"]
            <= QUALITY_TOLERANCE
            for item in records
        ),
        "nelder_mead_max_relative_gap": max(
            item["nelder_mead_relative_gap"]
            for item in records
        ),
        "global_max_relative_gap": max(
            item["global_relative_gap"]
            for item in records
        ),
        "global_max_seed_spread": max(
            item["global_seed_spread"]
            for item in records
        ),
        "nelder_mead_runtime_warnings": sum(
            len(item["runtime_warnings"])
            for item in local_results
        ),
        "global_runtime_warnings": sum(
            len(item["runtime_warnings"])
            for item in global_results
        ),
        "nelder_mead_total_elapsed_ms": math.fsum(
            item["elapsed_ms"]
            for item in local_results
        ),
        "global_total_elapsed_ms": math.fsum(
            item["elapsed_ms"]
            for item in global_results
        ),
        "nelder_mead_total_evaluations": sum(
            item["evaluations"]
            for item in local_results
        ),
        "global_total_evaluations": sum(
            item["evaluations"]
            for item in global_results
        ),
        "referenced_vertices_checked": sum(
            item["verification"][
                "referenced_vertex_count"
            ]
            for item in all_results
        ),
        "celestial_boundary_points_checked": sum(
            item["verification"][
                "celestial_boundary_count"
            ]
            for item in all_results
        ),
        "maximum_containment_excess": maximum_excess,
        "issue_counts": dict(issue_counts),
        "failed_cases": [
            {
                "case_id": item["case_id"],
                "issues": item["issues"],
            }
            for item in records
            if not item["passed"]
        ],
        "global_optimum_verified": False,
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
        help="Maximum new cases to process",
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
            len(landmarks) == 11,
            "Unexpected landmark count",
        )

        selected_cases = tuple(
            item
            for landmark in landmarks
            for item in select_reference_cases(
                landmark
            )
        )

        require(
            len(selected_cases)
            == EXPECTED_CASE_COUNT,
            "Unexpected case count",
        )

        manifest = create_manifest(
            landmarks,
            selected_cases,
        )

        store = ValidationStore(
            args.output
        )

        with store.locked():

            store.initialize(manifest)

            existing = store.load_all()

            for selected in selected_cases:

                case_id = selected.case.case_id

                if case_id in existing:

                    validate_saved_record(
                        selected,
                        existing[case_id],
                    )

            print()
            print("=== Phase B validation ===")
            print("Expected cases:", len(selected_cases))
            print("Already completed:", len(existing))
            print("Output:", args.output)
            print("Manifest hash:", store.manifest_hash)

            new_count = 0

            for index, selected in enumerate(
                selected_cases,
                start=1,
            ):

                case_id = selected.case.case_id

                if case_id in existing:

                    print(
                        f"[{index}/132] "
                        f"SKIP: {case_id}",
                        flush=True,
                    )

                    continue

                if (
                    args.max_new_cases is not None
                    and new_count >= args.max_new_cases
                ):

                    break

                print()
                print(
                    f"=== [{index}/132] "
                    f"{case_id} ===",
                    flush=True,
                )

                record = evaluate_case(
                    selected
                )

                store.save_case(
                    case_id,
                    record,
                )

                existing[case_id] = record

                new_count += 1

                print(
                    "Nelder-Mead relative gap:",
                    record["nelder_mead_relative_gap"],
                )

                print(
                    "Global relative gap:",
                    record["global_relative_gap"],
                )

                print(
                    "Global seed spread:",
                    record["global_seed_spread"],
                )

                print(
                    "PASS"
                    if record["passed"]
                    else f"REVIEW: {record['issues']}",
                    flush=True,
                )

            records = store.load_all()

            print()
            print("=== Progress ===")
            print("New cases:", new_count)
            print("Completed:", len(records))
            print(
                "Remaining:",
                EXPECTED_CASE_COUNT - len(records),
            )

            current_manifest = create_manifest(
                landmarks,
                selected_cases,
            )

            require(
                hash_json(current_manifest)
                == hash_json(manifest),
                "Source or data changed during validation",
            )

            if len(records) != EXPECTED_CASE_COUNT:

                print(
                    "PARTIAL: Results saved. "
                    "Run again to resume."
                )

                return

            summary = store.save_summary(
                summarize(records.values())
            )

            print()
            print("=== Phase B summary ===")

            for key, value in summary.items():

                if key == "record_hashes":

                    continue

                print(f"{key}: {value}")

            print(
                "Summary:",
                store.summary_path,
            )

            require(
                summary["passed"],
                "Phase B requires review",
            )

            print(
                "PASS: Real framing quality verified"
            )


if __name__ == "__main__":

    main()
