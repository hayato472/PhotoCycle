import numpy as np


def conservative_composition_mask(
    origins,
    bounds_min,
    bounds_max,
    celestial_azimuths_deg,
    celestial_altitudes_deg,
    angular_diameter_deg,
    min_score=0.08,
    sigma_deg=1.5,
):
    """
    Conservative prefilter for the existing
    angular bounding-box composition score.

    True:
        Detailed evaluation is required.

    False:
        The existing score cannot reach min_score.

    This function does not calculate the final
    composition score.
    """

    origins = np.asarray(origins, dtype=np.float64)

    minimum = np.asarray(bounds_min, dtype=np.float64)
    maximum = np.asarray(bounds_max, dtype=np.float64)

    if origins.ndim != 2 or origins.shape[1] != 3:
        raise ValueError("Invalid origins")

    if minimum.shape != (3,) or maximum.shape != (3,):
        raise ValueError("Invalid bounds")

    if not np.isfinite(origins).all():
        raise ValueError("Non-finite origins")

    if (
        not np.isfinite(minimum).all()
        or not np.isfinite(maximum).all()
        or np.any(minimum > maximum)
    ):
        raise ValueError("Invalid bounds")

    if not np.isfinite(min_score) or not 0 < min_score <= 1:
        raise ValueError("Invalid min_score")

    if not np.isfinite(sigma_deg) or sigma_deg <= 0:
        raise ValueError("Invalid sigma")

    count = len(origins)

    azimuths = np.broadcast_to(
        np.asarray(celestial_azimuths_deg, dtype=np.float64),
        (count,),
    )

    altitudes = np.broadcast_to(
        np.asarray(celestial_altitudes_deg, dtype=np.float64),
        (count,),
    )

    diameters = np.broadcast_to(
        np.asarray(angular_diameter_deg, dtype=np.float64),
        (count,),
    )

    if (
        not np.isfinite(azimuths).all()
        or not np.isfinite(altitudes).all()
        or not np.isfinite(diameters).all()
    ):
        raise ValueError("Non-finite celestial values")

    if np.any(np.abs(altitudes) > 90):
        raise ValueError("Invalid altitude")

    if np.any((diameters <= 0) | (diameters >= 180)):
        raise ValueError("Invalid angular diameter")

    center = (minimum + maximum) / 2.0

    center_vectors = center - origins

    center_azimuths = np.degrees(
        np.arctan2(
            center_vectors[:, 0],
            center_vectors[:, 1],
        )
    ) % 360.0

    inside_horizontal = np.all(
        (origins[:, :2] >= minimum[:2])
        & (origins[:, :2] <= maximum[:2]),
        axis=1,
    )

    # Four corners of the horizontal AABB.
    corners = np.array([
        [minimum[0], minimum[1]],
        [minimum[0], maximum[1]],
        [maximum[0], minimum[1]],
        [maximum[0], maximum[1]],
    ])

    vectors = (
        corners[None, :, :]
        - origins[:, None, :2]
    )

    corner_azimuths = np.degrees(
        np.arctan2(
            vectors[:, :, 0],
            vectors[:, :, 1],
        )
    ) % 360.0

    offsets = (
        corner_azimuths
        - center_azimuths[:, None]
        + 180.0
    ) % 360.0 - 180.0

    min_offset = offsets.min(axis=1)
    max_offset = offsets.max(axis=1)

    celestial_offset = (
        azimuths - center_azimuths + 180.0
    ) % 360.0 - 180.0

    # Minimum circular distance to the interval.
    azimuth_gap = np.full(count, np.inf)

    for shift in (-360.0, 0.0, 360.0):

        shifted_offset = celestial_offset + shift

        nearest_offset = np.clip(
            shifted_offset,
            min_offset,
            max_offset,
        )

        azimuth_gap = np.minimum(
            azimuth_gap,
            np.abs(
                shifted_offset - nearest_offset
            ),
        )

    # Minimum horizontal distance to the AABB.
    nearest_xy = np.clip(
        origins[:, :2],
        minimum[:2],
        maximum[:2],
    )

    horizontal_min = np.linalg.norm(
        nearest_xy - origins[:, :2],
        axis=1,
    )

    # Maximum horizontal distance to the AABB.
    horizontal_max = np.linalg.norm(
        vectors,
        axis=2,
    ).max(axis=1)

    z_min = minimum[2] - origins[:, 2]
    z_max = maximum[2] - origins[:, 2]

    lower_distance = np.where(
        z_min < 0,
        horizontal_min,
        horizontal_max,
    )

    upper_distance = np.where(
        z_max >= 0,
        horizontal_min,
        horizontal_max,
    )

    min_altitude = np.degrees(
        np.arctan2(z_min, lower_distance)
    )

    max_altitude = np.degrees(
        np.arctan2(z_max, upper_distance)
    )

    nearest_altitude = np.clip(
        altitudes,
        min_altitude,
        max_altitude,
    )

    vertical_gap = np.abs(
        altitudes - nearest_altitude
    )

    # Conservative lower bound for the cosine
    # correction used by evaluate_composition().
    mean_min = (altitudes + min_altitude) / 2.0
    mean_max = (altitudes + max_altitude) / 2.0

    maximum_abs_mean = np.maximum(
        np.abs(mean_min),
        np.abs(mean_max),
    )

    cosine_lower_bound = np.maximum(
        0.0,
        np.cos(np.radians(maximum_abs_mean)),
    )

    horizontal_gap = (
        azimuth_gap * cosine_lower_bound
    )

    center_gap_lower_bound = np.hypot(
        horizontal_gap,
        vertical_gap,
    )

    maximum_center_gap = (
        diameters / 2.0
        + sigma_deg * np.sqrt(
            -2.0 * np.log(min_score)
        )
    )

    # Keep uncertain boundary cases.
    tolerance_deg = 1e-7

    mask = (
        center_gap_lower_bound
        <= maximum_center_gap + tolerance_deg
    )

    # Never prune geometrically ambiguous cases.
    mask |= inside_horizontal
    mask |= horizontal_min <= 1e-9
    mask |= (max_offset - min_offset) >= 180.0

    return mask