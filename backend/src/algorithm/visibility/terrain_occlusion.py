"""Local DEM obstruction for above-horizon ENU rays in the Yokohama grid."""

import numpy as np
from pyproj import Transformer

from src.model.celestial_visibility import DiskRayStatus as Ray

_TO_GRID = Transformer.from_crs(4326, 6677, always_xy=True)
_TO_GEO = Transformer.from_crs(6677, 4326, always_xy=True)
RANGE_M = 1000
STEP_M = 5
AZIMUTH_STEP_DEG = 0.05


def apply_terrain(statuses, directions, repository, latitude, longitude, height_m):
    """Merge local terrain into a copy. height_m is absolute orthometric height.

    A known obstruction wins over a coverage gap. A missing DEM sample
    prevents a clear result but cannot remove a building or horizon hit.
    """
    result = statuses.copy()
    indices = np.flatnonzero((result == Ray.CLEAR_IN_MODEL) | (result == Ray.UNKNOWN))
    if not indices.size:
        return result

    east, north, up = directions[indices].T
    horizontal = np.hypot(east, north)
    slopes = np.divide(up, horizontal, out=np.full_like(up, np.inf), where=horizontal > 0)
    # At 1 km the nearest profile is at most 0.44 m away laterally.
    angles = np.degrees(np.arctan2(east, north))
    bins = np.rint(angles / AZIMUTH_STEP_DEG).astype(int) % round(360 / AZIMUTH_STEP_DEG)
    unique, inverse = np.unique(bins, return_inverse=True)
    x, y = _TO_GRID.transform(longitude, latitude)
    distances = np.arange(STEP_M, RANGE_M + 1, STEP_M, dtype=float)
    skyline = np.empty(unique.size)
    possible = np.empty(unique.size)

    # Bound temporary arrays even for a disk around the zenith.
    for start in range(0, unique.size, 64):
        section = slice(start, start + 64)
        az = np.radians(unique[section, None] * AZIMUTH_STEP_DEG)
        lon, lat = _TO_GEO.transform(
            (x + np.sin(az) * distances).ravel(),
            (y + np.cos(az) * distances).ravel(),
        )
        lower, upper = repository.terrain_bounds(lat, lon)
        low = (lower.reshape(az.size, -1) - height_m) / distances
        high = (upper.reshape(az.size, -1) - height_m) / distances
        # Missing data can hide an obstruction but cannot prove one.
        skyline[section] = np.where(np.isfinite(low), low, -np.inf).max(axis=1)
        possible[section] = np.where(np.isfinite(high), high, np.inf).max(axis=1)

    result[indices[slopes <= possible[inverse]]] = Ray.UNKNOWN
    result[indices[slopes <= skyline[inverse]]] = Ray.BLOCKED
    return result
