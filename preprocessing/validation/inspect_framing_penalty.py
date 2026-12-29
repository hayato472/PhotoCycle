"""Compare finite penalties without modifying production code."""

import math
import sys
import types
import warnings

from pathlib import Path
from time import perf_counter

import numpy as np

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.composition.camera_framing import (
    _half_extent_to_fov,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


BACKUP = (
    Path.home()
    / "photocycle_backups"
    / "framing_optimized_20261228_163934"
    / "framing_optimizer.py"
)


def load_optimizer(penalty, index):

    source = BACKUP.read_text()

    target = "return math.inf"

    if source.count(target) != 1:

        raise RuntimeError(
            "Unexpected infinity penalty count"
        )

    if math.isfinite(penalty):

        source = source.replace(
            target,
            f"return {penalty!r}",
            1,
        )

    name = f"_framing_penalty_experiment_{index}"

    module = types.ModuleType(name)

    module.__file__ = str(BACKUP)

    sys.modules[name] = module

    exec(
        compile(
            source,
            str(BACKUP),
            "exec",
        ),
        module.__dict__,
    )

    return module.optimize_camera_framing


def create_scene(
    landmark_azimuth,
    landmark_altitude,
    disk_azimuth,
    disk_altitude,
):

    origin = np.zeros(3)

    frame = create_camera_frame(
        origin,
        landmark_azimuth,
        landmark_altitude,
    )

    center = 100.0 * frame.forward

    vertices = np.array([
        center - 5 * frame.right - 3 * frame.up,
        center + 5 * frame.right - 3 * frame.up,
        center + 5 * frame.right + 3 * frame.up,
        center - 5 * frame.right + 3 * frame.up,
    ])

    faces = np.array([
        [0, 1, 2],
        [0, 2, 3],
    ], dtype=np.int64)

    disk = CelestialDisk(
        azimuth_deg=disk_azimuth,
        altitude_deg=disk_altitude,
        angular_diameter_deg=0.55,
    )

    return origin, vertices, faces, disk


def evaluate(function, scene):

    with warnings.catch_warnings(record=True) as caught:

        warnings.simplefilter("always", RuntimeWarning)

        started = perf_counter()

        result = function(
            *scene,
            method="Powell",
        )

        elapsed_ms = (
            perf_counter() - started
        ) * 1000.0

    runtime_warnings = [
        item
        for item in caught
        if issubclass(
            item.category,
            RuntimeWarning,
        )
    ]

    assert result.framing_verified

    assert result.final_objective <= (
        result.initial_objective
    )

    assert math.isfinite(result.final_objective)

    assert not result.global_optimum_verified

    return result, elapsed_ms, runtime_warnings


def main():

    penalties = (
        math.inf,
        1e18,
        1e20,
        1e30,
    )

    optimizers = {}

    for index, penalty in enumerate(penalties):

        if math.isfinite(penalty):

            try:

                _half_extent_to_fov(penalty)

            except ValueError:

                pass

            else:

                raise RuntimeError(
                    f"Penalty accepted as extent: {penalty}"
                )

        optimizers[penalty] = load_optimizer(
            penalty,
            index,
        )

    cases = [
        ("aligned", 0.0, 0.0, 0.0, 0.0),
        ("right", 0.0, 0.0, 20.0, 8.0),
        ("left", 0.0, 0.0, 340.0, 8.0),
        ("lower", 0.0, 0.0, 20.0, -8.0),
        ("wide", 0.0, 0.0, 45.0, 20.0),
        ("wrap", 359.0, 0.0, 1.0, 5.0),
        ("zenith80", 35.0, 80.0, 35.0, 80.0),
        ("zenith85", 35.0, 85.0, 35.0, 85.0),
        ("zenith89", 35.0, 89.0, 35.0, 89.0),
        ("zenith90", 35.0, 90.0, 35.0, 90.0),
    ]

    summary = {
        penalty: {
            "warnings": 0,
            "better": 0,
            "equal": 0,
            "worse": 0,
            "evaluations": 0,
            "elapsed_ms": 0.0,
            "max_relative_degradation": 0.0,
        }
        for penalty in penalties
    }

    for name, *parameters in cases:

        scene = create_scene(*parameters)

        print()
        print("=== Case:", name, "===")

        reference_objective = None

        for penalty in penalties:

            result, elapsed, caught = evaluate(
                optimizers[penalty],
                scene,
            )

            objective = result.final_objective

            if reference_objective is None:

                reference_objective = objective

            relative_change = (
                objective / reference_objective
                - 1.0
            )

            stats = summary[penalty]

            stats["warnings"] += len(caught)

            stats["evaluations"] += (
                result.evaluation_count
            )

            stats["elapsed_ms"] += elapsed

            if objective < reference_objective:

                stats["better"] += 1

            elif objective == reference_objective:

                stats["equal"] += 1

            else:

                stats["worse"] += 1

            stats["max_relative_degradation"] = max(
                stats["max_relative_degradation"],
                relative_change,
            )

            print(
                f"penalty={penalty:.1e} "
                f"objective={objective:.17g} "
                f"relative_change={relative_change:+.6e} "
                f"warnings={len(caught)} "
                f"evaluations={result.evaluation_count} "
                f"successful_runs="
                f"{sum(run.success for run in result.runs)}"
                f"/{len(result.runs)} "
                f"elapsed={elapsed:.3f}ms"
            )

    print()
    print("=== Penalty comparison summary ===")

    for penalty, stats in summary.items():

        print()
        print("Penalty:", penalty)

        for key, value in stats.items():

            print(f"{key}: {value}")

    print()
    print("Cases:", len(cases))
    print("Total optimizations:", len(cases) * len(penalties))

    print("PASS: Penalty experiment completed")


if __name__ == "__main__":

    main()
