
import gc
import json
import sys
import time
import threading
from pathlib import Path
from datetime import datetime, timedelta, timezone


ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT_DIR / "backend"))

OUTPUT_PATH = (
    ROOT_DIR
    / "data"
    / "cache"
    / "astronomy"
    / "memory_benchmark.json"
)

SAMPLE_INTERVAL = 0.01


def read_proc_file(path):

    values = {}

    with open(path, encoding="utf-8") as file:

        for line in file:

            key, separator, value = line.partition(":")

            if not separator:
                continue

            parts = value.strip().split()

            if len(parts) >= 2 and parts[1] == "kB":
                values[key] = int(parts[0])

    return values


def memory_snapshot():

    status = read_proc_file("/proc/self/status")

    smaps = read_proc_file(
        "/proc/self/smaps_rollup"
    )

    return {
        "rss_mib": status["VmRSS"] / 1024,
        "peak_rss_mib": status["VmHWM"] / 1024,
        "pss_mib": smaps["Pss"] / 1024,
        "uss_mib": (
            smaps["Private_Clean"]
            + smaps["Private_Dirty"]
        ) / 1024,
        "virtual_mib": status["VmSize"] / 1024,
        "swap_mib": status["VmSwap"] / 1024,
    }


class MemorySampler:

    def __init__(self):

        self.stop_event = threading.Event()
        self.peak_rss_mib = 0.0
        self.thread = None

    def sample(self):

        status = read_proc_file(
            "/proc/self/status"
        )

        rss = status["VmRSS"] / 1024

        self.peak_rss_mib = max(
            self.peak_rss_mib,
            rss,
        )

    def run(self):

        while not self.stop_event.is_set():

            self.sample()

            self.stop_event.wait(
                SAMPLE_INTERVAL
            )

    def start(self):

        self.sample()

        self.thread = threading.Thread(
            target=self.run,
            daemon=True,
        )

        self.thread.start()

    def stop(self):

        self.stop_event.set()
        self.thread.join()
        self.sample()


def print_snapshot(name, snapshot):

    print(
        f"{name:<28} "
        f"RSS={snapshot['rss_mib']:>8.2f} MiB "
        f"PSS={snapshot['pss_mib']:>8.2f} MiB "
        f"USS={snapshot['uss_mib']:>8.2f} MiB "
        f"HWM={snapshot['peak_rss_mib']:>8.2f} MiB",
        flush=True,
    )


def measure(name, function):

    gc.collect()

    before = memory_snapshot()

    sampler = MemorySampler()
    sampler.start()

    started = time.perf_counter()

    try:

        result = function()

    finally:

        elapsed = time.perf_counter() - started
        sampler.stop()

    after = memory_snapshot()

    del result

    gc.collect()

    released = memory_snapshot()

    sampled_peak = max(
        sampler.peak_rss_mib,
        before["rss_mib"],
        after["rss_mib"],
    )

    record = {
        "name": name,
        "elapsed_seconds": elapsed,
        "before": before,
        "after": after,
        "after_release": released,
        "sampled_peak_rss_mib": sampled_peak,
        "sampled_peak_increase_mib": (
            sampled_peak - before["rss_mib"]
        ),
        "retained_rss_change_mib": (
            released["rss_mib"]
            - before["rss_mib"]
        ),
    }

    print(
        f"\n{name}",
        flush=True,
    )

    print(
        f"  Elapsed: {elapsed:.6f}s"
    )

    print(
        f"  Before RSS: "
        f"{before['rss_mib']:.2f} MiB"
    )

    print(
        f"  Sampled peak RSS: "
        f"{sampled_peak:.2f} MiB"
    )

    print(
        f"  After RSS: "
        f"{after['rss_mib']:.2f} MiB"
    )

    print(
        f"  After release RSS: "
        f"{released['rss_mib']:.2f} MiB"
    )

    print(
        f"  Retained RSS change: "
        f"{record['retained_rss_change_mib']:+.2f} MiB"
    )

    return record


def main():

    snapshots = []
    operations = []

    def capture(name):

        snapshot = memory_snapshot()

        snapshots.append({
            "name": name,
            **snapshot,
        })

        print_snapshot(name, snapshot)

    print("=" * 80)
    print("PHOTOCYCLE ASTRONOMY MEMORY BENCHMARK")
    print("=" * 80)

    capture("Python startup")

    from src.config.settings import get_settings
    from src.model.astronomy import (
        CelestialBody,
        Observer,
    )
    from src.repository.ephemeris_repository import (
        EphemerisRepository,
    )
    from src.service.astronomy_service import (
        AstronomyService,
    )

    capture("After imports")

    settings = get_settings()

    repository = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    capture("Repository created")

    try:

        repository.load()

        capture("DE440s loaded")

        service = AstronomyService(repository)

        capture("Service created")

        observer = Observer(
            latitude=35.4549,
            longitude=139.6314,
            ellipsoid_height_m=10.0,
        )

        jst = timezone(
            timedelta(hours=9)
        )

        start = datetime(
            2027, 1, 1,
            tzinfo=jst,
        )

        end = start + timedelta(days=30)

        service.get_position(
            CelestialBody.SUN,
            observer,
            start,
        )

        service.get_position(
            CelestialBody.MOON,
            observer,
            start,
        )

        gc.collect()

        capture("After first calculations")

        print("\n" + "=" * 80)
        print("OPERATION MEMORY MEASUREMENTS")
        print("=" * 80)

        for count in [1000, 10000]:

            for body in [
                CelestialBody.SUN,
                CelestialBody.MOON,
            ]:

                def calculate_batch():

                    datetimes = [
                        start + timedelta(minutes=i)
                        for i in range(count)
                    ]

                    return service.get_positions(
                        body,
                        observer,
                        datetimes,
                    )

                operations.append(
                    measure(
                        f"{body.value}_batch_{count}",
                        calculate_batch,
                    )
                )

        for body in [
            CelestialBody.SUN,
            CelestialBody.MOON,
        ]:

            operations.append(
                measure(
                    f"{body.value}_events_30d",
                    lambda: service.get_events(
                        body,
                        observer,
                        start,
                        end,
                    ),
                )
            )

        operations.append(
            measure(
                "time_windows_30d",
                lambda: service.get_time_windows(
                    observer,
                    start,
                    end,
                ),
            )
        )

        operations.append(
            measure(
                "daily_summary",
                lambda: service.get_daily_summary(
                    observer,
                    start.date(),
                    "Asia/Tokyo",
                ),
            )
        )

        gc.collect()

        capture("After all operations")

        del service

    finally:

        repository.close()

        gc.collect()

        capture("Repository closed")

    final_snapshot = memory_snapshot()

    report = {
        "status": "success",
        "measured_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "sample_interval_seconds": SAMPLE_INTERVAL,
        "snapshots": snapshots,
        "operations": operations,
        "final_snapshot": final_snapshot,
        "repository_closed": not repository.is_loaded,
    }

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = OUTPUT_PATH.with_suffix(
        ".json.tmp"
    )

    temporary_path.write_text(
        json.dumps(
            report,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    temporary_path.replace(OUTPUT_PATH)

    print("\n" + "=" * 80)
    print("FINAL SUMMARY")
    print("=" * 80)

    print(
        f"Startup RSS: "
        f"{snapshots[0]['rss_mib']:.2f} MiB"
    )

    print(
        f"Ready RSS: "
        f"{snapshots[5]['rss_mib']:.2f} MiB"
    )

    print(
        f"Process peak RSS: "
        f"{final_snapshot['peak_rss_mib']:.2f} MiB"
    )

    print(
        f"Final RSS: "
        f"{final_snapshot['rss_mib']:.2f} MiB"
    )

    print("Measured operations:", len(operations))

    print(
        "Repository closed:",
        not repository.is_loaded,
    )

    print("Report saved:", OUTPUT_PATH)
    print("Benchmark completed: PASS")

    return 0


if __name__ == "__main__":

    sys.exit(main())
