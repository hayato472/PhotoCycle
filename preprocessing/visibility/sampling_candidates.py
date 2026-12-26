
"""Experimental sampling algorithms for celestial disks."""

from dataclasses import dataclass
from enum import Enum
from numbers import Integral

import numpy as np
from numpy.typing import NDArray


FloatArray = NDArray[np.float64]

DISK_BOUNDARY_TOLERANCE = 1e-12
WEIGHT_SUM_TOLERANCE = 1e-12

MAX_SAMPLE_COUNT = 1_000_000
DEFAULT_SEED = 42


class SamplingMethod(str, Enum):
    """Supported experimental sampling methods."""

    SUNFLOWER = "sunflower"
    GRID = "grid"
    CONCENTRIC = "concentric"
    MONTE_CARLO = "monte_carlo"
    SOBOL = "sobol"
    HALTON = "halton"
    STRATIFIED = "stratified"


def validate_sample_count(count: int) -> int:
    """Validate the requested number of samples."""

    if isinstance(count, (bool, np.bool_)):
        raise ValueError(
            "Sample count must be an integer."
        )

    if not isinstance(count, Integral):
        raise ValueError(
            "Sample count must be an integer."
        )

    count = int(count)

    if not 1 <= count <= MAX_SAMPLE_COUNT:
        raise ValueError(
            f"Sample count must be between "
            f"1 and {MAX_SAMPLE_COUNT}."
        )

    return count


def validate_seed(seed: int | None) -> int | None:
    """Validate an optional non-negative random seed."""

    if seed is None:
        return None

    if isinstance(seed, (bool, np.bool_)):
        raise ValueError(
            "Seed must be a non-negative integer."
        )

    if not isinstance(seed, Integral):
        raise ValueError(
            "Seed must be a non-negative integer."
        )

    seed = int(seed)

    if seed < 0:
        raise ValueError(
            "Seed must be a non-negative integer."
        )

    return seed


def _as_float_array(
    values,
    name: str,
) -> FloatArray:
    """Convert real numeric data to an independent array."""

    if np.ma.isMaskedArray(values):
        raise ValueError(
            f"{name} must not be a masked array."
        )

    if isinstance(values, (list, tuple)):
        for item in values:
            if np.ma.isMaskedArray(item):
                raise ValueError(
                    f"{name} must not contain masked arrays."
                )

    try:
        if isinstance(values, np.ndarray):
            array = np.asarray(values)
        else:
            array = np.asarray(values, dtype=object)

        if array.dtype.kind == "O":
            from numbers import Real

            for value in array.flat:
                if (
                    isinstance(value, (bool, np.bool_))
                    or not isinstance(value, Real)
                ):
                    raise ValueError(
                        f"{name} must contain real numbers."
                    )

        elif array.dtype.kind not in "iuf":
            raise ValueError(
                f"{name} must contain real numbers."
            )

        result = np.array(
            array,
            dtype=np.float64,
            copy=True,
        )

    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"{name} must contain finite real numbers."
        ) from exc

    if not np.all(np.isfinite(result)):
        raise ValueError(
            f"{name} must contain finite real numbers."
        )

    return result


def validate_disk_coordinates(
    coordinates,
) -> FloatArray:
    """Validate coordinates inside the normalized disk."""

    points = _as_float_array(
        coordinates,
        "coordinates",
    )

    if (
        points.ndim != 2
        or points.shape[1] != 2
        or points.shape[0] == 0
    ):
        raise ValueError(
            "Coordinates must have shape (N, 2), "
            "where N is positive."
        )

    validate_sample_count(points.shape[0])

    if np.any(
        np.abs(points) > 1.0 + DISK_BOUNDARY_TOLERANCE
    ):
        raise ValueError(
            "Coordinates must be inside the unit disk."
        )

    radii = np.hypot(
        points[:, 0],
        points[:, 1],
    )

    if np.any(
        radii > 1.0 + DISK_BOUNDARY_TOLERANCE
    ):
        raise ValueError(
            "Coordinates must be inside the unit disk."
        )

    # Correct only small floating-point boundary errors.
    points /= np.maximum(
        radii,
        1.0,
    )[:, None]

    return points


def validate_weights(
    weights,
    count: int,
) -> FloatArray:
    """Validate normalized non-negative sample weights."""

    count = validate_sample_count(count)

    result = _as_float_array(
        weights,
        "weights",
    )

    if result.shape != (count,):
        raise ValueError(
            f"Weights must have shape ({count},)."
        )

    if np.any(result < 0.0):
        raise ValueError(
            "Weights must be non-negative."
        )

    if np.any(result > 1.0 + WEIGHT_SUM_TOLERANCE):
        raise ValueError(
            "Individual weights must not exceed one."
        )

    total = float(
        np.sum(result, dtype=np.float64)
    )

    if not np.isclose(
        total,
        1.0,
        rtol=0.0,
        atol=WEIGHT_SUM_TOLERANCE,
    ):
        raise ValueError(
            "Weights must sum to one."
        )

    # Remove small floating-point normalization errors.
    result /= total

    return result


def uniform_weights(count: int) -> FloatArray:
    """Create equal weights for all samples."""

    count = validate_sample_count(count)

    return np.full(
        count,
        1.0 / count,
        dtype=np.float64,
    )


def unit_square_to_disk(
    coordinates,
) -> FloatArray:
    """Map unit-square coordinates to a uniform-area disk."""

    points = _as_float_array(
        coordinates,
        "unit_square_coordinates",
    )

    if (
        points.ndim != 2
        or points.shape[1] != 2
        or points.shape[0] == 0
    ):
        raise ValueError(
            "Coordinates must have shape (N, 2), "
            "where N is positive."
        )

    validate_sample_count(points.shape[0])

    if np.any(points < 0.0) or np.any(points > 1.0):
        raise ValueError(
            "Unit-square coordinates must be in [0, 1]."
        )

    radii = np.sqrt(points[:, 0])
    angles = 2.0 * np.pi * points[:, 1]

    result = np.column_stack(
        (
            radii * np.cos(angles),
            radii * np.sin(angles),
        )
    )

    return validate_disk_coordinates(result)


@dataclass(frozen=True, slots=True, eq=False)
class SamplingResult:
    """Validated result of an experimental sampling method."""

    method: SamplingMethod
    requested_count: int
    coordinates: FloatArray
    weights: FloatArray
    seed: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.method, SamplingMethod):
            raise ValueError(
                "method must be a SamplingMethod."
            )

        requested_count = validate_sample_count(
            self.requested_count
        )

        coordinates = validate_disk_coordinates(
            self.coordinates
        )

        weights = validate_weights(
            self.weights,
            coordinates.shape[0],
        )

        seed = validate_seed(self.seed)

        # Protect the stored arrays from ordinary mutation.
        coordinates.setflags(write=False)
        weights.setflags(write=False)

        object.__setattr__(
            self,
            "requested_count",
            requested_count,
        )

        object.__setattr__(
            self,
            "coordinates",
            coordinates,
        )

        object.__setattr__(
            self,
            "weights",
            weights,
        )

        object.__setattr__(
            self,
            "seed",
            seed,
        )

    @property
    def actual_count(self) -> int:
        """Return the actual number of generated samples."""

        return self.coordinates.shape[0]


# ------------------------------------------------------------------
# Sunflower sampling
# ------------------------------------------------------------------

GOLDEN_ANGLE_RAD = np.pi * (3.0 - np.sqrt(5.0))


def sample_sunflower(count: int) -> SamplingResult:
    """Generate deterministic sunflower samples.

    The radial coordinates are placed at the midpoints
    of equal-area intervals.

    Each sample has an equal weight of 1 / count.
    """

    count = validate_sample_count(count)

    indices = np.arange(
        count,
        dtype=np.float64,
    )

    radii = np.sqrt(
        (indices + 0.5) / count
    )

    angles = np.remainder(
        indices * GOLDEN_ANGLE_RAD,
        2.0 * np.pi,
    )

    coordinates = np.column_stack(
        (
            radii * np.cos(angles),
            radii * np.sin(angles),
        )
    )

    return SamplingResult(
        method=SamplingMethod.SUNFLOWER,
        requested_count=count,
        coordinates=coordinates,
        weights=uniform_weights(count),
        seed=None,
    )


# ------------------------------------------------------------------
# Monte Carlo sampling
# ------------------------------------------------------------------

def sample_monte_carlo(
    count: int,
    seed: int | None = DEFAULT_SEED,
) -> SamplingResult:
    """Generate independent uniform-area disk samples.

    A local PCG64 random generator is used to avoid
    modifying global random state.

    A fixed seed provides reproducible samples.
    A seed of None uses system-provided entropy.
    """

    count = validate_sample_count(count)
    seed = validate_seed(seed)

    rng = np.random.Generator(
        np.random.PCG64(seed)
    )

    square_coordinates = rng.random(
        (count, 2),
        dtype=np.float64,
    )

    coordinates = unit_square_to_disk(
        square_coordinates
    )

    return SamplingResult(
        method=SamplingMethod.MONTE_CARLO,
        requested_count=count,
        coordinates=coordinates,
        weights=uniform_weights(count),
        seed=seed,
    )


# ------------------------------------------------------------------
# Square grid sampling
# ------------------------------------------------------------------

DEFAULT_GRID_SUBDIVISIONS = 32
MAX_GRID_SUBDIVISIONS = 256


def validate_grid_subdivisions(
    subdivisions: int,
) -> int:
    """Validate boundary-cell integration resolution."""

    if isinstance(subdivisions, (bool, np.bool_)):
        raise ValueError(
            "Subdivisions must be an integer."
        )

    if not isinstance(subdivisions, Integral):
        raise ValueError(
            "Subdivisions must be an integer."
        )

    subdivisions = int(subdivisions)

    if not 1 <= subdivisions <= MAX_GRID_SUBDIVISIONS:
        raise ValueError(
            f"Subdivisions must be between "
            f"1 and {MAX_GRID_SUBDIVISIONS}."
        )

    return subdivisions


def sample_grid(
    count: int,
    subdivisions: int = DEFAULT_GRID_SUBDIVISIONS,
) -> SamplingResult:
    """Generate area-weighted square-grid disk samples.

    Interior cells use their exact square area.
    Boundary cells use midpoint subcell integration.

    The actual number of samples can differ from
    the requested number.
    """

    count = validate_sample_count(count)

    subdivisions = validate_grid_subdivisions(
        subdivisions
    )

    divisions = max(
        1,
        int(np.floor(
            np.sqrt(4.0 * count / np.pi) + 0.5
        )),
    )

    cell_size = 2.0 / divisions
    half_size = cell_size / 2.0
    cell_area = cell_size ** 2

    axis = (
        -1.0
        + (np.arange(divisions) + 0.5)
        * cell_size
    )

    xx, yy = np.meshgrid(
        axis,
        axis,
        indexing="xy",
    )

    centers = np.column_stack(
        (xx.ravel(), yy.ravel())
    )

    absolute_centers = np.abs(centers)

    # Maximum distance within each square cell.
    farthest = absolute_centers + half_size

    fully_inside = (
        np.sum(farthest ** 2, axis=1) <= 1.0
    )

    # Minimum distance from the origin to each cell.
    nearest = np.maximum(
        absolute_centers - half_size,
        0.0,
    )

    intersects_disk = (
        np.sum(nearest ** 2, axis=1) < 1.0
    )

    boundary = (
        intersects_disk & ~fully_inside
    )

    interior_points = centers[fully_inside]

    interior_areas = np.full(
        len(interior_points),
        cell_area,
        dtype=np.float64,
    )

    offsets = (
        (np.arange(subdivisions) + 0.5)
        / subdivisions
        - 0.5
    ) * cell_size

    ox, oy = np.meshgrid(
        offsets,
        offsets,
        indexing="xy",
    )

    subcell_offsets = np.column_stack(
        (ox.ravel(), oy.ravel())
    )

    subcell_area = (
        cell_area / subdivisions ** 2
    )

    boundary_points = []
    boundary_areas = []

    for center in centers[boundary]:
        subcell_points = (
            center + subcell_offsets
        )

        inside = (
            np.sum(
                subcell_points ** 2,
                axis=1,
            ) <= 1.0
        )

        valid_points = subcell_points[inside]

        if len(valid_points) == 0:
            continue

        representative = np.mean(
            valid_points,
            axis=0,
        )

        area = (
            len(valid_points) * subcell_area
        )

        boundary_points.append(representative)
        boundary_areas.append(area)

    boundary_points_array = np.asarray(
        boundary_points,
        dtype=np.float64,
    ).reshape(-1, 2)

    boundary_areas_array = np.asarray(
        boundary_areas,
        dtype=np.float64,
    )

    coordinates = np.concatenate(
        (
            interior_points,
            boundary_points_array,
        ),
        axis=0,
    )

    areas = np.concatenate(
        (
            interior_areas,
            boundary_areas_array,
        )
    )

    if len(coordinates) == 0:
        raise RuntimeError(
            "Grid sampling produced no samples."
        )

    validate_sample_count(len(coordinates))

    total_area = float(
        np.sum(areas, dtype=np.float64)
    )

    if not np.isfinite(total_area) or total_area <= 0.0:
        raise RuntimeError(
            "Invalid estimated disk area."
        )

    weights = areas / total_area

    return SamplingResult(
        method=SamplingMethod.GRID,
        requested_count=count,
        coordinates=coordinates,
        weights=weights,
        seed=None,
    )


# ------------------------------------------------------------------
# Concentric ring sampling
# ------------------------------------------------------------------

def sample_concentric(
    count: int,
) -> SamplingResult:
    """Generate equal-area concentric-ring samples.

    The ring boundaries are adjusted according to
    integer sample allocations.

    Every sample represents the same nominal area.
    """

    count = validate_sample_count(count)

    # A single sample represents the entire disk.
    if count == 1:
        return SamplingResult(
            method=SamplingMethod.CONCENTRIC,
            requested_count=1,
            coordinates=np.zeros(
                (1, 2),
                dtype=np.float64,
            ),
            weights=uniform_weights(1),
            seed=None,
        )

    ring_count = max(
        1,
        int(np.floor(
            np.sqrt(count / np.pi) + 0.5
        )),
    )

    nominal_boundaries = np.linspace(
        0.0,
        1.0,
        ring_count + 1,
        dtype=np.float64,
    )

    cumulative_counts = np.floor(
        count * nominal_boundaries ** 2 + 0.5
    ).astype(np.int64)

    cumulative_counts[0] = 0
    cumulative_counts[-1] = count

    ring_counts = np.diff(
        cumulative_counts
    )

    if np.any(ring_counts <= 0):
        raise RuntimeError(
            "Every ring must contain at least one sample."
        )

    if int(np.sum(ring_counts)) != count:
        raise RuntimeError(
            "Incorrect concentric sample allocation."
        )

    squared_boundaries = (
        cumulative_counts.astype(np.float64)
        / count
    )

    coordinates = np.empty(
        (count, 2),
        dtype=np.float64,
    )

    for ring_index, samples_in_ring in enumerate(
        ring_counts
    ):
        samples_in_ring = int(samples_in_ring)

        inner_squared = squared_boundaries[
            ring_index
        ]

        outer_squared = squared_boundaries[
            ring_index + 1
        ]

        radius = np.sqrt(
            (inner_squared + outer_squared)
            / 2.0
        )

        offset = np.remainder(
            ring_index * GOLDEN_ANGLE_RAD,
            2.0 * np.pi,
        )

        angles = (
            2.0 * np.pi
            * np.arange(
                samples_in_ring,
                dtype=np.float64,
            )
            / samples_in_ring
            + offset
        )

        start = int(
            cumulative_counts[ring_index]
        )

        end = int(
            cumulative_counts[ring_index + 1]
        )

        coordinates[start:end, 0] = (
            radius * np.cos(angles)
        )

        coordinates[start:end, 1] = (
            radius * np.sin(angles)
        )

    return SamplingResult(
        method=SamplingMethod.CONCENTRIC,
        requested_count=count,
        coordinates=coordinates,
        weights=uniform_weights(count),
        seed=None,
    )

# ------------------------------------------------------------------
# Sobol quasi-Monte Carlo sampling
# ------------------------------------------------------------------

def sample_sobol(
    count: int,
    seed: int = 42,
) -> SamplingResult:
    """Generate scrambled Sobol disk samples.

    The requested sample count must be a power of two.
    Samples are reproducible for a fixed seed.
    """

    from scipy.stats import qmc

    count = validate_sample_count(count)
    seed = validate_seed(seed)

    if count & (count - 1):
        raise ValueError(
            "Sobol sample count must be a power of two."
        )

    exponent = count.bit_length() - 1

    sampler = qmc.Sobol(
        d=2,
        scramble=True,
        seed=seed,
    )

    square_points = sampler.random_base2(
        m=exponent,
    )

    coordinates = unit_square_to_disk(
        square_points,
    )

    return SamplingResult(
        method=SamplingMethod.SOBOL,
        requested_count=count,
        coordinates=coordinates,
        weights=uniform_weights(count),
        seed=seed,
    )

# ------------------------------------------------------------------
# Halton quasi-Monte Carlo sampling
# ------------------------------------------------------------------

def sample_halton(
    count: int,
    seed: int = 42,
) -> SamplingResult:
    """Generate scrambled Halton disk samples.

    Arbitrary positive sample counts are supported.
    Samples are reproducible for a fixed seed.
    """

    from scipy.stats import qmc

    count = validate_sample_count(count)
    seed = validate_seed(seed)

    sampler = qmc.Halton(
        d=2,
        scramble=True,
        seed=seed,
    )

    square_points = sampler.random(
        n=count,
    )

    coordinates = unit_square_to_disk(
        square_points,
    )

    return SamplingResult(
        method=SamplingMethod.HALTON,
        requested_count=count,
        coordinates=coordinates,
        weights=uniform_weights(count),
        seed=seed,
    )

# ------------------------------------------------------------------
# Stratified disk sampling
# ------------------------------------------------------------------

def _stratified_ring_layout(
    count: int,
) -> tuple[FloatArray, NDArray[np.int64]]:
    """Construct equal-area annular-sector strata.

    Returns squared radial boundaries and the number
    of sectors assigned to each annular ring.
    """

    from math import isqrt

    count = validate_sample_count(count)

    ring_count = isqrt(count)

    indices = np.arange(
        ring_count + 1,
        dtype=np.float64,
    )

    cumulative = np.rint(
        count * (indices / ring_count) ** 2
    ).astype(np.int64)

    cumulative[0] = 0
    cumulative[-1] = count

    ring_sizes = np.diff(cumulative)

    if np.any(ring_sizes <= 0):
        raise RuntimeError(
            "Stratified layout contains an empty ring."
        )

    if int(ring_sizes.sum()) != count:
        raise RuntimeError(
            "Stratified layout has an invalid sample count."
        )

    squared_boundaries = (
        cumulative.astype(np.float64) / count
    )

    return squared_boundaries, ring_sizes


def sample_stratified(
    count: int,
    seed: int | None = DEFAULT_SEED,
) -> SamplingResult:
    """Generate one random sample per equal-area stratum.

    Arbitrary positive sample counts are supported.
    Samples are reproducible for a fixed seed.

    Increasing the sample count changes the strata,
    so prefix consistency is not guaranteed.
    """

    count = validate_sample_count(count)
    seed = validate_seed(seed)

    squared_boundaries, ring_sizes = (
        _stratified_ring_layout(count)
    )

    ring_count = len(ring_sizes)

    ring_indices = np.repeat(
        np.arange(ring_count, dtype=np.int64),
        ring_sizes,
    )

    ring_starts = np.cumsum(
        ring_sizes,
        dtype=np.int64,
    ) - ring_sizes

    sector_indices = (
        np.arange(count, dtype=np.int64)
        - ring_starts[ring_indices]
    )

    sectors_per_ring = ring_sizes[ring_indices]

    rng = np.random.Generator(
        np.random.PCG64(seed)
    )

    random_points = rng.random(
        (count, 2),
        dtype=np.float64,
    )

    inner_squared = squared_boundaries[
        ring_indices
    ]

    outer_squared = squared_boundaries[
        ring_indices + 1
    ]

    radii = np.sqrt(
        inner_squared
        + random_points[:, 0]
        * (outer_squared - inner_squared)
    )

    phases = np.remainder(
        ring_indices * GOLDEN_ANGLE_RAD,
        2.0 * np.pi,
    )

    angles = (
        2.0 * np.pi
        * (sector_indices + random_points[:, 1])
        / sectors_per_ring
        + phases
    )

    coordinates = np.column_stack((
        radii * np.cos(angles),
        radii * np.sin(angles),
    ))

    return SamplingResult(
        method=SamplingMethod.STRATIFIED,
        requested_count=count,
        coordinates=coordinates,
        weights=uniform_weights(count),
        seed=seed,
    )
