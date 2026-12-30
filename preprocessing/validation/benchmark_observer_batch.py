
"""Experimental same-instant multi-observer astronomy benchmark."""

from datetime import datetime, timezone
from statistics import median
from time import perf_counter

import numpy as np

from skyfield.api import wgs84
from skyfield import almanac

from src.config.settings import get_settings
from src.model.astronomy import CelestialBody, Observer
from src.repository.ephemeris_repository import EphemerisRepository
from src.algorithm.astronomy.position import CelestialPositionCalculator


OBSERVER_COUNT = 656
REPEAT = 5

INSTANT = datetime(
    2026, 12, 29, 7, 0,
    tzinfo=timezone.utc,
)


def create_observers(count):

    rng = np.random.default_rng(42)

    latitudes = rng.uniform(35.440, 35.470, count)
    longitudes = rng.uniform(139.620, 139.660, count)
    heights = rng.uniform(1.5, 50.0, count)

    return [
        Observer(
            latitude=float(lat),
            longitude=float(lon),
            ellipsoid_height_m=float(height),
        )
        for lat, lon, height in zip(
            latitudes, longitudes, heights
        )
    ]


def calculate_scalar(calculator, body, observers):

    results = [
        calculator.calculate(body, observer, INSTANT)
        for observer in observers
    ]

    return {
        "azimuth": np.array([
            r.azimuth_deg for r in results
        ]),
        "altitude": np.array([
            r.altitude_deg for r in results
        ]),
        "distance": np.array([
            r.distance_km for r in results
        ]),
        "diameter": np.array([
            r.angular_diameter_deg for r in results
        ]),
        "phase": (
            np.array([r.phase_angle_deg for r in results])
            if body == CelestialBody.MOON else None
        ),
        "illumination": (
            np.array([
                r.illumination_percent for r in results
            ])
            if body == CelestialBody.MOON else None
        ),
    }


def calculate_batch(calculator, body, observers):

    repository = calculator.repository
    ephemeris = repository.ephemeris
    timescale = repository.timescale

    count = len(observers)

    latitudes = np.array([
        o.latitude for o in observers
    ])

    longitudes = np.array([
        o.longitude for o in observers
    ])

    heights = np.array([
        o.ellipsoid_height_m for o in observers
    ])

    times = timescale.from_datetimes(
        [INSTANT] * count
    )

    calculator._validate_coverage(times)

    location = wgs84.latlon(
        latitude_degrees=latitudes,
        longitude_degrees=longitudes,
        elevation_m=heights,
    )

    observer_vector = ephemeris["earth"] + location

    apparent = (
        observer_vector
        .at(times)
        .observe(ephemeris[body.value])
        .apparent()
    )

    altitude, azimuth, distance = apparent.altaz()

    distances = np.asarray(
        distance.km, dtype=np.float64
    )

    radius = (
        calculator.SUN_RADIUS_KM
        if body == CelestialBody.SUN
        else calculator.MOON_RADIUS_KM
    )

    phase = None
    illumination = None

    if body == CelestialBody.MOON:

        phase = np.asarray(
            almanac.moon_phase(
                ephemeris, times
            ).degrees,
            dtype=np.float64,
        ) % 360.0

        illumination = np.clip(
            apparent.fraction_illuminated(
                ephemeris["sun"]
            ) * 100.0,
            0.0,
            100.0,
        )

    return {
        "azimuth": np.asarray(
            azimuth.degrees, dtype=np.float64
        ) % 360.0,
        "altitude": np.asarray(
            altitude.degrees, dtype=np.float64
        ),
        "distance": distances,
        "diameter": calculator._angular_diameter(
            radius, distances
        ),
        "phase": phase,
        "illumination": illumination,
    }


def compare(expected, actual):

    tolerances = {
        "azimuth": 1e-8,
        "altitude": 1e-8,
        "distance": 1e-5,
        "diameter": 1e-8,
        "phase": 1e-8,
        "illumination": 1e-8,
    }

    for key, tolerance in tolerances.items():

        if expected[key] is None:
            assert actual[key] is None
            continue

        assert expected[key].shape == actual[key].shape

        assert np.all(np.isfinite(expected[key]))
        assert np.all(np.isfinite(actual[key]))

        difference = actual[key] - expected[key]

        if key in ("azimuth", "phase"):
            difference = (
                (difference + 180.0) % 360.0
            ) - 180.0

        error = float(np.max(np.abs(difference)))

        print(
            f"  {key:14s}: "
            f"max error={error:.12e}, "
            f"tolerance={tolerance:.1e}"
        )

        assert error <= tolerance, (
            f"{key}: numerical mismatch"
        )

    assert np.array_equal(
        expected["altitude"] >= 0,
        actual["altitude"] >= 0,
    )


def benchmark(calculator, body, observers):

    scalar_times = []
    batch_times = []

    print(f"\n=== {body.value.upper()} ===")
    print(f"Observers: {len(observers)}")

    # Warm-up
    calculate_scalar(calculator, body, observers[:2])
    calculate_batch(calculator, body, observers[:2])

    for index in range(REPEAT):

        start = perf_counter()

        expected = calculate_scalar(
            calculator, body, observers
        )

        scalar_ms = (perf_counter() - start) * 1000

        start = perf_counter()

        actual = calculate_batch(
            calculator, body, observers
        )

        batch_ms = (perf_counter() - start) * 1000

        scalar_times.append(scalar_ms)
        batch_times.append(batch_ms)

        print(
            f"\nRun {index + 1}: "
            f"scalar={scalar_ms:.3f} ms, "
            f"batch={batch_ms:.3f} ms"
        )

        compare(expected, actual)

    scalar_median = median(scalar_times)
    batch_median = median(batch_times)

    print("\n--- Summary ---")
    print(f"Scalar median: {scalar_median:.3f} ms")
    print(f"Batch median:  {batch_median:.3f} ms")
    print(f"Speedup:       {scalar_median / batch_median:.2f}x")
    print("PASS: Numerical comparison")


def main():

    settings = get_settings()

    repository = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    repository.load()

    try:

        calculator = CelestialPositionCalculator(
            repository
        )

        observers = create_observers(OBSERVER_COUNT)

        for body in (
            CelestialBody.SUN,
            CelestialBody.MOON,
        ):
            benchmark(
                calculator,
                body,
                observers,
            )

    finally:
        repository.close()


if __name__ == "__main__":
    main()
