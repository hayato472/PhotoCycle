"""Compare local framing optimizers with independent global searches."""

from pathlib import Path
from datetime import datetime, timezone
from time import perf_counter

import json
import math
import warnings

from verify_framing_numerical_stability import create_cases

from global_framing_reference import (
    calculate_global_reference,
)

from src.algorithm.optimization.framing_optimizer import (
    optimize_camera_framing,
)


SEEDS = (42, 123, 2026)

RELATIVE_TOLERANCE = 1e-8

OUTPUT_DIR = Path(
    "data/visualization/framing_optimization"
)


def evaluate_local(scene, options, method):

    started = perf_counter()

    with warnings.catch_warnings(record=True) as caught:

        warnings.simplefilter(
            "always",
            RuntimeWarning,
        )

        result = optimize_camera_framing(
            *scene,
            method=method,
            **options,
        )

    elapsed_ms = (
        perf_counter() - started
    ) * 1000

    assert result.framing_verified
    assert not result.global_optimum_verified
    assert math.isfinite(result.final_objective)
    assert result.final_objective > 0

    assert (
        result.final_objective
        <= result.initial_objective
    )

    runtime_warnings = [
        str(item.message)
        for item in caught
        if issubclass(
            item.category,
            RuntimeWarning,
        )
    ]

    return {
        "method": method,
        "objective": result.final_objective,
        "initial_objective": result.initial_objective,
        "grid_azimuth_deg": result.camera_grid_azimuth_deg,
        "altitude_deg": result.camera_altitude_deg,
        "minimum_vertical_fov_deg": (
            result.framing.minimum_vertical_fov_deg
        ),
        "evaluations": result.evaluation_count,
        "successful_runs": sum(
            run.success for run in result.runs
        ),
        "total_runs": len(result.runs),
        "runtime_warnings": runtime_warnings,
        "elapsed_ms": elapsed_ms,
        "framing_verified": True,
    }


def evaluate_global(scene, options, seed):

    started = perf_counter()

    with warnings.catch_warnings():

        warnings.simplefilter(
            "error",
            RuntimeWarning,
        )

        result = calculate_global_reference(
            *scene,
            seed=seed,
            **options,
        )

    elapsed_ms = (
        perf_counter() - started
    ) * 1000

    assert result.framing.framing_verified
    assert not result.global_optimum_verified
    assert math.isfinite(result.objective)
    assert result.objective > 0

    return {
        "seed": seed,
        "objective": result.objective,
        "grid_azimuth_deg": result.grid_azimuth_deg,
        "altitude_deg": result.altitude_deg,
        "evaluations": result.evaluations,
        "feasible_evaluations": (
            result.feasible_evaluations
        ),
        "infeasible_evaluations": (
            result.infeasible_evaluations
        ),
        "optimizer_success": result.optimizer_success,
        "optimizer_message": result.optimizer_message,
        "elapsed_ms": elapsed_ms,
        "framing_verified": True,
    }


def main():

    cases = create_cases()

    assert len(cases) == 46

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S")

    output_path = OUTPUT_DIR / (
        f"global_quality_{timestamp}.json"
    )

    records = []

    failures = []

    for index, (name, scene, options) in enumerate(
        cases,
        start=1,
    ):

        print()
        print(
            f"=== [{index}/{len(cases)}] {name} ===",
            flush=True,
        )

        nelder = evaluate_local(
            scene,
            options,
            "Nelder-Mead",
        )

        powell = evaluate_local(
            scene,
            options,
            "Powell",
        )

        global_results = []

        for seed in SEEDS:

            result = evaluate_global(
                scene,
                options,
                seed,
            )

            global_results.append(result)

            print(
                f"DE seed={seed} "
                f"objective={result['objective']:.17g} "
                f"success={result['optimizer_success']} "
                f"evaluations={result['evaluations']} "
                f"elapsed={result['elapsed_ms']:.3f}ms",
                flush=True,
            )

        global_best = min(
            item["objective"]
            for item in global_results
        )

        global_worst = max(
            item["objective"]
            for item in global_results
        )

        best_observed = min(
            global_best,
            nelder["objective"],
            powell["objective"],
        )

        nelder_gap = (
            nelder["objective"]
            / best_observed
            - 1.0
        )

        powell_gap = (
            powell["objective"]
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

        if nelder_gap > RELATIVE_TOLERANCE:
            issues.append("nelder_mead_quality")

        if nelder["runtime_warnings"]:
            issues.append("nelder_mead_runtime_warning")

        if seed_spread > RELATIVE_TOLERANCE:
            issues.append("global_reference_seed_spread")

        if global_gap > RELATIVE_TOLERANCE:
            issues.append("global_reference_quality")

        if not all(
            item["optimizer_success"]
            for item in global_results
        ):
            issues.append("global_reference_convergence")

        record = {
            "case": name,
            "options": options,
            "nelder_mead": nelder,
            "powell": powell,
            "global_results": global_results,
            "best_observed_objective": best_observed,
            "nelder_relative_gap": nelder_gap,
            "powell_relative_gap": powell_gap,
            "global_relative_gap": global_gap,
            "global_seed_spread": seed_spread,
            "issues": issues,
        }

        records.append(record)

        if issues:
            failures.append(name)

        print(
            f"Nelder-Mead: {nelder['objective']:.17g}",
            flush=True,
        )

        print(
            f"Powell: {powell['objective']:.17g}",
            flush=True,
        )

        print(
            f"Nelder-Mead relative gap: {nelder_gap:.12e}",
            flush=True,
        )

        print(
            f"Powell relative gap: {powell_gap:.12e}",
            flush=True,
        )

        print(
            f"Global seed spread: {seed_spread:.12e}",
            flush=True,
        )

        print(
            "PASS" if not issues else f"REVIEW: {issues}",
            flush=True,
        )

        # Save after each completed case.
        output_path.write_text(
            json.dumps(
                {
                    "completed_cases": len(records),
                    "expected_cases": len(cases),
                    "relative_tolerance": RELATIVE_TOLERANCE,
                    "seeds": SEEDS,
                    "records": records,
                    "failures": failures,
                },
                indent=2,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

    print()
    print("=== Global framing quality summary ===")

    print("Cases:", len(records))
    print("Local optimizations:", len(records) * 2)
    print("Global optimizations:", len(records) * len(SEEDS))

    print(
        "Nelder-Mead max relative gap:",
        max(
            item["nelder_relative_gap"]
            for item in records
        ),
    )

    print(
        "Powell max relative gap:",
        max(
            item["powell_relative_gap"]
            for item in records
        ),
    )

    print(
        "Global max seed spread:",
        max(
            item["global_seed_spread"]
            for item in records
        ),
    )

    print(
        "Nelder-Mead runtime warnings:",
        sum(
            len(item["nelder_mead"]["runtime_warnings"])
            for item in records
        ),
    )

    print(
        "Powell runtime warnings:",
        sum(
            len(item["powell"]["runtime_warnings"])
            for item in records
        ),
    )

    print(
        "Nelder-Mead total elapsed ms:",
        sum(
            item["nelder_mead"]["elapsed_ms"]
            for item in records
        ),
    )

    print(
        "Powell total elapsed ms:",
        sum(
            item["powell"]["elapsed_ms"]
            for item in records
        ),
    )

    print(
        "DE total elapsed ms:",
        sum(
            result["elapsed_ms"]
            for item in records
            for result in item["global_results"]
        ),
    )

    print("Passed cases:", len(records) - len(failures))
    print("Review required:", len(failures))

    for name in failures:
        print("REVIEW:", name)

    print("Output:", output_path)

    if failures:
        raise AssertionError(
            "Global framing quality requires review"
        )

    print("PASS: Global framing quality validation")


if __name__ == "__main__":
    main()
