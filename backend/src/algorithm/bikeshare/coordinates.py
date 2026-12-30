"""Coordinate conversion for nationwide station search."""

from numbers import Real

import numpy as np
from numpy.typing import NDArray
from pyproj import Geod, Transformer


_ECEF_TRANSFORMER = Transformer.from_crs(
    "EPSG:4979",
    "EPSG:4978",
    always_xy=True,
)

_WGS84_GEOD = Geod(ellps="WGS84")


def validate_coordinates(
    latitude: float,
    longitude: float,
) -> None:

    for value, name, minimum, maximum in (
        (latitude, "latitude", -90.0, 90.0),
        (longitude, "longitude", -180.0, 180.0),
    ):

        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(value, Real)
            or not np.isfinite(value)
            or not minimum <= value <= maximum
        ):
            raise ValueError(f"Invalid {name}")


def _coordinate_arrays(
    latitudes,
    longitudes,
) -> tuple[NDArray, NDArray]:

    raw_latitudes = np.asarray(latitudes)
    raw_longitudes = np.asarray(longitudes)

    for array in (raw_latitudes, raw_longitudes):

        if array.dtype.kind not in "iuf":
            raise ValueError("Coordinates must be numeric")

    latitudes = np.asarray(
        raw_latitudes,
        dtype=np.float64,
    )

    longitudes = np.asarray(
        raw_longitudes,
        dtype=np.float64,
    )

    if (
        latitudes.ndim != 1
        or longitudes.ndim != 1
        or latitudes.shape != longitudes.shape
    ):
        raise ValueError(
            "Coordinates must be matching 1D arrays"
        )

    if (
        not np.all(np.isfinite(latitudes))
        or not np.all(np.isfinite(longitudes))
        or np.any(np.abs(latitudes) > 90.0)
        or np.any(np.abs(longitudes) > 180.0)
    ):
        raise ValueError("Invalid coordinates")

    return latitudes, longitudes


def geographic_to_ecef(
    latitude: float,
    longitude: float,
) -> NDArray[np.float64]:

    validate_coordinates(latitude, longitude)

    x, y, z = _ECEF_TRANSFORMER.transform(
        float(longitude),
        float(latitude),
        0.0,
        errcheck=True,
    )

    return np.array(
        [x, y, z],
        dtype=np.float64,
    )


def geographic_to_ecef_batch(
    latitudes,
    longitudes,
) -> NDArray[np.float64]:

    latitudes, longitudes = _coordinate_arrays(
        latitudes,
        longitudes,
    )

    if latitudes.size == 0:
        return np.empty((0, 3), dtype=np.float64)

    heights = np.zeros_like(latitudes)

    x, y, z = _ECEF_TRANSFORMER.transform(
        longitudes,
        latitudes,
        heights,
        errcheck=True,
    )

    return np.column_stack((x, y, z))


def geodesic_distances(
    latitude: float,
    longitude: float,
    target_latitudes,
    target_longitudes,
) -> NDArray[np.float64]:

    validate_coordinates(latitude, longitude)

    latitudes, longitudes = _coordinate_arrays(
        target_latitudes,
        target_longitudes,
    )

    if latitudes.size == 0:
        return np.empty(0, dtype=np.float64)

    origins_lat = np.full(
        latitudes.shape,
        latitude,
        dtype=np.float64,
    )

    origins_lon = np.full(
        longitudes.shape,
        longitude,
        dtype=np.float64,
    )

    _, _, distances = _WGS84_GEOD.inv(
        origins_lon,
        origins_lat,
        longitudes,
        latitudes,
    )

    return np.asarray(
        distances,
        dtype=np.float64,
    )
