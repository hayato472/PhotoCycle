"""撮影時間帯検索の高速化前後の結果を比較する。"""

import argparse
import json
import math

from pathlib import Path


FLOAT_TOLERANCE = 1e-8


def compare(expected, actual, path, stats, errors):

    if type(expected) is not type(actual):

        errors.append(f"{path}: type mismatch")
        return

    if isinstance(expected, dict):

        if expected.keys() != actual.keys():

            errors.append(f"{path}: key mismatch")
            return

        for key in expected:

            if key.endswith("elapsed_ms"):
                continue

            compare(
                expected[key],
                actual[key],
                f"{path}.{key}",
                stats,
                errors,
            )

        return

    if isinstance(expected, list):

        if len(expected) != len(actual):

            errors.append(f"{path}: length mismatch")
            return

        for index, (left, right) in enumerate(
            zip(expected, actual)
        ):

            compare(
                left,
                right,
                f"{path}[{index}]",
                stats,
                errors,
            )

        return

    if isinstance(expected, float):

        stats["float_count"] += 1

        if not (
            math.isfinite(expected)
            and math.isfinite(actual)
        ):

            errors.append(f"{path}: non-finite value")
            return

        difference = abs(expected - actual)

        stats["max_float_error"] = max(
            stats["max_float_error"],
            difference,
        )

        field = path.rsplit(".", 1)[-1]

        exact_fields = {
            "total_score",
            "best_score",
            "visible_fraction",
            "blocked_fraction",
            "unknown_fraction",
            "below_horizon_fraction",
        }

        tolerance = (
            0.0
            if field in exact_fields
            else FLOAT_TOLERANCE
        )

        if difference > tolerance:

            errors.append(
                f"{path}: {expected} != {actual} "
                f"(difference={difference})"
            )

        return

    stats["exact_count"] += 1

    if expected != actual:

        errors.append(
            f"{path}: {expected!r} != {actual!r}"
        )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("baseline", type=Path)
    parser.add_argument("actual", type=Path)

    args = parser.parse_args()

    baseline = json.loads(
        args.baseline.read_text(encoding="utf-8")
    )

    actual = json.loads(
        args.actual.read_text(encoding="utf-8")
    )

    assert len(baseline) == len(actual)

    all_errors = []

    for before, after in zip(baseline, actual):

        scenario = before["scenario_id"]

        for key in (
            "scenario_id",
            "body",
            "include_terrain",
            "evaluation_count",
        ):

            assert before[key] == after[key]

        stats = {
            "exact_count": 0,
            "float_count": 0,
            "max_float_error": 0.0,
        }

        errors = []

        compare(
            before["response"],
            after["response"],
            scenario,
            stats,
            errors,
        )

        print(f"\n=== {scenario} ===")

        print("Exact comparisons:", stats["exact_count"])
        print("Float comparisons:", stats["float_count"])
        print("Maximum float error:", stats["max_float_error"])
        print("Differences:", len(errors))

        print(
            f"Cold: {before['cold_ms']:.3f}ms "
            f"-> {after['cold_ms']:.3f}ms"
        )

        print(
            f"Cold speedup: "
            f"{before['cold_ms'] / after['cold_ms']:.2f}x"
        )

        print(
            f"Warm mean: {before['warm_mean_ms']:.3f}ms "
            f"-> {after['warm_mean_ms']:.3f}ms"
        )

        print("Result:", "FAIL" if errors else "PASS")

        all_errors.extend(errors)

    if all_errors:

        print("\n=== Differences (first 30) ===")

        for error in all_errors[:30]:
            print(error)

        raise SystemExit(1)

    print("\nAll consistency checks passed.")


if __name__ == "__main__":
    main()
