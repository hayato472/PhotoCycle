"""Exact regression comparison of framing optimizers."""

from dataclasses import fields
import importlib.util
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.optimization.framing_optimizer import (
    optimize_camera_framing,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


BACKUP = (
    Path.home()
    / "photocycle_backups"
    / "framing_before_optimization_20261228_162151"
    / "framing_optimizer.py"
)


def load_reference():

    name = "reference_framing_optimizer"

    spec = importlib.util.spec_from_file_location(
        name,
        BACKUP,
    )

    if spec is None or spec.loader is None:

        raise RuntimeError(
            "Unable to load reference optimizer"
        )

    module = importlib.util.module_from_spec(
        spec
    )

    sys.modules[name] = module

    spec.loader.exec_module(module)

    return module.optimize_camera_framing


def compare_exact(first, second, path="result"):

    if isinstance(first, np.ndarray):

        assert isinstance(second, np.ndarray)

        assert first.dtype == second.dtype, path
        assert first.shape == second.shape, path

        assert np.array_equal(
            first,
            second,
        ), path

        return 1

    if hasattr(first, "__dataclass_fields__"):

        assert hasattr(
            second,
            "__dataclass_fields__",
        ), path

        first_names = [
            field.name for field in fields(first)
        ]

        second_names = [
            field.name for field in fields(second)
        ]

        assert first_names == second_names, path

        count = 0

        for name in first_names:

            if name == "elapsed_ms":
                continue

            count += compare_exact(
                getattr(first, name),
                getattr(second, name),
                f"{path}.{name}",
            )

        return count

    if isinstance(first, tuple):

        assert isinstance(second, tuple), path

        assert len(first) == len(second), path

        return sum(
            compare_exact(
                a,
                b,
                f"{path}[{index}]",
            )
            for index, (a, b)
            in enumerate(zip(first, second))
        )

    assert first == second, (
        path,
        first,
        second,
    )

    return 1


def create_scene():

    origin = np.zeros(3)

    vertices = np.array([
        [-10.0, 100.0, -5.0],
        [ 10.0, 100.0, -5.0],
        [ 10.0, 100.0,  5.0],
        [-10.0, 100.0,  5.0],
    ])

    faces = np.array([
        [0, 1, 2],
        [0, 2, 3],
    ], dtype=np.int64)

    return origin, vertices, faces


def create_zenith_scene(altitude):

    origin, _, faces = create_scene()

    frame = create_camera_frame(
        origin,
        35.0,
        altitude,
    )

    center = 100.0 * frame.forward

    vertices = np.array([
        center - 5 * frame.right - 3 * frame.up,
        center + 5 * frame.right - 3 * frame.up,
        center + 5 * frame.right + 3 * frame.up,
        center - 5 * frame.right + 3 * frame.up,
    ])

    return origin, vertices, faces


def make_disk(azimuth, altitude):

    return CelestialDisk(
        azimuth_deg=azimuth,
        altitude_deg=altitude,
        angular_diameter_deg=0.55,
    )


def generate_cases():

    scene = create_scene()

    for azimuth, altitude in (
        (0.0, 0.0),
        (20.0, 8.0),
        (340.0, 8.0),
        (20.0, -8.0),
        (340.0, -8.0),
        (359.0, 5.0),
        (1.0, 5.0),
        (45.0, 20.0),
    ):

        yield (
            f"direction_{azimuth}_{altitude}",
            scene,
            make_disk(azimuth, altitude),
            {},
        )

    for aspect_ratio in (
        9 / 16,
        3 / 4,
        1.0,
        4 / 3,
        3 / 2,
        16 / 9,
        2.0,
    ):

        yield (
            f"aspect_{aspect_ratio}",
            scene,
            make_disk(20.0, 8.0),
            {"aspect_ratio": aspect_ratio},
        )

    for margin_ratio in (
        0.0,
        0.01,
        0.10,
        0.25,
        0.50,
    ):

        yield (
            f"margin_{margin_ratio}",
            scene,
            make_disk(20.0, 8.0),
            {"margin_ratio": margin_ratio},
        )

    for altitude in (
        80.0,
        85.0,
        89.0,
        90.0,
    ):

        yield (
            f"zenith_{altitude}",
            create_zenith_scene(altitude),
            make_disk(35.0, altitude),
            {},
        )

    yield (
        "iteration_limit",
        scene,
        make_disk(20.0, 8.0),
        {"max_iterations": 1},
    )


def main():

    reference_optimizer = load_reference()

    case_count = 0
    field_count = 0

    reference_seconds = 0.0
    optimized_seconds = 0.0

    reference_evaluations = 0
    optimized_evaluations = 0

    for name, scene, disk, options in generate_cases():

        for method in (
            "Nelder-Mead",
            "Powell",
        ):

            started = perf_counter()

            reference = reference_optimizer(
                *scene,
                disk,
                method=method,
                **options,
            )

            reference_elapsed = (
                perf_counter() - started
            )

            started = perf_counter()

            optimized = optimize_camera_framing(
                *scene,
                disk,
                method=method,
                **options,
            )

            optimized_elapsed = (
                perf_counter() - started
            )

            compared = compare_exact(
                reference,
                optimized,
                f"{name}.{method}",
            )

            case_count += 1
            field_count += compared

            reference_seconds += reference_elapsed
            optimized_seconds += optimized_elapsed

            reference_evaluations += (
                reference.evaluation_count
            )

            optimized_evaluations += (
                optimized.evaluation_count
            )

            print(
                f"PASS: {name} {method} "
                f"fields={compared} "
                f"evaluations={optimized.evaluation_count} "
                f"reference={reference_elapsed * 1000:.3f}ms "
                f"optimized={optimized_elapsed * 1000:.3f}ms",
                flush=True,
            )

    print()
    print("=== Exact framing optimization comparison ===")

    print("Cases:", case_count)
    print("Fields compared:", field_count)
    print("Mismatches: 0")

    print(
        "Reference evaluations:",
        reference_evaluations,
    )

    print(
        "Optimized evaluations:",
        optimized_evaluations,
    )

    print(
        "Reference elapsed ms:",
        reference_seconds * 1000,
    )

    print(
        "Optimized elapsed ms:",
        optimized_seconds * 1000,
    )

    print(
        "Speedup:",
        reference_seconds / optimized_seconds,
    )

    print(
        "Reduction (%):",
        100 * (
            1 - optimized_seconds
            / reference_seconds
        ),
    )

    print("PASS: Exact optimizer comparison")


if __name__ == "__main__":

    main()
