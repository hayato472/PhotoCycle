"""Measure geoid process memory in isolated subprocesses."""

import argparse
import gc
import json
import subprocess
import sys
import threading
import time

from pathlib import Path

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from src.config.settings import get_settings
from src.model.vertical_datum import HeightReference
from src.repository.geoid_repository import GeoidRepository
from src.utils.vertical_datum import VerticalDatumConverter


MIB = 1024 ** 2

BATCH_SIZES = (
    1,
    100,
    1_000,
    10_000,
    100_000,
)

SAMPLE_INTERVAL = 0.002

REPEAT_COUNT = 100


def read_memory():

    result = {}

    with open("/proc/self/status") as file:

        for line in file:

            key, _, value = line.partition(":")

            if key in ("VmRSS", "VmHWM"):

                result[key] = (
                    int(value.split()[0]) / 1024
                )

    with open("/proc/self/smaps_rollup") as file:

        for line in file:

            key, _, value = line.partition(":")

            if key in (
                "Pss",
                "Private_Clean",
                "Private_Dirty",
                "Private_Hugetlb",
            ):

                result[key] = (
                    int(value.split()[0]) / 1024
                )

    return {
        "rss": result["VmRSS"],
        "hwm": result["VmHWM"],
        "pss": result["Pss"],
        "uss": (
            result.get("Private_Clean", 0)
            + result.get("Private_Dirty", 0)
            + result.get("Private_Hugetlb", 0)
        ),
    }


def read_rss():

    with open("/proc/self/status") as file:

        for line in file:

            if line.startswith("VmRSS:"):

                return (
                    int(line.split()[1]) / 1024
                )

    raise RuntimeError("VmRSS not found.")


class MemorySampler:

    def __init__(self):

        self.stop_event = threading.Event()
        self.ready_event = threading.Event()
        self.peak_rss = 0.0
        self.samples = 0

        self.thread = threading.Thread(
            target=self._sample,
            daemon=True,
        )

    def _sample(self):

        while not self.stop_event.is_set():

            self.peak_rss = max(
                self.peak_rss,
                read_rss(),
            )

            self.samples += 1
            self.ready_event.set()

            self.stop_event.wait(
                SAMPLE_INTERVAL
            )

    def __enter__(self):

        self.thread.start()
        self.ready_event.wait()

        return self

    def __exit__(self, *args):

        self.stop_event.set()
        self.thread.join()

        self.peak_rss = max(
            self.peak_rss,
            read_rss(),
        )


def create_repository():

    settings = get_settings()

    repository = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    repository.load()

    return repository


def build_inputs(size):

    rng = np.random.default_rng(42)

    return (
        rng.uniform(35.440, 35.470, size),
        rng.uniform(139.620, 139.660, size),
        rng.uniform(-10.0, 300.0, size),
    )


def measure_initialization():

    gc.collect()

    before = read_memory()

    start = time.perf_counter()

    with MemorySampler() as sampler:

        repository = create_repository()

    elapsed = time.perf_counter() - start

    after = read_memory()

    assert repository.is_loaded

    return {
        "operation": "initialization",
        "size": 0,
        "before": before,
        "after": after,
        "peak_rss": sampler.peak_rss,
        "samples": sampler.samples,
        "elapsed_s": elapsed,
        "array_mib": (
            repository.array_memory_bytes / MIB
        ),
    }


def measure_batch(operation, size):

    repository = create_repository()

    converter = VerticalDatumConverter(
        repository
    )

    latitudes, longitudes, heights = (
        build_inputs(size)
    )

    if operation == "repository":

        def execute():

            return repository.get_geoid_heights(
                latitudes,
                longitudes,
            )

    else:

        def execute():

            return converter.convert_many(
                latitudes,
                longitudes,
                heights,
                HeightReference.ORTHOMETRIC,
            )

    gc.collect()

    before = read_memory()

    start = time.perf_counter()

    with MemorySampler() as sampler:

        result = execute()

    elapsed = time.perf_counter() - start

    assert len(result) == size

    held = read_memory()

    del result

    gc.collect()

    after = read_memory()

    return {
        "operation": operation,
        "size": size,
        "before": before,
        "held": held,
        "after": after,
        "peak_rss": max(
            sampler.peak_rss,
            held["rss"],
        ),
        "samples": sampler.samples,
        "elapsed_s": elapsed,
    }


def measure_repeated(size):

    repository = create_repository()

    converter = VerticalDatumConverter(
        repository
    )

    latitudes, longitudes, heights = (
        build_inputs(size)
    )

    def execute():

        return converter.convert_many(
            latitudes,
            longitudes,
            heights,
            HeightReference.ORTHOMETRIC,
        )

    for _ in range(5):

        result = execute()

        del result

    gc.collect()

    before = read_memory()

    checkpoints = []

    start = time.perf_counter()

    with MemorySampler() as sampler:

        for index in range(REPEAT_COUNT):

            result = execute()

            assert len(result) == size

            del result

            if (index + 1) % 10 == 0:

                gc.collect()

                checkpoints.append({
                    "iteration": index + 1,
                    **read_memory(),
                })

    elapsed = time.perf_counter() - start

    gc.collect()

    after = read_memory()

    return {
        "operation": "repeated_converter",
        "size": size,
        "before": before,
        "after": after,
        "peak_rss": sampler.peak_rss,
        "samples": sampler.samples,
        "elapsed_s": elapsed,
        "checkpoints": checkpoints,
    }


def print_result(result):

    before = result["before"]
    after = result["after"]

    print()
    print("=" * 72)

    print(
        f"Operation: {result['operation']}"
    )

    print(f"Points: {result['size']:,}")

    print(
        f"Before RSS: {before['rss']:.3f} MiB"
    )

    print(
        f"Before USS: {before['uss']:.3f} MiB"
    )

    print(
        f"Before PSS: {before['pss']:.3f} MiB"
    )

    print(
        f"Before HWM: {before['hwm']:.3f} MiB"
    )

    print(
        f"Sampled peak RSS: "
        f"{result['peak_rss']:.3f} MiB"
    )

    print(
        f"Sampled RSS increase: "
        f"{result['peak_rss'] - before['rss']:.3f} MiB"
    )

    if "held" in result:

        held = result["held"]

        print(
            f"Result-held RSS: "
            f"{held['rss']:.3f} MiB"
        )

        print(
            f"Result-held USS: "
            f"{held['uss']:.3f} MiB"
        )

    print(
        f"After RSS: {after['rss']:.3f} MiB"
    )

    print(
        f"After USS: {after['uss']:.3f} MiB"
    )

    print(
        f"After PSS: {after['pss']:.3f} MiB"
    )

    print(
        f"After HWM: {after['hwm']:.3f} MiB"
    )

    print(
        f"Retained RSS increase: "
        f"{after['rss'] - before['rss']:.3f} MiB"
    )

    print(
        f"Retained USS increase: "
        f"{after['uss'] - before['uss']:.3f} MiB"
    )

    print(
        f"Samples: {result['samples']}"
    )

    print(
        f"Elapsed: {result['elapsed_s']:.6f} s"
    )

    if "array_mib" in result:

        print(
            f"Array memory: "
            f"{result['array_mib']:.6f} MiB"
        )

    if "checkpoints" in result:

        print()
        print("Repeated operation checkpoints")

        for checkpoint in result["checkpoints"]:

            print(
                f"Iteration "
                f"{checkpoint['iteration']:>3}: "
                f"RSS={checkpoint['rss']:.3f} MiB | "
                f"USS={checkpoint['uss']:.3f} MiB"
            )


def run_subprocess(operation, size):

    completed = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--operation",
            operation,
            "--size",
            str(size),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    return json.loads(completed.stdout)


def evaluate_targets(results):

    initialization = results[0]

    lookup = {
        (item["operation"], item["size"]): item
        for item in results
    }

    repository = lookup[
        ("repository", 100_000)
    ]

    converter = lookup[
        ("converter", 100_000)
    ]

    repeated = lookup[
        ("repeated_converter", 10_000)
    ]

    targets = (
        (
            "Repository arrays",
            initialization["array_mib"],
            16.0,
        ),
        (
            "Initialization RSS increase",
            initialization["after"]["rss"]
            - initialization["before"]["rss"],
            64.0,
        ),
        (
            "Repository 100k sampled peak increase",
            repository["peak_rss"]
            - repository["before"]["rss"],
            64.0,
        ),
        (
            "Converter 100k sampled peak increase",
            converter["peak_rss"]
            - converter["before"]["rss"],
            128.0,
        ),
        (
            "Repeated converter USS increase",
            repeated["after"]["uss"]
            - repeated["before"]["uss"],
            32.0,
        ),
    )

    print()
    print("=" * 72)
    print("Memory target evaluation")
    print("=" * 72)

    passed = 0

    for name, actual, target in targets:

        success = actual <= target

        passed += int(success)

        print(
            f"{name}: "
            f"{actual:.3f} / {target:.3f} MiB | "
            f"{'PASS' if success else 'MISS'}"
        )

    print()
    print(
        f"Targets passed: {passed}/{len(targets)}"
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--operation",
        choices=(
            "initialization",
            "repository",
            "converter",
            "repeated_converter",
        ),
    )

    parser.add_argument(
        "--size",
        type=int,
        default=10_000,
    )

    args = parser.parse_args()

    if args.operation:

        if args.operation == "initialization":

            result = measure_initialization()

        elif args.operation == "repeated_converter":

            result = measure_repeated(
                args.size
            )

        else:

            result = measure_batch(
                args.operation,
                args.size,
            )

        print(json.dumps(result))

        return

    start = time.perf_counter()

    print("Geoid memory benchmark")
    print(f"Python: {sys.version.split()[0]}")
    print(f"NumPy: {np.__version__}")

    print(
        f"RSS sampling interval: "
        f"{SAMPLE_INTERVAL * 1000:.1f} ms"
    )

    cases = [
        ("initialization", 0),
    ]

    for size in BATCH_SIZES:

        cases.extend([
            ("repository", size),
            ("converter", size),
        ])

    cases.append(
        ("repeated_converter", 10_000)
    )

    results = []

    for operation, size in cases:

        result = run_subprocess(
            operation,
            size,
        )

        results.append(result)

        print_result(result)

    evaluate_targets(results)

    print()
    print("=" * 72)
    print("Memory benchmark completed")
    print("=" * 72)

    print(f"Cases: {len(results)}")

    print(
        f"Total elapsed: "
        f"{time.perf_counter() - start:.6f} s"
    )

    print("Memory measurement: COMPLETED")


if __name__ == "__main__":

    main()