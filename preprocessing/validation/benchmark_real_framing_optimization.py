"""Repeated real-landmark framing optimizer benchmark."""

import argparse
import hashlib
import importlib.util
import math
import os
import platform
import resource
import statistics
import sys
import warnings

from dataclasses import fields, is_dataclass, asdict
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import scipy
import shapely

from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.optimization.framing_optimizer import (
    optimize_camera_framing,
)

from real_framing_selection import (
    select_reference_cases,
)

from real_framing_verification import (
    verify_local_result,
)

from framing_validation_store import (
    atomic_write_json,
    hash_json,
    hash_file,
    hash_array,
    read_json,
    collect_source_hashes,
)


ROOT = Path(__file__).resolve().parents[2]

BACKUPS = Path.home() / "photocycle_backups"

OUTPUT = (
    ROOT
    / "data/visualization/framing_optimization"
    / "benchmark/phase_d_v1"
)

QUALITY_ROOT = (
    ROOT
    / "data/visualization/framing_optimization"
    / "real_quality"
)

OPTIMIZER_PATHS = {
    "A": (
        BACKUPS
        / "framing_before_optimization_20261228_162151"
        / "framing_optimizer.py"
    ),
    "B": (
        BACKUPS
        / "framing_prepared_integrated_20261228_163101"
        / "framing_optimizer.py"
    ),
    "C": (
        ROOT
        / "backend/src/algorithm/optimization"
        / "framing_optimizer.py"
    ),
}

EXPECTED_OPTIMIZER_HASHES = {
    "A": (
        "df472453c91341eff53a08c2006fb36d104"
        "b991121ebeb896471a310d735e563"
    ),
    "B": (
        "b5272643af00f5a359c8a3d16fc4a9e0"
        "ab28ac10ed92bbb38859c6cda0db75d9"
    ),
    "C": (
        "c5153fed558cf83bf86f8daab750dad317"
        "7821755855f81aa174d60bf377175b"
    ),
}

THREAD_VARIABLES = (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "PYTHONHASHSEED",
)


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def load_optimizer(version):

    path = OPTIMIZER_PATHS[version]

    require(
        hash_file(path)
        == EXPECTED_OPTIMIZER_HASHES[version],
        f"Optimizer hash mismatch: {version}",
    )

    if version == "C":
        return optimize_camera_framing

    name = f"phase_d_optimizer_{version}"

    spec = importlib.util.spec_from_file_location(
        name,
        path,
    )

    require(
        spec is not None and spec.loader is not None,
        f"Cannot load optimizer: {path}",
    )

    module = importlib.util.module_from_spec(spec)

    sys.modules[name] = module

    spec.loader.exec_module(module)

    return module.optimize_camera_framing


def canonical_result(value):

    if isinstance(value, np.ndarray):

        return {
            "array_dtype": value.dtype.str,
            "array_shape": list(value.shape),
            "array_hash": hash_array(value),
        }

    if is_dataclass(value):

        return {
            field.name: canonical_result(
                getattr(value, field.name)
            )
            for field in fields(value)
            if field.name != "elapsed_ms"
        }

    if isinstance(value, (tuple, list)):

        return [
            canonical_result(item)
            for item in value
        ]

    if isinstance(value, dict):

        return {
            key: canonical_result(item)
            for key, item in value.items()
        }

    if isinstance(value, np.generic):

        return value.item()

    return value


def environment():

    return {
        "python": sys.version,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "shapely": shapely.__version__,
        "geos": shapely.geos_version_string,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "cpu_affinity": sorted(
            os.sched_getaffinity(0)
        ),
        "thread_variables": {
            name: os.environ.get(name)
            for name in THREAD_VARIABLES
        },
        "numpy_config": np.show_config(
            mode="dicts"
        ),
        "scipy_config": scipy.show_config(
            mode="dicts"
        ),
    }


def load_baseline(phase, case_id):

    directory = QUALITY_ROOT / phase

    manifest = read_json(
        directory / "manifest.json"
    )

    summary = read_json(
        directory / "summary.json"
    )

    document = read_json(
        directory / "cases" / f"{case_id}.json"
    )

    record = document["record"]

    require(
        summary["passed"] is True,
        f"Baseline did not pass: {phase}",
    )

    require(
        document["case_id"] == case_id,
        "Baseline case ID mismatch",
    )

    require(
        document["manifest_hash"]
        == hash_json(manifest)
        == summary["manifest_hash"],
        "Baseline manifest mismatch",
    )

    require(
        document["record_hash"]
        == hash_json(record)
        == summary["record_hashes"][case_id],
        "Baseline record hash mismatch",
    )

    require(
        record["passed"] is True,
        "Baseline case failed",
    )

    return record


def verify_baseline(result, baseline, label):

    expected = baseline["local"]

    actual = {
        "method": result.method,
        "initial_objective": result.initial_objective,
        "objective": result.final_objective,
        "grid_azimuth_deg": (
            result.camera_grid_azimuth_deg
        ),
        "altitude_deg": result.camera_altitude_deg,
        "evaluations": result.evaluation_count,
        "feasible_evaluations": (
            result.feasible_evaluation_count
        ),
        "infeasible_evaluations": (
            result.infeasible_evaluation_count
        ),
        "successful_runs": sum(
            run.success for run in result.runs
        ),
        "total_runs": len(result.runs),
        "framing": asdict(result.framing),
        "global_optimum_verified": (
            result.global_optimum_verified
        ),
    }

    for key, value in actual.items():

        require(
            value == expected[key],
            f"{label}: baseline mismatch: {key}",
        )

    return len(actual)


def timing_summary(records):

    timings = np.asarray(
        [
            record["elapsed_ms"]
            for record in records
        ],
        dtype=np.float64,
    )

    total = math.fsum(timings.tolist())

    return {
        "count": len(records),
        "total_elapsed_ms": total,
        "mean_elapsed_ms": float(
            np.mean(timings)
        ),
        "median_elapsed_ms": float(
            np.median(timings)
        ),
        "p95_elapsed_ms": float(
            np.percentile(timings, 95)
        ),
        "p99_elapsed_ms": float(
            np.percentile(timings, 99)
        ),
        "max_elapsed_ms": float(
            np.max(timings)
        ),
        "min_elapsed_ms": float(
            np.min(timings)
        ),
        "throughput_per_second": (
            len(records) * 1000 / total
        ),
        "total_evaluations": sum(
            record["evaluations"]
            for record in records
        ),
        "total_internal_runs": sum(
            record["total_runs"]
            for record in records
        ),
        "successful_internal_runs": sum(
            record["successful_runs"]
            for record in records
        ),
    }


def evaluate(optimizer, case):

    with warnings.catch_warnings():

        warnings.simplefilter(
            "error",
            RuntimeWarning,
        )

        started = perf_counter_ns()

        result = optimizer(
            *case.scene,
            method="Nelder-Mead",
            **case.options,
        )

        elapsed_ms = (
            perf_counter_ns() - started
        ) / 1_000_000

    return result, elapsed_ms


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--version",
        required=True,
        choices=("A", "B", "C"),
    )

    parser.add_argument(
        "--round",
        type=int,
        required=True,
        choices=(1, 2, 3),
    )

    parser.add_argument(
        "--smoke",
        action="store_true",
    )

    args = parser.parse_args()

    optimizer = load_optimizer(
        args.version
    )

    mode = "smoke" if args.smoke else "full"

    output_path = (
        OUTPUT
        / (
            f"{mode}_{args.version}"
            f"_round{args.round}.json"
        )
    )

    require(
        not output_path.exists(),
        f"Output already exists: {output_path}",
    )

    source_paths = [
        ROOT / "backend/src",
        ROOT / "backend/requirements.txt",
        ROOT / "preprocessing/validation",
    ]

    source_hashes = collect_source_hashes(
        ROOT,
        source_paths,
    )

    runtime = environment()

    records = []
    warmup_records = []
    mesh_hashes = {}
    baselines = {}

    with TestClient(app) as client:

        landmarks = tuple(
            client.app.state.shooting_service
            .landmarks.get_all()
        )

        require(
            len(landmarks) == 11,
            "Expected 11 landmarks",
        )

        cases = []
        warmups = []

        for landmark in landmarks:

            selected = select_reference_cases(
                landmark
            )

            require(
                len(selected) == 12,
                "Expected 12 reference conditions",
            )

            mesh_hashes[landmark.landmark_id] = {
                "vertices": hash_array(
                    landmark.vertices
                ),
                "faces": hash_array(
                    landmark.faces
                ),
            }

            warmup = next(
                item.case
                for item in selected
                if item.condition_index == 6
            )

            warmups.append(warmup)

            if args.smoke:

                cases.append(warmup)

            else:

                cases.extend(
                    item.case
                    for item in selected
                )

        expected_count = (
            11 if args.smoke else 132
        )

        require(
            len(cases) == expected_count,
            "Unexpected case count",
        )

        require(
            len({
                case.case_id
                for case in cases
            }) == expected_count,
            "Duplicate case IDs",
        )

        print()
        print("=== Loading baseline records ===")

        for case in cases:

            baselines[case.case_id] = {
                "B": load_baseline(
                    "phase_b_v1",
                    case.case_id,
                ),
                "C": load_baseline(
                    "phase_c_v1",
                    case.case_id,
                ),
            }

        print("Baselines:", len(baselines))

        print()
        print("=== Warmup ===")

        for case in warmups:

            result, elapsed_ms = evaluate(
                optimizer,
                case,
            )

            verify_local_result(
                case,
                result,
            )

            warmup_records.append({
                "case_id": case.case_id,
                "elapsed_ms": elapsed_ms,
            })

            print(
                f"WARMUP: {case.case_id} "
                f"{elapsed_ms:.3f}ms",
                flush=True,
            )

        print()
        print("=== Timed benchmark ===")

        for index, case in enumerate(
            cases,
            start=1,
        ):

            result, elapsed_ms = evaluate(
                optimizer,
                case,
            )

            # Everything below is outside the
            # measured optimizer interval.

            verify_local_result(
                case,
                result,
            )

            baseline_fields = 0

            for phase, baseline in (
                baselines[case.case_id].items()
            ):

                baseline_fields += verify_baseline(
                    result,
                    baseline,
                    f"{case.case_id}.Phase{phase}",
                )

            payload = canonical_result(
                result
            )

            record = {
                "case_id": case.case_id,
                "landmark_id": case.landmark_id,
                "elapsed_ms": elapsed_ms,
                "objective": result.final_objective,
                "evaluations": result.evaluation_count,
                "total_runs": len(result.runs),
                "successful_runs": sum(
                    run.success
                    for run in result.runs
                ),
                "baseline_fields": baseline_fields,
                "result_hash": hash_json(payload),
                "result": payload,
            }

            records.append(record)

            print(
                f"[{index}/{expected_count}] "
                f"PASS: {case.case_id} "
                f"elapsed={elapsed_ms:.3f}ms "
                f"evaluations={result.evaluation_count}",
                flush=True,
            )

    require(
        source_hashes == collect_source_hashes(
            ROOT,
            source_paths,
        ),
        "Source files changed during benchmark",
    )

    for version, path in (
        OPTIMIZER_PATHS.items()
    ):

        require(
            hash_file(path)
            == EXPECTED_OPTIMIZER_HASHES[version],
            f"Optimizer changed: {version}",
        )

    summary = timing_summary(
        records
    )

    landmark_summary = {}

    for landmark_id in sorted(mesh_hashes):

        subset = [
            record
            for record in records
            if record["landmark_id"]
            == landmark_id
        ]

        landmark_summary[landmark_id] = (
            timing_summary(subset)
        )

    result_hashes = {
        record["case_id"]: record["result_hash"]
        for record in records
    }

    summary.update({
        "version": args.version,
        "round": args.round,
        "mode": mode,
        "warmup_count": len(warmup_records),
        "baseline_fields_compared": sum(
            record["baseline_fields"]
            for record in records
        ),
        "runtime_warning_count": 0,
        "peak_rss_mib": (
            resource.getrusage(
                resource.RUSAGE_SELF
            ).ru_maxrss / 1024
        ),
        "result_digest": hash_json(
            result_hashes
        ),
        "passed": True,
    })

    document = {
        "summary": summary,
        "environment": runtime,
        "optimizer_hashes": (
            EXPECTED_OPTIMIZER_HASHES
        ),
        "source_hashes": source_hashes,
        "mesh_hashes": mesh_hashes,
        "warmups": warmup_records,
        "landmark_summary": landmark_summary,
        "records": records,
    }

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    atomic_write_json(
        output_path,
        document,
    )

    require(
        read_json(output_path) == document,
        "Saved report differs",
    )

    print()
    print("=== Benchmark summary ===")

    for key, value in summary.items():

        print(f"{key}: {value}")

    print("Output:", output_path)

    print(
        "PASS: Real framing optimizer benchmark"
    )


if __name__ == "__main__":

    main()
