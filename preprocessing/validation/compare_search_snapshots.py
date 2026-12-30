
"""Compare shooting search snapshots before and after optimization."""

import json
import math
import sys
from pathlib import Path


ABS_TOLERANCE = 1e-8

differences = []
float_count = 0
exact_count = 0
max_float_error = 0.0


def compare(expected, actual, path="root"):

    global float_count
    global exact_count
    global max_float_error

    if type(expected) is not type(actual):

        differences.append(
            f"{path}: type mismatch "
            f"{type(expected).__name__} != "
            f"{type(actual).__name__}"
        )
        return

    if isinstance(expected, dict):

        expected_keys = {
            key for key in expected
            if not key.endswith("elapsed_ms")
        }

        actual_keys = {
            key for key in actual
            if not key.endswith("elapsed_ms")
        }

        if expected_keys != actual_keys:

            differences.append(
                f"{path}: dictionary keys differ"
            )
            return

        for key in sorted(expected_keys):

            compare(
                expected[key],
                actual[key],
                f"{path}.{key}",
            )

    elif isinstance(expected, list):

        if len(expected) != len(actual):

            differences.append(
                f"{path}: list length "
                f"{len(expected)} != {len(actual)}"
            )
            return

        for index, (a, b) in enumerate(
            zip(expected, actual)
        ):

            compare(
                a,
                b,
                f"{path}[{index}]",
            )

    elif isinstance(expected, float):

        float_count += 1

        if not (
            math.isfinite(expected)
            and math.isfinite(actual)
        ):

            differences.append(
                f"{path}: non-finite value"
            )
            return

        error = abs(expected - actual)

        max_float_error = max(
            max_float_error,
            error,
        )

        if error > ABS_TOLERANCE:

            differences.append(
                f"{path}: {expected} != {actual}, "
                f"error={error:.12e}"
            )

    else:

        exact_count += 1

        if expected != actual:

            differences.append(
                f"{path}: {expected!r} != {actual!r}"
            )


def main():

    if len(sys.argv) != 3:

        raise SystemExit(
            "Usage: compare_search_snapshots.py "
            "BASELINE OPTIMIZED"
        )

    before = json.loads(
        Path(sys.argv[1]).read_text()
    )

    after = json.loads(
        Path(sys.argv[2]).read_text()
    )

    # benchmark_search_stages.py stores [query, response].
    before_query, before_response = before
    after_query, after_response = after

    if before_query != after_query:

        raise SystemExit(
            "FAIL: Search queries differ"
        )

    compare(
        before_response,
        after_response,
    )

    print(f"Exact comparisons: {exact_count}")
    print(f"Float comparisons: {float_count}")
    print(
        f"Maximum float error: "
        f"{max_float_error:.12e}"
    )

    print(
        "Baseline eligible:",
        before_response["eligible_count"],
    )

    print(
        "Optimized eligible:",
        after_response["eligible_count"],
    )

    print(f"Differences: {len(differences)}")

    if differences:

        for difference in differences[:30]:
            print(difference)

        raise SystemExit(1)

    print("PASS: Search results are equivalent")


if __name__ == "__main__":
    main()
