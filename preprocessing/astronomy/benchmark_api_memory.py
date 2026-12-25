
import argparse
import json
import os
import threading
import time

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx


ROOT_DIR = Path(__file__).resolve().parents[2]

BASE_URL = "http://127.0.0.1:8000"

OUTPUT_PATH = (
    ROOT_DIR
    / "data/cache/astronomy/api_memory_benchmark.json"
)

JST = timezone(timedelta(hours=9))

START = datetime(2027, 1, 1, tzinfo=JST)

OBSERVER = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "ellipsoid_height_m": 10.0,
}

SAMPLE_INTERVAL = 0.02

CONCURRENCY_LEVELS = [1, 4, 8]

WARMUP_ROUNDS = 2
MEASURED_ROUNDS = 5

TIMEOUT = 120.0


def read_proc_file(path):

    result = {}

    with open(path, encoding="utf-8") as file:

        for line in file:

            if ":" not in line:
                continue

            key, value = line.split(":", 1)
            parts = value.strip().split()

            if len(parts) == 2 and parts[1] == "kB":
                result[key] = int(parts[0]) / 1024

    return result


def memory_snapshot(pid):

    status = read_proc_file(
        f"/proc/{pid}/status"
    )

    smaps = read_proc_file(
        f"/proc/{pid}/smaps_rollup"
    )

    return {
        "rss_mib": status["VmRSS"],
        "hwm_mib": status["VmHWM"],
        "pss_mib": smaps["Pss"],
        "uss_mib": (
            smaps.get("Private_Clean", 0)
            + smaps.get("Private_Dirty", 0)
            + smaps.get("Private_Hugetlb", 0)
        ),
        "swap_mib": status.get("VmSwap", 0),
    }


def print_snapshot(label, snapshot):

    print(
        f"{label:<24}"
        f" RSS={snapshot['rss_mib']:8.2f} MiB"
        f" PSS={snapshot['pss_mib']:8.2f} MiB"
        f" USS={snapshot['uss_mib']:8.2f} MiB"
        f" HWM={snapshot['hwm_mib']:8.2f} MiB",
        flush=True,
    )


class MemoryMonitor:

    def __init__(self, pid):

        self.pid = pid
        self.peak_rss = 0.0
        self.samples = 0
        self.error = None

        self.stop_event = threading.Event()

        self.thread = threading.Thread(
            target=self._run,
            daemon=True,
        )

    def _run(self):

        try:

            while not self.stop_event.is_set():

                status = read_proc_file(
                    f"/proc/{self.pid}/status"
                )

                self.peak_rss = max(
                    self.peak_rss,
                    status["VmRSS"],
                )

                self.samples += 1

                self.stop_event.wait(
                    SAMPLE_INTERVAL
                )

        except Exception as exc:

            self.error = repr(exc)

    def start(self):

        self.thread.start()

    def stop(self):

        self.stop_event.set()
        self.thread.join()

        if self.error is not None:
            raise RuntimeError(self.error)


def build_tasks():

    datetimes = [
        (
            START + timedelta(minutes=i)
        ).isoformat()
        for i in range(1000)
    ]

    period_1d = {
        "observer": OBSERVER,
        "start": START.isoformat(),
        "end": (
            START + timedelta(days=1)
        ).isoformat(),
    }

    period_30d = {
        "observer": OBSERVER,
        "start": START.isoformat(),
        "end": (
            START + timedelta(days=30)
        ).isoformat(),
    }

    visibility_observation = {
        "latitude": 35.4549,
        "longitude": 139.6314,
        "elevation": 10.0,
        "azimuth": 90.0,
        "altitude": 0.0,
    }

    tasks = [
        (
            "health",
            "GET",
            "/api/health",
            None,
        ),
        (
            "sun_position",
            "POST",
            "/api/astronomy/position",
            {
                "body": "sun",
                "observer": OBSERVER,
                "datetime_value": START.isoformat(),
            },
        ),
        (
            "moon_position",
            "POST",
            "/api/astronomy/position",
            {
                "body": "moon",
                "observer": OBSERVER,
                "datetime_value": START.isoformat(),
            },
        ),
        (
            "sun_batch_1000",
            "POST",
            "/api/astronomy/positions",
            {
                "body": "sun",
                "observer": OBSERVER,
                "datetimes": datetimes,
            },
        ),
        (
            "moon_batch_1000",
            "POST",
            "/api/astronomy/positions",
            {
                "body": "moon",
                "observer": OBSERVER,
                "datetimes": datetimes,
            },
        ),
        (
            "time_windows_1d",
            "POST",
            "/api/astronomy/time-windows",
            period_1d,
        ),
        (
            "daily_summary",
            "POST",
            "/api/astronomy/daily-summary",
            {
                "observer": OBSERVER,
                "local_date": "2027-01-01",
                "timezone_name": "Asia/Tokyo",
            },
        ),
        (
            "visibility_check",
            "POST",
            "/api/visibility/check",
            visibility_observation,
        ),
        (
            "time_windows_30d",
            "POST",
            "/api/astronomy/time-windows",
            period_30d,
        ),
    ]

    return tasks


def execute_task(client, task):

    name, method, path, payload = task

    started = time.perf_counter()

    response = client.request(
        method,
        path,
        json=payload,
    )

    elapsed = time.perf_counter() - started

    if response.status_code != 200:

        raise RuntimeError(
            f"{name}: HTTP {response.status_code}: "
            f"{response.text[:500]}"
        )

    return {
        "name": name,
        "status_code": response.status_code,
        "elapsed_ms": elapsed * 1000,
        "response_bytes": len(response.content),
    }


def run_round(client, tasks, concurrency, pid):

    before = memory_snapshot(pid)

    monitor = MemoryMonitor(pid)

    started = time.perf_counter()

    monitor.start()

    try:

        with ThreadPoolExecutor(
            max_workers=concurrency
        ) as executor:

            results = list(
                executor.map(
                    lambda task: execute_task(
                        client,
                        task,
                    ),
                    tasks,
                )
            )

    finally:

        monitor.stop()

    elapsed = time.perf_counter() - started

    after = memory_snapshot(pid)

    time.sleep(1.0)

    settled = memory_snapshot(pid)

    return {
        "concurrency": concurrency,
        "requests": len(results),
        "elapsed_seconds": elapsed,
        "sampled_peak_rss_mib": monitor.peak_rss,
        "samples": monitor.samples,
        "before": before,
        "after": after,
        "settled": settled,
        "retained_rss_change_mib": (
            settled["rss_mib"]
            - before["rss_mib"]
        ),
        "results": results,
    }


def verify_server(client, pid):

    os.kill(pid, 0)

    cmdline = Path(
        f"/proc/{pid}/cmdline"
    ).read_bytes()

    if b"uvicorn" not in cmdline:

        raise RuntimeError(
            "Specified PID is not a Uvicorn process."
        )

    for path in [
        "/api/astronomy/status",
        "/api/visibility/status",
    ]:

        response = client.get(path)

        response.raise_for_status()

        if response.json().get("ready") is not True:

            raise RuntimeError(
                f"Engine not ready: {path}"
            )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--pid",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    pid = args.pid

    if pid <= 0:
        raise ValueError("PID must be positive.")

    print("=" * 80)
    print("PHOTOCYCLE API MEMORY BENCHMARK")
    print("=" * 80)

    print(f"Server PID: {pid}")
    print(f"Concurrency: {CONCURRENCY_LEVELS}")
    print(f"Warmup rounds: {WARMUP_ROUNDS}")
    print(f"Measured rounds: {MEASURED_ROUNDS}")

    tasks = build_tasks()

    # Repeat the mixed workload, including two
    # long-period searches in each round.
    workload = tasks * 2

    print(f"Requests per round: {len(workload)}")

    records = []

    with httpx.Client(
        base_url=BASE_URL,
        timeout=TIMEOUT,
        trust_env=False,
        limits=httpx.Limits(
            max_connections=8,
            max_keepalive_connections=8,
        ),
    ) as client:

        verify_server(client, pid)

        initial = memory_snapshot(pid)

        print_snapshot("Initial", initial)

        print("\nWarmup")

        for index in range(WARMUP_ROUNDS):

            record = run_round(
                client,
                workload,
                1,
                pid,
            )

            print_snapshot(
                f"Warmup {index + 1}",
                record["settled"],
            )

        warmed = memory_snapshot(pid)

        print_snapshot("After warmup", warmed)

        for concurrency in CONCURRENCY_LEVELS:

            print("\n" + "=" * 80)
            print(f"CONCURRENCY {concurrency}")
            print("=" * 80)

            for index in range(MEASURED_ROUNDS):

                record = run_round(
                    client,
                    workload,
                    concurrency,
                    pid,
                )

                record["round"] = index + 1

                records.append(record)

                print(
                    f"Round {index + 1}: "
                    f"requests={record['requests']} "
                    f"elapsed="
                    f"{record['elapsed_seconds']:.2f}s "
                    f"peak="
                    f"{record['sampled_peak_rss_mib']:.2f} MiB "
                    f"retained="
                    f"{record['retained_rss_change_mib']:+.2f} MiB",
                    flush=True,
                )

                print_snapshot(
                    "Settled",
                    record["settled"],
                )

        time.sleep(10)

        verify_server(client, pid)

        final = memory_snapshot(pid)

    summary = []

    for concurrency in CONCURRENCY_LEVELS:

        group = [
            record
            for record in records
            if record["concurrency"] == concurrency
        ]

        summary.append({
            "concurrency": concurrency,
            "requests": sum(
                record["requests"]
                for record in group
            ),
            "peak_rss_mib": max(
                record["sampled_peak_rss_mib"]
                for record in group
            ),
            "first_rss_mib": (
                group[0]["before"]["rss_mib"]
            ),
            "last_rss_mib": (
                group[-1]["settled"]["rss_mib"]
            ),
            "rss_growth_mib": (
                group[-1]["settled"]["rss_mib"]
                - group[0]["before"]["rss_mib"]
            ),
        })

    report = {
        "status": "completed",
        "server_pid": pid,
        "measured_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "sample_interval_seconds": SAMPLE_INTERVAL,
        "initial": initial,
        "after_warmup": warmed,
        "final": final,
        "measured_requests": sum(
            record["requests"]
            for record in records
        ),
        "warmup_requests": (
            WARMUP_ROUNDS * len(workload)
        ),
        "summary": summary,
        "rounds": records,
    }

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary = OUTPUT_PATH.with_suffix(
        ".json.tmp"
    )

    temporary.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    temporary.replace(OUTPUT_PATH)

    print("\n" + "=" * 80)
    print("FINAL SUMMARY")
    print("=" * 80)

    print_snapshot("Initial", initial)
    print_snapshot("After warmup", warmed)
    print_snapshot("Final", final)

    for item in summary:

        print(
            f"Concurrency {item['concurrency']}: "
            f"requests={item['requests']} "
            f"peak={item['peak_rss_mib']:.2f} MiB "
            f"growth={item['rss_growth_mib']:+.2f} MiB"
        )

    print(
        "Measured requests:",
        report["measured_requests"],
    )

    print(
        "Warmup requests:",
        report["warmup_requests"],
    )

    print(
        "RSS growth after warmup: "
        f"{final['rss_mib'] - warmed['rss_mib']:+.2f} MiB"
    )

    print(
        "PSS growth after warmup: "
        f"{final['pss_mib'] - warmed['pss_mib']:+.2f} MiB"
    )

    print(
        "USS growth after warmup: "
        f"{final['uss_mib'] - warmed['uss_mib']:+.2f} MiB"
    )

    print("Unexpected HTTP errors: 0")
    print(f"Report saved: {OUTPUT_PATH}")
    print("Benchmark completed: PASS")


if __name__ == "__main__":
    main()
