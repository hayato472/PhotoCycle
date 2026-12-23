import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
from skyfield import almanac
from skyfield.api import load, load_file, wgs84

from config import EPHEMERIS_PATH, ROOT_DIR


LATITUDE = 35.4549
LONGITUDE = 139.6314
ELEVATION_M = 10.0

TIMEZONE = ZoneInfo("Asia/Tokyo")

START_TIME = datetime(
    2027, 1, 1,
    tzinfo=TIMEZONE,
)

END_TIME = START_TIME + timedelta(days=1)

MOON_RADIUS_KM = 1737.4
STANDARD_REFRACTION_DEG = 34 / 60

OUTPUT_PATH = (
    ROOT_DIR
    / "data"
    / "visualization"
    / "astronomy"
    / "celestial_events.json"
)


def format_time(t):
    return t.utc_datetime().astimezone(
        TIMEZONE
    ).isoformat(timespec="seconds")


def find_events(t0, t1, function, names):
    times, states = almanac.find_discrete(
        t0,
        t1,
        function,
    )

    return [
        {
            "event": names[int(state)],
            "datetime_jst": format_time(t),
        }
        for t, state in zip(times, states)
        if t.tt < t1.tt
    ]


def find_intervals(t0, t1, function):
    times, states = almanac.find_discrete(
        t0,
        t1,
        function,
    )

    intervals = []

    active = bool(function(t0))
    start = t0 if active else None

    for t, state in zip(times, states):
        if t.tt >= t1.tt:
            break

        new_state = bool(state)

        if new_state and not active:
            start = t

        elif active and not new_state:
            intervals.append((start, t))
            start = None

        active = new_state

    if active and start is not None:
        intervals.append((start, t1))

    return [
        {
            "start_jst": format_time(start),
            "end_jst": format_time(end),
            "duration_minutes": round(
                float(end.tt - start.tt) * 1440,
                3,
            ),
        }
        for start, end in intervals
    ]


def make_altitude_band(
    observer,
    sun,
    lower,
    upper,
):
    def function(t):
        altitude = (
            observer.at(t)
            .observe(sun)
            .apparent()
            .altaz()[0]
            .degrees
        )

        return (
            (altitude >= lower)
            & (altitude < upper)
        )

    # 探索間隔：1分
    function.step_days = 1 / 1440

    return function


def make_moon_horizon(observer, moon):
    def function(t):
        altitude, _, distance = (
            observer.at(t)
            .observe(moon)
            .apparent()
            .altaz()
        )

        angular_radius = np.degrees(
            np.arcsin(
                MOON_RADIUS_KM / distance.km
            )
        )

        return (
            altitude.degrees
            + angular_radius
            + STANDARD_REFRACTION_DEG
            >= 0
        )

    function.step_days = 1 / 1440

    return function


def main():
    start = time.perf_counter()

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    ephemeris = load_file(
        str(EPHEMERIS_PATH)
    )

    try:
        timescale = load.timescale(
            builtin=True
        )

        t0 = timescale.from_datetime(
            START_TIME
        )

        t1 = timescale.from_datetime(
            END_TIME
        )

        location = wgs84.latlon(
            latitude_degrees=LATITUDE,
            longitude_degrees=LONGITUDE,
            elevation_m=ELEVATION_M,
        )

        earth = ephemeris["earth"]
        sun = ephemeris["sun"]
        moon = ephemeris["moon"]

        observer = earth + location

        # 日の出・日の入り
        solar_events = find_events(
            t0,
            t1,
            almanac.sunrise_sunset(
                ephemeris,
                location,
            ),
            {
                0: "sunset",
                1: "sunrise",
            },
        )

        # 月の出・月の入り
        lunar_events = find_events(
            t0,
            t1,
            make_moon_horizon(
                observer,
                moon,
            ),
            {
                0: "moonset",
                1: "moonrise",
            },
        )

        # ゴールデンアワー
        golden_hours = find_intervals(
            t0,
            t1,
            make_altitude_band(
                observer,
                sun,
                -4.0,
                6.0,
            ),
        )

        # ブルーアワー
        blue_hours = find_intervals(
            t0,
            t1,
            make_altitude_band(
                observer,
                sun,
                -6.0,
                -4.0,
            ),
        )

        # 薄明状態の変化
        twilight_events = find_events(
            t0,
            t1,
            almanac.dark_twilight_day(
                ephemeris,
                location,
            ),
            {
                0: "night",
                1: "astronomical_twilight",
                2: "nautical_twilight",
                3: "civil_twilight",
                4: "day",
            },
        )

        report = {
            "status": "success",
            "ephemeris": "DE440s",
            "date": START_TIME.date().isoformat(),
            "timezone": str(TIMEZONE),
            "observer": {
                "latitude": LATITUDE,
                "longitude": LONGITUDE,
                "ellipsoid_height_m": ELEVATION_M,
            },
            "assumptions": {
                "terrain_checked": False,
                "buildings_checked": False,
                "horizon_altitude_deg": 0.0,
                "standard_refraction_deg":
                    STANDARD_REFRACTION_DEG,
                "golden_hour_altitude_deg":
                    [-4.0, 6.0],
                "blue_hour_altitude_deg":
                    [-6.0, -4.0],
            },
            "solar_events": solar_events,
            "lunar_events": lunar_events,
            "golden_hours": golden_hours,
            "blue_hours": blue_hours,
            "twilight_events": twilight_events,
        }

        OUTPUT_PATH.write_text(
            json.dumps(
                report,
                indent=2,
                ensure_ascii=False,
            ) + "\n",
            encoding="utf-8",
        )

        print(
            json.dumps(
                report,
                indent=2,
                ensure_ascii=False,
            )
        )

    finally:
        ephemeris.close()

    elapsed = time.perf_counter() - start

    print()
    print(f"Total elapsed: {elapsed:.3f} s")
    print(f"Report saved: {OUTPUT_PATH}")
    print("Celestial event calculation: SUCCESS")


if __name__ == "__main__":
    main()