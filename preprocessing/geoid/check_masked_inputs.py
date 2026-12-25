"""Inspect masked numeric inputs before validation changes."""

import sys
from pathlib import Path

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(ROOT_DIR / "backend"),
)

from src.utils.numeric_validation import (
    validate_real_scalar,
    validate_real_array,
)


def inspect_input(name, validator, value):

    print(f"\n{name}")
    print(f"  Input: {value!r}")
    print(f"  Type: {type(value).__name__}")

    try:

        result = validator(value, "test_input")

        print("  Status: ACCEPTED")
        print(f"  Result: {result!r}")
        print(
            f"  Result type: {type(result).__name__}"
        )

        if isinstance(result, np.ndarray):

            print(f"  Dtype: {result.dtype}")

            print(
                f"  Is masked array: "
                f"{np.ma.isMaskedArray(result)}"
            )

            print(
                f"  Finite check: "
                f"{np.isfinite(result).all()!r}"
            )

    except Exception as exc:

        print("  Status: REJECTED")
        print(
            f"  Exception: {type(exc).__name__}"
        )
        print(f"  Message: {exc}")


def main():

    print("=" * 60)
    print("Masked input validation inspection")
    print("=" * 60)

    array_cases = [
        (
            "Normal ndarray",
            np.array([35.4, 35.5]),
        ),
        (
            "Partially masked array",
            np.ma.array(
                [35.4, 35.5],
                mask=[False, True],
            ),
        ),
        (
            "Fully masked array",
            np.ma.array(
                [35.4, 35.5],
                mask=[True, True],
            ),
        ),
        (
            "MaskedArray without masked elements",
            np.ma.array(
                [35.4, 35.5],
                mask=False,
            ),
        ),
        (
            "Masked NaN",
            np.ma.array(
                [35.4, np.nan],
                mask=[False, True],
            ),
        ),
        (
            "Masked infinity",
            np.ma.array(
                [35.4, np.inf],
                mask=[False, True],
            ),
        ),
        (
            "Masked integer array",
            np.ma.array(
                [35, 36],
                mask=[False, True],
            ),
        ),
        (
            "List containing masked value",
            [35.4, np.ma.masked],
        ),
        (
            "Object array containing masked value",
            np.array(
                [35.4, np.ma.masked],
                dtype=object,
            ),
        ),
    ]

    for name, value in array_cases:

        inspect_input(
            name,
            validate_real_array,
            value,
        )

    scalar_cases = [
        (
            "Normal float",
            35.4,
        ),
        (
            "NumPy float64",
            np.float64(35.4),
        ),
        (
            "Masked constant",
            np.ma.masked,
        ),
        (
            "Unmasked zero-dimensional MaskedArray",
            np.ma.array(35.4, mask=False),
        ),
        (
            "Masked zero-dimensional MaskedArray",
            np.ma.array(35.4, mask=True),
        ),
    ]

    for name, value in scalar_cases:

        inspect_input(
            name,
            validate_real_scalar,
            value,
        )

    print("\nInspection completed.")


if __name__ == "__main__":

    main()