"""Verify real framing cases with unsuccessful internal runs."""

from pathlib import Path
from collections import Counter
from time import perf_counter
import argparse
import math
import warnings

from fastapi.testclient import TestClient

from verify_real_framing_quality import (
    evaluate_local,
    evaluate_global,
    DE_MAX_ITERATIONS,
    DE_POPULATION_SIZE,
    app,
)

from verify_real_framing_stability import (
    generate_cases,
    describe_case,
    deterministic_local_result,
    verify_fov_roundtrip,
)

from real_framing_verification import (
    require,
    QUALITY_TOLERANCE,
    RTOL,
    ATOL,
    BOUNDARY_COUNT,
    SEEDS,
)

from framing_validation_store import (
    ValidationStore,
    read_json,
    hash_json,
    hash_array,
    collect_source_hashes,
    get_environment,
)

ROOT = Path(__file__).resolve().parents[2]

QUALITY_ROOT = (
    ROOT
    / "data/visualization/framing_optimization"
    / "real_quality"
)

PHASE_C_ROOT = QUALITY_ROOT / "phase_c_v1"

DEFAULT_OUTPUT = QUALITY_ROOT / "phase_e_v1"

EXPECTED_CASE_COUNT = 17

EXPECTED_PHASE_C_COUNT = 6156

EXPECTED_UNSUCCESSFUL_RUNS = 17


def load_phase_c_baseline():

    manifest = read_json(
        PHASE_C_ROOT / "manifest.json"
    )

    summary = read_json(
        PHASE_C_ROOT / "summary.json"
    )

    require(
        summary["passed"] is True,
        "Phase C did not pass",
    )

    require(
        summary["expected_count"]
        == summary["completed_count"]
        == summary["passed_count"]
        == EXPECTED_PHASE_C_COUNT,
        "Unexpected Phase C case count",
    )

    require(
        summary["failed_count"] == 0,
        "Phase C contains failed cases",
    )

    require(
        hash_json(manifest)
        == summary["manifest_hash"],
        "Phase C manifest hash mismatch",
    )

    store = ValidationStore(PHASE_C_ROOT)

    with store.locked():

        store.initialize(manifest)

        records = store.load_all()

    require(
        len(records) == EXPECTED_PHASE_C_COUNT,
        "Incomplete Phase C records",
    )

    require(
        set(records)
        == set(manifest["case_ids"])
        == set(summary["record_hashes"]),
        "Phase C case ID mismatch",
    )

    affected = {}

    unsuccessful_runs = 0

    for case_id, record in records.items():

        require(
            record["case_id"] == case_id,
            "Phase C case ID mismatch",
        )

        require(
            record["passed"] is True,
            "Unexpected failed Phase C case",
        )

        require(
            hash_json(record)
            == summary["record_hashes"][case_id],
            "Phase C record hash mismatch",
        )

        local = record["local"]

        unsuccessful = (
            local["total_runs"]
            - local["successful_runs"]
        )

        require(
            unsuccessful >= 0,
            "Invalid internal run counts",
        )

        if unsuccessful > 0:

            affected[case_id] = record

            unsuccessful_runs += unsuccessful

    require(
        len(affected) == EXPECTED_CASE_COUNT,
        "Unexpected affected case count",
    )

    require(
        unsuccessful_runs
        == EXPECTED_UNSUCCESSFUL_RUNS,
        "Unexpected unsuccessful run count",
    )

    metadata = {
        "manifest_hash": hash_json(manifest),
        "summary_hash": hash_json(summary),
        "record_hashes": {
            case_id: hash_json(record)
            for case_id, record in affected.items()
        },
        "verified_record_count": len(records),
        "unsuccessful_runs": unsuccessful_runs,
    }

    return manifest, affected, metadata


def create_manifest(
    landmarks,
    cases,
    phase_c_manifest,
    baseline_metadata,
):

    previous_hashes = (
        phase_c_manifest["source_hashes"]
    )

    source_paths = [
        ROOT / name
        for name in previous_hashes
    ]

    source_paths.append(
        Path(__file__).resolve()
    )

    source_hashes = collect_source_hashes(
        ROOT,
        source_paths,
    )

    for name, expected in previous_hashes.items():

        require(
            source_hashes[name] == expected,
            f"Phase C source changed: {name}",
        )

    environment = get_environment()

    require(
        environment
        == phase_c_manifest["environment"],
        "Phase C environment changed",
    )

    mesh_hashes = {}

    for landmark in landmarks:

        expected = phase_c_manifest[
            "mesh_hashes"
        ][landmark.landmark_id]

        require(
            hash_array(landmark.vertices)
            == expected["vertices"],
            "Landmark vertex hash mismatch",
        )

        require(
            hash_array(landmark.faces)
            == expected["faces"],
            "Landmark face hash mismatch",
        )

        mesh_hashes[
            landmark.landmark_id
        ] = expected

    require(
        mesh_hashes
        == phase_c_manifest["mesh_hashes"],
        "Landmark mesh inventory mismatch",
    )

    return {
        "validation":
            "real_framing_unconverged_phase_e",
        "case_ids": [
            case.case_id
            for case in cases
        ],
        "conditions": [
            describe_case(case)
            for case in cases
        ],
        "local_method": "Nelder-Mead",
        "global_method":
            "Differential Evolution",
        "global_seeds": list(SEEDS),
        "global_max_iterations":
            DE_MAX_ITERATIONS,
        "global_population_size":
            DE_POPULATION_SIZE,
        "quality_tolerance":
            QUALITY_TOLERANCE,
        "relative_tolerance": RTOL,
        "absolute_tolerance": ATOL,
        "boundary_count": BOUNDARY_COUNT,
        "fov_roundtrip_enabled": True,
        "phase_c_baseline":
            baseline_metadata,
        "environment": environment,
        "source_hashes": source_hashes,
        "mesh_hashes": mesh_hashes,
        "global_optimum_verified": False,
        "visibility_verified": False,
    }


def compare_phase_c(local, baseline):

    actual = deterministic_local_result(
        local
    )

    expected = deterministic_local_result(
        baseline["local"]
    )

    different_fields = sorted(
        key
        for key in (
            set(actual) | set(expected)
        )
        if (
            key not in actual
            or key not in expected
            or hash_json(actual[key])
            != hash_json(expected[key])
        )
    )

    return {
        "matched": (
            hash_json(actual)
            == hash_json(expected)
        ),
        "different_fields":
            different_fields,
        "actual_hash": hash_json(actual),
        "expected_hash": hash_json(expected),
    }


def evaluate_case(case, baseline):

    started = perf_counter()

    require(
        describe_case(case)
        == baseline["condition"],
        "Phase C condition mismatch",
    )

    with warnings.catch_warnings(
        record=True
    ) as captured:

        warnings.simplefilter(
            "always",
            RuntimeWarning,
        )

        local = evaluate_local(case)

        local_roundtrip = (
            verify_fov_roundtrip(
                case,
                local,
            )
        )

        comparison = compare_phase_c(
            local,
            baseline,
        )

        print(
            f"Nelder-Mead "
            f"objective={local['objective']:.17g} "
            f"phase_c={comparison['matched']} "
            f"runs={local['successful_runs']}"
            f"/{local['total_runs']}",
            flush=True,
        )

        global_results = []

        for seed in SEEDS:

            result = evaluate_global(
                case,
                seed,
            )

            result["fov_roundtrip"] = (
                verify_fov_roundtrip(
                    case,
                    result,
                )
            )

            global_results.append(result)

            print(
                f"DE seed={seed} "
                f"objective={result['objective']:.17g} "
                f"success={result['optimizer_success']} "
                f"elapsed={result['elapsed_ms']:.3f}ms",
                flush=True,
            )

    additional_warnings = [
        str(item.message)
        for item in captured
        if issubclass(
            item.category,
            RuntimeWarning,
        )
    ]

    global_values = [
        result["objective"]
        for result in global_results
    ]

    require(
        all(
            math.isfinite(value)
            and value > 0.0
            for value in [
                local["objective"],
                *global_values,
            ]
        ),
        "Invalid objective value",
    )

    global_best = min(global_values)

    global_worst = max(global_values)

    best_observed = min(
        local["objective"],
        global_best,
    )

    local_gap = (
        local["objective"]
        / best_observed
        - 1.0
    )

    global_gap = (
        global_best
        / best_observed
        - 1.0
    )

    seed_spread = (
        global_worst
        / global_best
        - 1.0
    )

    issues = []

    if not comparison["matched"]:

        issues.append(
            "phase_c_exact_mismatch"
        )

    if (
        hash_json(local_roundtrip)
        != hash_json(
            baseline["fov_roundtrip"]
        )
    ):

        issues.append(
            "phase_c_fov_roundtrip_mismatch"
        )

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

    if local["successful_runs"] == 0:

        issues.append(
            "nelder_mead_no_successful_runs"
        )

    if local["runtime_warnings"]:

        issues.append(
            "nelder_mead_runtime_warning"
        )

    if not all(
        result["optimizer_success"]
        for result in global_results
    ):

        issues.append(
            "global_reference_convergence"
        )

    if any(
        result["runtime_warnings"]
        for result in global_results
    ):

        issues.append(
            "global_reference_runtime_warning"
        )

    if additional_warnings:

        issues.append(
            "additional_runtime_warning"
        )

    return {
        "case_id": case.case_id,
        "condition": describe_case(case),
        "local": local,
        "local_fov_roundtrip":
            local_roundtrip,
        "global_results":
            global_results,
        "phase_c_comparison":
            comparison,
        "phase_c_record_hash":
            hash_json(baseline),
        "best_observed_objective":
            best_observed,
        "nelder_mead_relative_gap":
            local_gap,
        "global_relative_gap":
            global_gap,
        "global_seed_spread":
            seed_spread,
        "additional_runtime_warnings":
            additional_warnings,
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
        record["case_id"] == case.case_id,
        "Saved case ID mismatch",
    )

    require(
        record["condition"]
        == describe_case(case)
        == baseline["condition"],
        "Saved condition mismatch",
    )

    require(
        record["phase_c_record_hash"]
        == hash_json(baseline),
        "Saved baseline hash mismatch",
    )

    require(
        record["phase_c_comparison"]
        == compare_phase_c(
            record["local"],
            baseline,
        ),
        "Saved comparison mismatch",
    )

    require(
        record["local"]["method"]
        == "Nelder-Mead",
        "Unexpected local method",
    )

    require(
        [
            result["seed"]
            for result
            in record["global_results"]
        ] == list(SEEDS),
        "Unexpected global seeds",
    )

    require(
        record["passed"]
        == (not record["issues"]),
        "Saved pass status mismatch",
    )

    require(
        record["local_fov_roundtrip"][
            "verified"
        ] is True,
        "Unverified local FOV",
    )

    for result in record["global_results"]:

        require(
            result["fov_roundtrip"][
                "verified"
            ] is True,
            "Unverified global FOV",
        )

        require(
            result["global_optimum_verified"]
            is False,
            "Unexpected global optimum claim",
        )


def summarize(records):

    records = list(records.values())

    locals_ = [
        record["local"]
        for record in records
    ]

    globals_ = [
        result
        for record in records
        for result
        in record["global_results"]
    ]

    all_results = locals_ + globals_

    roundtrips = [
        record["local_fov_roundtrip"]
        for record in records
    ] + [
        result["fov_roundtrip"]
        for result in globals_
    ]

    issues = Counter(
        issue
        for record in records
        for issue in record["issues"]
    )

    excess_keys = (
        "minimum_landmark_excess",
        "minimum_celestial_excess",
        "recommended_landmark_excess",
        "recommended_celestial_excess",
    )

    extent_error_keys = (
        "minimum_horizontal_extent_error",
        "minimum_vertical_extent_error",
        "recommended_horizontal_extent_error",
        "recommended_vertical_extent_error",
    )

    return {
        "local_optimizations":
            len(locals_),
        "global_optimizations":
            len(globals_),
        "total_optimizations":
            len(all_results),
        "phase_c_exact_matches": sum(
            record["phase_c_comparison"][
                "matched"
            ]
            for record in records
        ),
        "global_successful_optimizations":
            sum(
                result["optimizer_success"]
                for result in globals_
            ),
        "local_successful_internal_runs":
            sum(
                result["successful_runs"]
                for result in locals_
            ),
        "local_total_internal_runs":
            sum(
                result["total_runs"]
                for result in locals_
            ),
        "maximum_nelder_mead_relative_gap":
            max(
                record[
                    "nelder_mead_relative_gap"
                ]
                for record in records
            ),
        "maximum_global_relative_gap":
            max(
                record["global_relative_gap"]
                for record in records
            ),
        "maximum_global_seed_spread":
            max(
                record["global_seed_spread"]
                for record in records
            ),
        "local_evaluations": sum(
            result["evaluations"]
            for result in locals_
        ),
        "global_evaluations": sum(
            result["evaluations"]
            for result in globals_
        ),
        "local_elapsed_ms": sum(
            result["elapsed_ms"]
            for result in locals_
        ),
        "global_elapsed_ms": sum(
            result["elapsed_ms"]
            for result in globals_
        ),
        "runtime_warning_count": (
            sum(
                len(result["runtime_warnings"])
                for result in all_results
            )
            + sum(
                len(
                    record[
                        "additional_runtime_warnings"
                    ]
                )
                for record in records
            )
        ),
        "fov_roundtrip_verified_count":
            sum(
                result["verified"]
                for result in roundtrips
            ),
        "referenced_vertices_checked":
            sum(
                result[
                    "referenced_vertex_count"
                ]
                for result in roundtrips
            ),
        "celestial_boundary_points_checked":
            sum(
                result[
                    "celestial_boundary_count"
                ]
                for result in roundtrips
            ),
        "maximum_containment_excess": {
            key: max(
                result["verification"][key]
                for result in all_results
            )
            for key in excess_keys
        },
        "maximum_roundtrip_containment_excess": {
            key: max(
                result[key]
                for result in roundtrips
            )
            for key in excess_keys
        },
        "maximum_roundtrip_extent_error": {
            key: max(
                result[key]
                for result in roundtrips
            )
            for key in extent_error_keys
        },
        "issue_counts": dict(issues),
        "failed_cases": [
            record["case_id"]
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

    require(
        args.max_new_cases is None
        or args.max_new_cases >= 0,
        "Invalid maximum new case count",
    )

    (
        phase_c_manifest,
        baseline,
        baseline_metadata,
    ) = load_phase_c_baseline()

    with TestClient(app):

        service = app.state.shooting_service

        landmarks = tuple(
            service.landmarks.get_all()
        )

        require(
            len(landmarks) == 11,
            "Unexpected landmark count",
        )

        all_cases, _ = generate_cases(
            landmarks
        )

        case_map = {
            case.case_id: case
            for case in all_cases
        }

        cases = tuple(
            case_map[case_id]
            for case_id in sorted(baseline)
        )

        for case in cases:

            require(
                describe_case(case)
                == baseline[
                    case.case_id
                ]["condition"],
                "Regenerated condition mismatch",
            )

        manifest = create_manifest(
            landmarks,
            cases,
            phase_c_manifest,
            baseline_metadata,
        )

        store = ValidationStore(
            args.output
        )

        with store.locked():

            store.initialize(manifest)

            existing = store.load_all()

            for case_id, record in (
                existing.items()
            ):

                validate_saved_record(
                    case_map[case_id],
                    record,
                    baseline[case_id],
                )

            print()
            print("=== Phase E validation ===")
            print("Expected cases:", len(cases))
            print(
                "Already completed:",
                len(existing),
            )
            print(
                "Verified Phase C records:",
                baseline_metadata[
                    "verified_record_count"
                ],
            )
            print("Output:", args.output)

            new_count = 0

            for case in cases:

                if case.case_id in existing:

                    continue

                if (
                    args.max_new_cases
                    is not None
                    and new_count
                    >= args.max_new_cases
                ):

                    break

                print()
                print(
                    f"Case: {case.case_id}",
                    flush=True,
                )

                record = evaluate_case(
                    case,
                    baseline[case.case_id],
                )

                validate_saved_record(
                    case,
                    record,
                    baseline[case.case_id],
                )

                store.save_case(
                    case.case_id,
                    record,
                )

                new_count += 1

                status = (
                    "PASS"
                    if record["passed"]
                    else "FAIL"
                )

                print(
                    f"[{len(existing) + new_count}"
                    f"/{len(cases)}] "
                    f"{status}: {case.case_id} "
                    f"local_gap="
                    f"{record['nelder_mead_relative_gap']:.12g} "
                    f"seed_spread="
                    f"{record['global_seed_spread']:.12g} "
                    f"issues={record['issues']}",
                    flush=True,
                )

            records = store.load_all()

            (
                current_phase_c_manifest,
                _,
                current_baseline_metadata,
            ) = load_phase_c_baseline()

            current_manifest = (
                create_manifest(
                    landmarks,
                    cases,
                    current_phase_c_manifest,
                    current_baseline_metadata,
                )
            )

            require(
                hash_json(current_manifest)
                == hash_json(manifest),
                "Validation inputs changed",
            )

            print()
            print("=== Progress ===")
            print("New cases:", new_count)
            print("Completed:", len(records))
            print(
                "Remaining:",
                len(cases) - len(records),
            )

            if len(records) < len(cases):

                print(
                    "PARTIAL: Results saved. "
                    "Run again to resume."
                )

                return

            summary = summarize(records)

            store.save_summary(summary)

            saved_summary = read_json(
                args.output / "summary.json"
            )

            print()
            print("=== Phase E summary ===")

            for key, value in (
                saved_summary.items()
            ):

                if key == "record_hashes":

                    continue

                print(f"{key}: {value}")

            require(
                saved_summary["passed"]
                is True,
                "Phase E contains failed cases",
            )

            require(
                summary[
                    "phase_c_exact_matches"
                ] == EXPECTED_CASE_COUNT,
                "Phase C reproduction failed",
            )

            require(
                summary[
                    "global_successful_optimizations"
                ] == (
                    EXPECTED_CASE_COUNT
                    * len(SEEDS)
                ),
                "Global convergence failed",
            )

            require(
                summary[
                    "fov_roundtrip_verified_count"
                ] == (
                    EXPECTED_CASE_COUNT
                    * (1 + len(SEEDS))
                ),
                "Incomplete FOV verification",
            )

            print()
            print(
                "PASS: Real framing "
                "unconverged cases verified"
            )


if __name__ == "__main__":
    main()
