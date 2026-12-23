import csv
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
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

OUTPUT_DIR = (
    ROOT_DIR
    / "data"
    / "visualization"
    / "astronomy"
)

OUTPUT_PATH = OUTPUT_DIR / "sun_positions.csv"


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
        sun = ephemeris["sun"]

        observer = earth + wgs84.latlon(
            latitude_degrees=LATITUDE,
            longitude_degrees=LONGITUDE,
            elevation_m=ELEVATION_M,
        )

        # JSTの観測日時を生成
        datetimes = [
            START_TIME + timedelta(
                minutes=i * INTERVAL_MINUTES
            )
            for i in range(SAMPLE_COUNT)
        ]

        # Skyfieldの時刻配列に変換
        times = timescale.from_datetimes(
            datetimes
        )

        # 太陽の視位置を一括計算
        calculation_start = time.perf_counter()

        apparent = (
            observer.at(times)
            .observe(sun)
            .apparent()
        )

        # 大気差補正なし
        altitude, azimuth, distance = (
            apparent.altaz()
        )

        calculation_elapsed = (
            time.perf_counter()
            - calculation_start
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

        # 計算結果の検証
        if not np.all(np.isfinite(altitudes)):
            raise ValueError("Invalid altitudes")

        if not np.all(np.isfinite(azimuths)):
            raise ValueError("Invalid azimuths")

        if not np.all(np.isfinite(distances)):
            raise ValueError("Invalid distances")

        if not np.all(
            (altitudes >= -90)
            & (altitudes <= 90)
        ):
            raise ValueError("Altitude out of range")

        if not np.all(
            (azimuths >= 0)
            & (azimuths < 360)
        ):
            raise ValueError("Azimuth out of range")

        if not np.all(distances > 0):
            raise ValueError("Invalid distance")

        # CSVへ保存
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
            ])

            for i, dt in enumerate(datetimes):
                writer.writerow([
                    dt.isoformat(),
                    f"{azimuths[i]:.8f}",
                    f"{altitudes[i]:.8f}",
                    f"{distances[i]:.3f}",
                ])

        print("=== Observation ===")
        print(f"Latitude: {LATITUDE}")
        print(f"Longitude: {LONGITUDE}")
        print(f"Elevation: {ELEVATION_M} m")
        print(f"Date: {START_TIME.date()}")
        print(f"Timezone: {TIMEZONE}")

        print()
        print("=== Solar positions ===")

        # 1時間ごとの結果を表示
        for i in range(0, SAMPLE_COUNT, 6):
            print(
                f"{datetimes[i]:%H:%M} | "
                f"Azimuth: {azimuths[i]:8.3f} deg | "
                f"Altitude: {altitudes[i]:8.3f} deg"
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
    print("Solar position calculation: SUCCESS")


if __name__ == "__main__":
    main()