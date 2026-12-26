"""Shared validation for real-valued numeric inputs."""

import math

from numbers import Real

import numpy as np


def validate_real_scalar(
    value,
    name: str,
) -> float:
    """Validate and normalize a finite real number."""

    if np.ma.isMaskedArray(value):
        raise ValueError(
            f"{name} must not be a masked array."
        )

    if isinstance(value, (bool, np.bool_)):
        raise ValueError(
            f"{name} must be a real number."
        )

    if not isinstance(value, Real):
        raise ValueError(
            f"{name} must be a real number."
        )

    try:
        result = float(value)

    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"{name} cannot be converted to float."
        ) from exc

    if not math.isfinite(result):
        raise ValueError(
            f"{name} must be finite."
        )

    return result


def validate_real_array(
    values,
    name: str,
) -> np.ndarray:
    """Validate a non-empty one-dimensional numeric array."""

    if np.ma.isMaskedArray(values):
        raise ValueError(
            f"{name} must not be a masked array."
        )

    try:
        if isinstance(values, np.ndarray):
            array = np.asarray(values)

        else:
            array = np.asarray(
                values,
                dtype=object,
            )

    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"{name} must be a numeric array."
        ) from exc

    if array.ndim != 1:
        raise ValueError(
            f"{name} must be one-dimensional."
        )

    if array.size == 0:
        raise ValueError(
            f"{name} must not be empty."
        )

    if array.dtype.kind in ("i", "u", "f"):

        with np.errstate(over="ignore"):
            result = array.astype(
                np.float64,
                copy=False,
            )

    elif array.dtype.kind == "O":

        result = np.fromiter(
            (
                validate_real_scalar(
                    value,
                    f"{name}[{index}]",
                )
                for index, value in enumerate(array)
            ),
            dtype=np.float64,
            count=array.size,
        )

    else:
        raise ValueError(
            f"{name} must contain real numbers."
        )

    if not np.isfinite(result).all():
        raise ValueError(
            f"{name} must contain only finite values."
        )

    return result