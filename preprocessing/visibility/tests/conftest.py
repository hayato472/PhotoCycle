import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from preprocessing.visibility.sampling_candidates import (
    SamplingMethod,
    SamplingResult,
    sample_sunflower,
    sample_grid,
    sample_concentric,
    sample_monte_carlo,
    sample_sobol,
    sample_halton,
    sample_stratified,
)


# --------------------------------------------------
# Common numerical settings
# --------------------------------------------------

ABS_TOL = 1e-12
AREA_TOL = 1e-8

DEFAULT_SEED = 42

SAMPLE_COUNTS = (
    16,
    32,
    64,
    128,
    256,
    512,
    1024,
    2048,
    4096,
)

SMALL_SAMPLE_COUNTS = (
    1,
    2,
    3,
    4,
    5,
    7,
    8,
    9,
    15,
    16,
    17,
    31,
)

RANDOM_SEEDS = (
    0,
    1,
    42,
)

ANGULAR_DIAMETERS = (
    0.0001,
    0.49,
    0.53,
    0.57,
    1.0,
    10.0,
    90.0,
    179.0,
)

ORIENTATIONS = (
    (0.0, 0.0),
    (90.0, 0.0),
    (180.0, 30.0),
    (270.0, 15.0),
    (359.999, 45.0),
    (45.0, -5.0),
    (123.0, 89.999),
    (0.0, 90.0),
    (270.0, -90.0),
)


# --------------------------------------------------
# Sampling method fixture
# --------------------------------------------------

SAMPLING_METHODS = (
    (
        "sunflower",
        sample_sunflower,
        False,
    ),
    (
        "grid",
        sample_grid,
        False,
    ),
    (
        "concentric",
        sample_concentric,
        False,
    ),
    (
        "monte_carlo",
        sample_monte_carlo,
        True,
    ),
    (
        "sobol",
        sample_sobol,
        True,
    ),
    (
        "halton",
        sample_halton,
        True,
    ),
    (
        "stratified",
        sample_stratified,
        True,
    ),
)


@pytest.fixture(
    params=SAMPLING_METHODS,
    ids=[
        item[0]
        for item in SAMPLING_METHODS
    ],
)
def sampling_method(request):
    return request.param


@pytest.fixture
def make_sampling():

    def factory(
        method,
        count,
        seed=DEFAULT_SEED,
    ):
        name, generator, randomized = method

        if randomized:
            return generator(
                count,
                seed=seed,
            )

        return generator(count)

    return factory


# --------------------------------------------------
# Celestial disk fixtures
# --------------------------------------------------

@pytest.fixture
def celestial_disk():
    return CelestialDisk(
        azimuth_deg=180.0,
        altitude_deg=30.0,
        angular_diameter_deg=0.53,
    )


@pytest.fixture(
    params=ANGULAR_DIAMETERS,
)
def angular_diameter(request):
    return request.param


@pytest.fixture(
    params=ORIENTATIONS,
    ids=[
        f"az{azimuth}_alt{altitude}"
        for azimuth, altitude in ORIENTATIONS
    ],
)
def orientation(request):
    return request.param


# --------------------------------------------------
# Sampling result fixtures
# --------------------------------------------------

@pytest.fixture
def uniform_sampling():
    return sample_sunflower(128)


@pytest.fixture
def non_uniform_sampling():
    return SamplingResult(
        method=SamplingMethod.GRID,
        requested_count=4,
        coordinates=np.array(
            [
                [-0.5, 0.0],
                [0.5, 0.0],
                [0.0, -0.5],
                [0.0, 0.5],
            ],
            dtype=np.float64,
        ),
        weights=np.array(
            [0.1, 0.2, 0.3, 0.4],
            dtype=np.float64,
        ),
        seed=None,
    )


@pytest.fixture
def zero_weight_sampling():
    return SamplingResult(
        method=SamplingMethod.GRID,
        requested_count=4,
        coordinates=np.array(
            [
                [-0.5, 0.0],
                [0.5, 0.0],
                [0.0, -0.5],
                [0.0, 0.5],
            ],
            dtype=np.float64,
        ),
        weights=np.array(
            [0.0, 0.3, 0.0, 0.7],
            dtype=np.float64,
        ),
        seed=None,
    )


# --------------------------------------------------
# Boundary coordinate fixture
# --------------------------------------------------

@pytest.fixture
def boundary_coordinates():

    points = [
        (0.0, 0.0),
        (1.0, 0.0),
        (-1.0, 0.0),
        (0.0, 1.0),
        (0.0, -1.0),
    ]

    angles = np.linspace(
        0.0,
        2.0 * np.pi,
        72,
        endpoint=False,
    )

    inner_radius = np.nextafter(
        1.0,
        0.0,
    )

    for radius in (1.0, inner_radius):

        for angle in angles:
            points.append(
                (
                    radius * np.cos(angle),
                    radius * np.sin(angle),
                )
            )

    near_center_angles = np.linspace(
        0.0,
        2.0 * np.pi,
        8,
        endpoint=False,
    )

    for radius in (
        1e-15,
        1e-12,
        1e-9,
        1e-6,
    ):
        for angle in near_center_angles:
            points.append(
                (
                    radius * np.cos(angle),
                    radius * np.sin(angle),
                )
            )

    return np.asarray(
        points,
        dtype=np.float64,
    )