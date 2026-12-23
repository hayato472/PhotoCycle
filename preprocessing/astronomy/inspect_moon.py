import csv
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
    2027, 1, 1, 0, 0, 0,
    tzinfo=TIMEZONE,
)

INTERVAL_MINUTES = 10
SAMPLE_COUNT = 144

# 月の平均半径
MOON_RADIUS_KM = 1737.4

OUTPUT_DIR = (
    ROOT_DIR
    / "data"
    / "visualization"
    / "astronomy"
)

OUTPUT_PATH = OUTPUT_DIR / "moon_positions.csv"


def main() -> None:
    start = time.perf_counter()

    OUTPUT_DIR.mkdir(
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

        earth = ephemeris["earth"]
        moon = ephemeris["moon"]
        sun = ephemeris["sun"]

        observer = earth + wgs84.latlon(
            latitude_degrees=LATITUDE,
            longitude_degrees=LONGITUDE,
            elevation_m=ELEVATION_M,
        )

        datetimes = [
            START_TIME + timedelta(
                minutes=i * INTERVAL_MINUTES
            )
            for i in range(SAMPLE_COUNT)
        ]

        times = timescale.from_datetimes(
            datetimes
        )

        calculation_start = time.perf_counter()

        # 観測地点から見た月の視位置
        apparent = (
            observer.at(times)
            .observe(moon)
            .apparent()
        )

        altitude, azimuth, distance = (
            apparent.altaz()
        )

        altitudes = np.asarray(
            altitude.degrees
        )

        azimuths = np.asarray(
            azimuth.degrees
        )

        distances = np.asarray(
            distance.km
        )

        # 地心基準の月相角
        phase_angles = np.asarray(
            almanac.moon_phase(
                ephemeris,
                times,
            ).degrees
        )

        # 観測地点から見た照明率
        illuminated_fractions = np.asarray(
            apparent.fraction_illuminated(sun)
        )

        illumination_percentages = (
            illuminated_fractions * 100
        )

        # 視直径（度）
        angular_diameters = np.degrees(
            2 * np.arcsin(
                MOON_RADIUS_KM / distances
            )
        )

        calculation_elapsed = (
            time.perf_counter()
            - calculation_start
        )

        # 計算結果の検証
        arrays = {
            "altitude": altitudes,
            "azimuth": azimuths,
            "distance": distances,
            "phase": phase_angles,
            "illumination": illumination_percentages,
            "angular_diameter": angular_diameters,
        }

        for name, values in arrays.items():
            if values.shape != (SAMPLE_COUNT,):
                raise ValueError(
                    f"Invalid shape: {name}"
                )

            if not np.all(np.isfinite(values)):
                raise ValueError(
                    f"Invalid values: {name}"
                )

        if not np.all(
            (altitudes >= -90)
            & (altitudes <= 90)
        ):
            raise ValueError("Invalid altitude")

        if not np.all(
            (azimuths >= 0)
            & (azimuths < 360)
        ):
            raise ValueError("Invalid azimuth")

        if not np.all(
            distances > MOON_RADIUS_KM
        ):
            raise ValueError("Invalid distance")

        if not np.all(
            (phase_angles >= 0)
            & (phase_angles < 360)
        ):
            raise ValueError("Invalid moon phase")

        if not np.all(
            (illumination_percentages >= 0)
            & (illumination_percentages <= 100)
        ):
            raise ValueError("Invalid illumination")

        if not np.all(
            angular_diameters > 0
        ):
            raise ValueError(
                "Invalid angular diameter"
            )

        # CSV出力
        with OUTPUT_PATH.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            writer = csv.writer(file)

            writer.writerow([
                "datetime_jst",
                "azimuth_deg",
                "altitude_deg",
                "distance_km",
                "phase_angle_deg",
                "illumination_percent",
                "angular_diameter_deg",
            ])

            for i, dt in enumerate(datetimes):
                writer.writerow([
                    dt.isoformat(),
                    f"{azimuths[i]:.8f}",
                    f"{altitudes[i]:.8f}",
                    f"{distances[i]:.3f}",
                    f"{phase_angles[i]:.8f}",
                    f"{illumination_percentages[i]:.6f}",
                    f"{angular_diameters[i]:.8f}",
                ])

        print("=== Observation ===")
        print(f"Latitude: {LATITUDE}")
        print(f"Longitude: {LONGITUDE}")
        print(f"Elevation: {ELEVATION_M} m")
        print(f"Date: {START_TIME.date()}")
        print(f"Timezone: {TIMEZONE}")

        print()
        print("=== Lunar positions ===")

        for i in range(0, SAMPLE_COUNT, 6):
            print(
                f"{datetimes[i]:%H:%M} | "
                f"Az: {azimuths[i]:8.3f} deg | "
                f"Alt: {altitudes[i]:8.3f} deg | "
                f"Illumination: "
                f"{illumination_percentages[i]:6.2f}%"
            )

        max_index = int(
            np.argmax(altitudes)
        )

        print()
        print("=== Summary ===")
        print(f"Samples: {SAMPLE_COUNT}")

        print(
            "Maximum sampled altitude: "
            f"{altitudes[max_index]:.6f} deg"
        )

        print(
            "Maximum sampled altitude time: "
            f"{datetimes[max_index]:%H:%M:%S}"
        )

        print(
            "Distance range: "
            f"{distances.min():,.3f} - "
            f"{distances.max():,.3f} km"
        )

        print(
            "Moon phase range: "
            f"{phase_angles.min():.6f} - "
            f"{phase_angles.max():.6f} deg"
        )

        print(
            "Illumination range: "
            f"{illumination_percentages.min():.6f} - "
            f"{illumination_percentages.max():.6f}%"
        )

        print(
            "Angular diameter range: "
            f"{angular_diameters.min():.6f} - "
            f"{angular_diameters.max():.6f} deg"
        )

        print(
            "Samples above horizon: "
            f"{np.count_nonzero(altitudes > 0)}"
        )

        print(
            "Calculation time: "
            f"{calculation_elapsed * 1000:.3f} ms"
        )

        print(f"CSV saved: {OUTPUT_PATH}")

    finally:
        ephemeris.close()

    elapsed = time.perf_counter() - start

    print(f"Total elapsed: {elapsed:.3f} s")
    print("Lunar position calculation: SUCCESS")


if __name__ == "__main__":
    main()