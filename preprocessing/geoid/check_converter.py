"""Smoke checks for the vertical datum converter."""

import sys
from pathlib import Path

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from src.config.settings import get_settings
from src.model.vertical_datum import HeightReference
from src.repository.geoid_repository import (
    GeoidRepository,
    GeoidCoverageError,
)
from src.utils.vertical_datum import (
    VerticalDatumConverter,
)


def main() -> None:

    settings = get_settings()

    repository = GeoidRepository(
        settings.geoid_grid_path,
        settings.geoid_metadata_path,
    )

    repository.load()

    converter = VerticalDatumConverter(
        repository
    )

    latitude = 35.4549
    longitude = 139.6314

    expected_geoid = 36.3531849870862
    tolerance = 1e-9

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

    def single(height, reference="orthometric"):

        return converter.convert(
            latitude,
            longitude,
            height,
            reference,
        )

    def batch(heights, reference="orthometric"):

        return converter.convert_many(
            [latitude] * len(heights),
            [longitude] * len(heights),
            heights,
            reference,
        )

    print("=== VerticalDatumConverter checks ===")

    # Normal cases

    result = single(10.0)

    check(
        "Orthometric to ellipsoid",
        abs(
            result.ellipsoid_height_m
            - (10.0 + expected_geoid)
        ) < tolerance,
    )

    result = single(50.0, "ellipsoid")

    check(
        "Ellipsoid to orthometric",
        abs(
            result.orthometric_height_m
            - (50.0 - expected_geoid)
        ) < tolerance,
    )

    h = converter.orthometric_to_ellipsoid(
        latitude, longitude, 10.0
    )

    H = converter.ellipsoid_to_orthometric(
        latitude, longitude, h
    )

    check(
        "Roundtrip conversion",
        abs(H - 10.0) < tolerance,
    )

    check(
        "Negative height",
        abs(
            single(-5.0).ellipsoid_height_m
            - (expected_geoid - 5.0)
        ) < tolerance,
    )

    check(
        "Enum reference",
        single(
            10.0,
            HeightReference.ORTHOMETRIC,
        ).input_reference
        == HeightReference.ORTHOMETRIC,
    )

    check(
        "NumPy scalar",
        abs(
            single(np.float64(10.0)).ellipsoid_height_m
            - (10.0 + expected_geoid)
        ) < tolerance,
    )

    results = batch([10.0, 20.0, 30.0])

    check(
        "Batch conversion",
        np.allclose(
            [r.ellipsoid_height_m for r in results],
            np.array([10.0, 20.0, 30.0])
            + expected_geoid,
            rtol=0,
            atol=tolerance,
        ),
    )

    results = batch(
        np.array([10.0, 20.0, 30.0])
    )

    check(
        "NumPy batch conversion",
        np.allclose(
            [r.ellipsoid_height_m for r in results],
            np.array([10.0, 20.0, 30.0])
            + expected_geoid,
            rtol=0,
            atol=tolerance,
        ),
    )

    check(
        "Metadata retained",
        single(10.0).geoid_model == "GSIGEO2011"
        and single(10.0).geoid_version == "2.1",
    )

    # Invalid scalar heights

    for name, value in [
        ("boolean", True),
        ("NumPy boolean", np.bool_(True)),
        ("string", "10.0"),
        ("None", None),
        ("NaN", float("nan")),
        ("infinity", float("inf")),
        ("negative infinity", float("-inf")),
        ("complex", 10 + 2j),
    ]:

        expect_error(
            f"Reject scalar {name}",
            lambda value=value: single(value),
        )

    # Invalid batch heights

    for name, values in [
        ("mixed boolean", [10.0, True]),
        ("boolean array", np.array([True, False])),
        ("string", ["10.0"]),
        ("None", [None]),
        ("NaN", [float("nan")]),
        ("infinity", [float("inf")]),
        ("complex", [10 + 2j]),
        ("empty", []),
        ("two-dimensional", [[10.0]]),
    ]:

        expect_error(
            f"Reject batch {name}",
            lambda values=values: batch(values),
        )

    # Invalid coordinates

    expect_error(
        "Reject scalar boolean latitude",
        lambda: converter.convert(
            True, longitude, 10.0, "orthometric"
        ),
    )

    expect_error(
        "Reject scalar string longitude",
        lambda: converter.convert(
            latitude, "139.6314", 10.0, "orthometric"
        ),
    )

    expect_error(
        "Reject batch boolean latitude",
        lambda: converter.convert_many(
            [True],
            [longitude],
            [10.0],
            "orthometric",
        ),
    )

    expect_error(
        "Reject mismatched array shapes",
        lambda: converter.convert_many(
            [latitude],
            [longitude],
            [10.0, 20.0],
            "orthometric",
        ),
    )

    # Reference and coverage checks

    expect_error(
        "Reject invalid scalar reference",
        lambda: single(10.0, "unknown"),
    )

    expect_error(
        "Reject invalid batch reference",
        lambda: batch([10.0], "unknown"),
    )

    expect_error(
        "Reject outside geoid coverage",
        lambda: converter.convert(
            0.0, 0.0, 10.0, "orthometric"
        ),
        GeoidCoverageError,
    )

    expect_error(
        "Reject unloaded repository",
        lambda: VerticalDatumConverter(
            GeoidRepository(
                settings.geoid_grid_path,
                settings.geoid_metadata_path,
            )
        ),
        RuntimeError,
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