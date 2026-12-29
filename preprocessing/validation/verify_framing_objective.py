"""Exact validation of lightweight framing objectives."""

from dataclasses import fields
from statistics import median
from time import perf_counter

import numpy as np

from src.algorithm.composition.camera_framing import (
    calculate_framing,
)

from src.algorithm.optimization.framing_objective import (
    calculate_framing_objective,
)


def generate_cases():

    rng = np.random.default_rng(20261228)

    aspect_ratios = (
        9 / 16,
        3 / 4,
        1.0,
        4 / 3,
        3 / 2,
        16 / 9,
        2.0,
    )

    margin_ratios = (
        0.0,
        0.01,
        0.10,
        0.25,
        0.50,
    )

    for scale in (
        1e-12,
        1e-6,
        0.01,
        0.1,
        1.0,
        10.0,
        100.0,
        1e6,
    ):

        for _ in range(1000):

            bounds = []

            for _ in range(2):

                points = rng.uniform(
                    -scale,
                    scale,
                    size=(2, 2),
                )

                minimum = points.min(axis=0)
                maximum = points.max(axis=0)

                bounds.append((
                    float(minimum[0]),
                    float(minimum[1]),
                    float(maximum[0]),
                    float(maximum[1]),
                ))

            yield (
                bounds[0],
                bounds[1],
                float(rng.choice(aspect_ratios)),
                float(rng.choice(margin_ratios)),
            )


def evaluate(function, case):

    landmark, celestial, aspect, margin = case

    return function(
        landmark,
        celestial,
        aspect_ratio=aspect,
        margin_ratio=margin,
    )


def capture(function, case):

    try:

        return evaluate(function, case), None

    except (ValueError, ArithmeticError) as exc:

        return None, (type(exc), str(exc))


def main():

    cases = list(generate_cases())

    compared_fields = 0

    for index, case in enumerate(cases):

        reference = evaluate(
            calculate_framing,
            case,
        )

        optimized = evaluate(
            calculate_framing_objective,
            case,
        )

        for field in fields(optimized):

            name = field.name

            expected = getattr(reference, name)

            actual = getattr(optimized, name)

            assert expected == actual, (
                index,
                name,
                expected,
                actual,
            )

            compared_fields += 1

        assert optimized.objective == (
            reference.minimum_vertical_half_extent
        )

        compared_fields += 1

    print("PASS: Randomized exact comparison")

    landmark = (-0.4, -0.3, 0.1, 0.5)

    celestial = (0.3, 0.2, 0.5, 0.4)

    invalid_cases = []

    for aspect in (
        0.0, -1.0, float("nan"),
        float("inf"), True, "4:3",
    ):

        invalid_cases.append((
            landmark, celestial, aspect, 0.1,
        ))

    for margin in (
        -1.0, float("nan"),
        float("inf"), True, "0.1",
    ):

        invalid_cases.append((
            landmark, celestial, 4 / 3, margin,
        ))

    for bounds in (
        (1.0, 0.0, -1.0, 1.0),
        (0.0, 1.0, 1.0, -1.0),
        (0.0, 0.0, float("nan"), 1.0),
        (0.0, 0.0, float("inf"), 1.0),
        (False, 0.0, 1.0, 1.0),
        (0.0, 1.0, 2.0),
        (-1e300, -1e300, 1e300, 1e300),
    ):

        invalid_cases.append((
            bounds, celestial, 4 / 3, 0.1,
        ))

    invalid_cases.append((
        (0.0, 0.0, 0.0, 0.0),
        (0.0, 0.0, 0.0, 0.0),
        4 / 3,
        0.1,
    ))

    for index, case in enumerate(invalid_cases):

        _, reference_error = capture(
            calculate_framing,
            case,
        )

        _, optimized_error = capture(
            calculate_framing_objective,
            case,
        )

        assert reference_error is not None, index

        assert reference_error == optimized_error, (
            index,
            reference_error,
            optimized_error,
        )

    print("PASS: Invalid input comparison")

    timings = {
        "reference": [],
        "optimized": [],
    }

    functions = {
        "reference": calculate_framing,
        "optimized": calculate_framing_objective,
    }

    for round_index in range(5):

        order = (
            ("reference", "optimized")
            if round_index % 2 == 0
            else ("optimized", "reference")
        )

        for mode in order:

            function = functions[mode]

            for case in cases[:100]:

                evaluate(function, case)

            started = perf_counter()

            for case in cases:

                evaluate(function, case)

            elapsed = (
                perf_counter() - started
            ) * 1000.0

            timings[mode].append(elapsed)

            print(
                f"Round {round_index + 1} "
                f"{mode}: {elapsed:.3f} ms"
            )

    reference_ms = median(timings["reference"])

    optimized_ms = median(timings["optimized"])

    print()
    print("=== Framing objective validation ===")

    print("Valid cases:", len(cases))
    print("Invalid cases:", len(invalid_cases))
    print("Fields compared:", compared_fields)
    print("Mismatches: 0")

    print("Reference median ms:", reference_ms)
    print("Optimized median ms:", optimized_ms)
    print("Speedup:", reference_ms / optimized_ms)

    print(
        "Reduction (%):",
        100 * (1 - optimized_ms / reference_ms),
    )

    print("PASS: Framing objective validation")


if __name__ == "__main__":

    main()
