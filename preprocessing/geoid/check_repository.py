"""Smoke checks for the backend geoid repository."""

import sys
from pathlib import Path

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from src.config.settings import get_settings
from src.repository.geoid_repository import (
    GeoidRepository,
    GeoidCoverageError,
)


def main() -> None:

    settings = get_settings()

    repository = GeoidRepository(
        settings.geoid_grid_path,
        settings.geoid_metadata_path,
    )

    repository.load()

    passed = 0
    failed = 0

    def check(name, condition):

        nonlocal passed, failed

        if condition:
            passed += 1
            print(f"[PASS] {name}")
        else:
            failed += 1
            print(f"[FAIL] {name}")

    def expect_error(
        name,
        function,
        expected_exception=ValueError,
    ):

        nonlocal passed, failed

        try:
            function()

        except expected_exception as exc:
            passed += 1
            print(f"[PASS] {name}: {exc}")

        except Exception as exc:
            failed += 1
            print(
                f"[FAIL] {name}: "
                f"Unexpected {type(exc).__name__}: {exc}"
            )

        else:
            failed += 1
            print(f"[FAIL] {name}: No exception")

    print("=== GeoidRepository checks ===")

    # Normal cases

    check(
        "Repository loaded",
        repository.is_loaded,
    )

    value = repository.get_geoid_height(
        35.4549,
        139.6314,
    )

    check(
        "Single interpolation",
        abs(value - 36.3531849870862) < 1e-9,
    )

    values = repository.get_geoid_heights(
        [35.4549, 35.4550, 35.4400],
        [139.6314, 139.6350, 139.6200],
    )

    expected = np.array([
        36.3531849870862,
        36.33322279731536,
        36.40427580669066,
    ])

    check(
        "Batch interpolation",
        np.allclose(
            values,
            expected,
            rtol=0,
            atol=1e-9,
        ),
    )

    numpy_values = repository.get_geoid_heights(
        np.array([35.4549, 35.4550, 35.4400]),
        np.array([139.6314, 139.6350, 139.6200]),
    )

    check(
        "NumPy array interpolation",
        np.allclose(
            numpy_values,
            expected,
            rtol=0,
            atol=1e-9,
        ),
    )

    # Invalid scalar inputs

    expect_error(
        "Reject boolean latitude",
        lambda: repository.get_geoid_height(
            True, 139.6314
        ),
    )

    expect_error(
        "Reject boolean longitude",
        lambda: repository.get_geoid_height(
            35.4549, False
        ),
    )

    expect_error(
        "Reject string latitude",
        lambda: repository.get_geoid_height(
            "35.4549", 139.6314
        ),
    )

    expect_error(
        "Reject NaN",
        lambda: repository.get_geoid_height(
            float("nan"), 139.6314
        ),
    )

    expect_error(
        "Reject infinity",
        lambda: repository.get_geoid_height(
            35.4549, float("inf")
        ),
    )

    expect_error(
        "Reject None",
        lambda: repository.get_geoid_height(
            None, 139.6314
        ),
    )

    # Invalid batch inputs

    expect_error(
        "Reject mixed boolean array",
        lambda: repository.get_geoid_heights(
            [35.4549, True],
            [139.6314, 139.6350],
        ),
    )

    expect_error(
        "Reject string array",
        lambda: repository.get_geoid_heights(
            ["35.4549"],
            [139.6314],
        ),
    )

    expect_error(
        "Reject empty arrays",
        lambda: repository.get_geoid_heights(
            [], []
        ),
    )

    expect_error(
        "Reject mismatched shapes",
        lambda: repository.get_geoid_heights(
            [35.4549, 35.4550],
            [139.6314],
        ),
    )

    expect_error(
        "Reject two-dimensional arrays",
        lambda: repository.get_geoid_heights(
            [[35.4549]],
            [[139.6314]],
        ),
    )

    expect_error(
        "Reject complex numbers",
        lambda: repository.get_geoid_heights(
            [35.4549 + 1j],
            [139.6314],
        ),
    )

    # Geographic and coverage checks

    expect_error(
        "Reject invalid latitude",
        lambda: repository.get_geoid_height(
            91.0, 139.6314
        ),
    )

    expect_error(
        "Reject invalid longitude",
        lambda: repository.get_geoid_height(
            35.4549, 181.0
        ),
    )

    expect_error(
        "Reject outside grid",
        lambda: repository.get_geoid_height(
            0.0, 0.0
        ),
        GeoidCoverageError,
    )

    print()
    print("=== Summary ===")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Total:  {passed + failed}")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()