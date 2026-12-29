"""Validate finite Powell penalties against the previous optimizer."""

from dataclasses import asdict
from itertools import product

import math
import warnings

import numpy as np

from inspect_framing_penalty import (
    create_scene,
    load_optimizer,
)

from src.algorithm.optimization.framing_optimizer import (
    optimize_camera_framing,
)


RELATIVE_TOLERANCE = 1e-8


def create_cases():

    cases = []

    for azimuth, altitude in product(
        (0.0, 1.0, 20.0, 45.0, 340.0, 359.0),
        (-20.0, -8.0, 0.0, 8.0, 20.0),
    ):

        cases.append((
            f"direction_{azimuth}_{altitude}",
            create_scene(
                0.0,
                0.0,
                azimuth,
                altitude,
            ),
            {},
        ))

    for altitude in (
        80.0, 85.0, 89.0, 90.0,
    ):

        cases.append((
            f"zenith_{altitude}",
            create_scene(
                35.0,
                altitude,
                35.0,
                altitude,
            ),
            {},
        ))

    for aspect in (
        9 / 16,
        3 / 4,
        1.0,
        4 / 3,
        3 / 2,
        16 / 9,
        2.0,
    ):

        cases.append((
            f"aspect_{aspect}",
            create_scene(
                0.0, 0.0, 20.0, 8.0,
            ),
            {"aspect_ratio": aspect},
        ))

    for margin in (
        0.0, 0.01, 0.1, 0.25, 0.5,
    ):

        cases.append((
            f"margin_{margin}",
            create_scene(
                0.0, 0.0, 20.0, 8.0,
            ),
            {"margin_ratio": margin},
        ))

    return cases


def compare_exact(reference, actual):

    expected = asdict(reference)

    observed = asdict(actual)

    expected.pop("elapsed_ms")
    observed.pop("elapsed_ms")

    expected_frame = expected.pop("frame")
    observed_frame = observed.pop("frame")

    assert expected == observed

    assert expected_frame.keys() == observed_frame.keys()

    for name in expected_frame:

        left = expected_frame[name]
        right = observed_frame[name]

        if isinstance(left, np.ndarray):

            assert np.array_equal(left, right), name

        else:

            assert left == right, name


def main():

    reference_optimizer = load_optimizer(
        math.inf,
        100,
    )

    cases = create_cases()

    stats = {
        "Nelder-Mead": {
            "passed": 0,
        },
        "Powell": {
            "passed": 0,
            "better": 0,
            "equal": 0,
            "worse": 0,
            "max_relative_degradation": 0.0,
        },
    }

    reference_warning_count = 0
    failures = []

    for name, scene, options in cases:

        for method in (
            "Nelder-Mead",
            "Powell",
        ):

            with warnings.catch_warnings(record=True) as caught:

                warnings.simplefilter(
                    "always",
                    RuntimeWarning,
                )

                reference = reference_optimizer(
                    *scene,
                    method=method,
                    **options,
                )

            reference_warning_count += sum(
                issubclass(
                    item.category,
                    RuntimeWarning,
                )
                for item in caught
            )

            with warnings.catch_warnings():

                warnings.simplefilter(
                    "error",
                    RuntimeWarning,
                )

                actual = optimize_camera_framing(
                    *scene,
                    method=method,
                    **options,
                )

            assert actual.framing_verified

            assert not actual.visibility_verified

            assert not actual.global_optimum_verified

            assert math.isfinite(
                actual.final_objective
            )

            assert (
                actual.final_objective
                <= actual.initial_objective
            )

            assert (
                actual.initial_objective
                == reference.initial_objective
            )

            if method == "Nelder-Mead":

                compare_exact(
                    reference,
                    actual,
                )

                stats[method]["passed"] += 1

                print(
                    f"PASS: {name} {method} "
                    "exact match"
                )

                continue

            relative_change = (
                actual.final_objective
                / reference.final_objective
                - 1.0
            )

            record = stats[method]

            if actual.final_objective < reference.final_objective:

                record["better"] += 1

            elif actual.final_objective == reference.final_objective:

                record["equal"] += 1

            else:

                record["worse"] += 1

            record["max_relative_degradation"] = max(
                record["max_relative_degradation"],
                relative_change,
            )

            if relative_change > RELATIVE_TOLERANCE:

                failures.append((
                    name,
                    "objective degradation",
                    relative_change,
                ))

                status = "FAIL"

            elif (
                sum(run.success for run in actual.runs)
                < sum(run.success for run in reference.runs)
            ):

                failures.append((
                    name,
                    "convergence regression",
                ))

                status = "FAIL"

            else:

                record["passed"] += 1

                status = "PASS"

            print(
                f"{status}: {name} {method} "
                f"relative_change={relative_change:+.6e} "
                f"reference_evaluations="
                f"{reference.evaluation_count} "
                f"actual_evaluations="
                f"{actual.evaluation_count}"
            )

    print()
    print("=== Numerical stability summary ===")
    print("Scenes:", len(cases))
    print("Compared optimizations:", len(cases) * 2)
    print("Reference runtime warnings:", reference_warning_count)
    print("Current runtime warnings: 0")

    for method, record in stats.items():

        print()
        print("Method:", method)

        for key, value in record.items():

            print(f"{key}: {value}")

    print()
    print("Failures:", len(failures))

    for failure in failures:

        print("FAILURE:", failure)

    if failures:

        raise AssertionError(
            "Numerical stability quality gate failed"
        )

    print("PASS: Numerical stability validation")


if __name__ == "__main__":

    main()
