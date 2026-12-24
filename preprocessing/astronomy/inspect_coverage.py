
import sys
from pathlib import Path

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(ROOT_DIR / "backend"),
)

from src.config.settings import get_settings
from src.model.astronomy import (
    CelestialBody,
    Observer,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)
from src.algorithm.astronomy.position import (
    CelestialPositionCalculator,
)
from src.algorithm.astronomy.events import (
    CelestialEventCalculator,
)
from src.algorithm.astronomy.time_windows import (
    TimeWindowCalculator,
)


OBSERVER = Observer(
    latitude=35.4549,
    longitude=139.6314,
    ellipsoid_height_m=10.0,
)

SECONDS_PER_DAY = 86400.0

OFFSETS_SECONDS = [
    -86400,
    -3600,
    -600,
    -60,
    -1,
    0,
    1,
    60,
    300,
    600,
    3600,
    86400,
]


def inspect_positions(
    repository,
    calculator,
):

    info = repository.info
    timescale = repository.timescale

    results = []

    for boundary_name, boundary_jd in (
        ("START", info.start_jd),
        ("END", info.end_jd),
    ):

        print()
        print("=" * 80)
        print(f"{boundary_name} BOUNDARY")
        print(f"TDB JD: {boundary_jd}")
        print("=" * 80)

        for offset in OFFSETS_SECONDS:

            requested_jd = (
                boundary_jd
                + offset / SECONDS_PER_DAY
            )

            time = timescale.tdb_jd(
                requested_jd
            )

            datetime_utc = time.utc_datetime()

            for body in CelestialBody:

                try:

                    position = calculator.calculate(
                        body,
                        OBSERVER,
                        datetime_utc,
                    )

                    assert np.isfinite(
                        position.azimuth_deg
                    )

                    assert np.isfinite(
                        position.altitude_deg
                    )

                    status = "SUCCESS"

                    detail = (
                        f"az={position.azimuth_deg:.4f}, "
                        f"alt={position.altitude_deg:.4f}"
                    )

                except Exception as error:

                    status = type(error).__name__

                    detail = str(error).replace(
                        "\n",
                        " ",
                    )

                print(
                    f"{boundary_name:5s} | "
                    f"{offset:+7d}s | "
                    f"{body.value:4s} | "
                    f"{status:20s} | "
                    f"{detail}"
                )

                results.append(status)

    return results


def inspect_searches(
    repository,
    event_calculator,
    window_calculator,
):

    info = repository.info
    timescale = repository.timescale

    periods = [
        (
            "START + 1 second",
            info.start_jd + 1 / SECONDS_PER_DAY,
            info.start_jd + 0.25,
        ),
        (
            "START + 10 minutes",
            info.start_jd + 600 / SECONDS_PER_DAY,
            info.start_jd + 0.25,
        ),
        (
            "START + 1 day",
            info.start_jd + 1,
            info.start_jd + 2,
        ),
        (
            "END - 1 second",
            info.end_jd - 0.25,
            info.end_jd - 1 / SECONDS_PER_DAY,
        ),
        (
            "END - 10 minutes",
            info.end_jd - 0.25,
            info.end_jd - 600 / SECONDS_PER_DAY,
        ),
        (
            "END - 1 day",
            info.end_jd - 2,
            info.end_jd - 1,
        ),
    ]

    print()
    print("=" * 80)
    print("EVENT AND TIME WINDOW SEARCHES")
    print("=" * 80)

    for name, start_jd, end_jd in periods:

        start = timescale.tdb_jd(
            start_jd
        ).utc_datetime()

        end = timescale.tdb_jd(
            end_jd
        ).utc_datetime()

        print()
        print(name)
        print(f"Period: {start} - {end}")

        for body in CelestialBody:

            try:

                events = event_calculator.find_events(
                    body,
                    OBSERVER,
                    start,
                    end,
                )

                print(
                    f"{body.value} events: "
                    f"SUCCESS ({len(events)} events)"
                )

            except Exception as error:

                print(
                    f"{body.value} events: "
                    f"{type(error).__name__}: "
                    f"{error}"
                )

        try:

            windows = window_calculator.find_windows(
                OBSERVER,
                start,
                end,
            )

            print(
                "Time windows: "
                f"SUCCESS ({len(windows)} windows)"
            )

        except Exception as error:

            print(
                "Time windows: "
                f"{type(error).__name__}: "
                f"{error}"
            )


def main():

    settings = get_settings()

    repository = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    try:

        info = repository.load()

        print()
        print(f"Dataset: {info.dataset}")
        print(f"Start JD: {info.start_jd}")
        print(f"End JD: {info.end_jd}")
        print(f"Time scale: {info.time_scale}")

        position_calculator = (
            CelestialPositionCalculator(repository)
        )

        event_calculator = (
            CelestialEventCalculator(repository)
        )

        window_calculator = (
            TimeWindowCalculator(repository)
        )

        results = inspect_positions(
            repository,
            position_calculator,
        )

        inspect_searches(
            repository,
            event_calculator,
            window_calculator,
        )

        print()
        print("=" * 80)
        print("POSITION TEST SUMMARY")
        print("=" * 80)

        for status in sorted(set(results)):

            print(
                f"{status}: {results.count(status)}"
            )

        print(f"Total: {len(results)}")

    finally:

        repository.close()

        print()
        print(
            "Repository closed:",
            not repository.is_loaded,
        )


if __name__ == "__main__":
    main()
