"""Summarize verified Phase D framing benchmarks."""

from pathlib import Path
from collections import defaultdict
import statistics
import re

from framing_validation_store import (
    read_json,
    hash_json,
    atomic_write_json,
)

ROOT = Path(__file__).resolve().parents[2]

REPORT_DIR = (
    ROOT
    / "data/visualization/framing_optimization"
    / "benchmark/phase_d_v1"
)

VERSIONS = ("A", "B", "C")
ROUNDS = (1, 2, 3)

CASE_PATTERN = re.compile(
    r"^(?P<landmark>.+)"
    r"_d(?P<distance>[0-9.]+)"
    r"_a(?P<azimuth>[0-9.]+)"
    r"_(?P<placement>center|top|bottom|left|right|upper_right)"
    r"_diam(?P<diameter>[0-9.]+)$"
)


def describe_case(case_id):

    match = CASE_PATTERN.fullmatch(case_id)

    if match is None:
        raise ValueError(f"Invalid case ID: {case_id}")

    result = match.groupdict()

    result["distance"] = float(result["distance"])
    result["azimuth"] = float(result["azimuth"])
    result["diameter"] = float(result["diameter"])

    return result


def describe_times(values):

    values = list(values)

    mean = statistics.mean(values)
    deviation = statistics.pstdev(values)

    return {
        "values_ms": values,
        "mean_ms": mean,
        "median_ms": statistics.median(values),
        "min_ms": min(values),
        "max_ms": max(values),
        "population_stddev_ms": deviation,
        "coefficient_of_variation_percent":
            100.0 * deviation / mean,
    }


def compare_times(a, b, c):

    return {
        "A_ms": a,
        "B_ms": b,
        "C_ms": c,
        "A_to_B_speedup": a / b,
        "B_to_C_speedup": b / c,
        "A_to_C_speedup": a / c,
        "A_to_B_reduction_percent":
            100.0 * (1.0 - b / a),
        "B_to_C_reduction_percent":
            100.0 * (1.0 - c / b),
        "A_to_C_reduction_percent":
            100.0 * (1.0 - c / a),
    }


def get_elapsed(record):

    value = float(record["elapsed_ms"])

    if not 0.0 < value < float("inf"):
        raise ValueError("Invalid elapsed time")

    return value


def main():

    reports = {
        (version, round_number): read_json(
            REPORT_DIR
            / f"full_{version}_round{round_number}.json"
        )
        for version in VERSIONS
        for round_number in ROUNDS
    }

    reference = reports[("A", 1)]

    reference_records = {
        record["case_id"]: record
        for record in reference["records"]
    }

    assert len(reference_records) == 132

    records_by_run = {}

    for key, report in reports.items():

        summary = report["summary"]

        assert summary["passed"] is True
        assert summary["count"] == 132
        assert summary["runtime_warning_count"] == 0

        for field in (
            "environment",
            "source_hashes",
            "mesh_hashes",
            "optimizer_hashes",
        ):
            assert report[field] == reference[field]

        records = {
            record["case_id"]: record
            for record in report["records"]
        }

        assert len(report["records"]) == 132
        assert records.keys() == reference_records.keys()

        hashes = {}

        for case_id, record in records.items():

            expected = reference_records[case_id]

            assert record["result"] == expected["result"]

            assert (
                record["evaluations"]
                == expected["evaluations"]
            )

            assert (
                hash_json(record["result"])
                == record["result_hash"]
            )

            hashes[case_id] = record["result_hash"]

        assert (
            hash_json(hashes)
            == summary["result_digest"]
            == reference["summary"]["result_digest"]
        )

        records_by_run[key] = records

    descriptions = {
        case_id: describe_case(case_id)
        for case_id in reference_records
    }

    def summarize_group(case_ids):

        case_ids = tuple(case_ids)

        timings = {}

        for version in VERSIONS:

            totals = [
                sum(
                    get_elapsed(
                        records_by_run[
                            (version, round_number)
                        ][case_id]
                    )
                    for case_id in case_ids
                )
                for round_number in ROUNDS
            ]

            timings[version] = describe_times(totals)

        comparison = compare_times(
            *[
                timings[version]["median_ms"]
                for version in VERSIONS
            ]
        )

        return {
            "case_count": len(case_ids),
            "timings": timings,
            "comparison": comparison,
        }

    overall = summarize_group(reference_records)

    groups = {}

    for field in (
        "landmark",
        "distance",
        "placement",
        "azimuth",
        "diameter",
    ):

        grouped = defaultdict(list)

        for case_id, description in descriptions.items():

            grouped[description[field]].append(case_id)

        groups[field] = {
            str(value): summarize_group(case_ids)
            for value, case_ids in sorted(grouped.items())
        }

    without_cosmo = summarize_group(
        case_id
        for case_id, description in descriptions.items()
        if description["landmark"] != "cosmo_clock_21"
    )

    latency_fields = (
        "mean_elapsed_ms",
        "median_elapsed_ms",
        "p95_elapsed_ms",
        "p99_elapsed_ms",
        "throughput_per_second",
        "peak_rss_mib",
    )

    metrics = {}

    for version in VERSIONS:

        summaries = [
            reports[(version, round_number)]["summary"]
            for round_number in ROUNDS
        ]

        metrics[version] = {
            field: statistics.median(
                summary[field]
                for summary in summaries
            )
            for field in latency_fields
        }

        metrics[version]["worst_elapsed_ms"] = max(
            summary["max_elapsed_ms"]
            for summary in summaries
        )

        metrics[version]["max_peak_rss_mib"] = max(
            summary["peak_rss_mib"]
            for summary in summaries
        )

        metrics[version]["objective_evaluations"] = (
            summaries[0]["total_evaluations"]
        )

        metrics[version]["amortized_evaluation_us"] = (
            1000.0
            * overall["timings"][version]["median_ms"]
            / summaries[0]["total_evaluations"]
        )

    output = {
        "schema_version": 1,
        "passed": True,
        "report_count": len(reports),
        "case_count": len(reference_records),
        "measured_optimizations": 1188,
        "warmups": 99,
        "exact_case_comparisons": 1056,
        "baseline_fields_compared": 28512,
        "result_digest":
            reference["summary"]["result_digest"],
        "aggregation":
            "median_of_per_round_group_totals",
        "overall": overall,
        "metrics": metrics,
        "groups": groups,
        "without_cosmo_clock_21": without_cosmo,
        "environment": reference["environment"],
        "source_hashes": reference["source_hashes"],
        "mesh_hashes": reference["mesh_hashes"],
        "optimizer_hashes": reference["optimizer_hashes"],
        "input_report_hashes": {
            f"{version}_round{round_number}":
                hash_json(report)
            for (version, round_number), report
            in reports.items()
        },
        "global_optimum_verified": False,
        "api_end_to_end_measured": False,
    }

    print("=== Overall performance ===")

    for key, value in overall["comparison"].items():
        print(f"{key}: {value}")

    print()
    print("=== Measurement stability ===")

    for version, timing in overall["timings"].items():

        print(
            f"{version}: "
            f"median={timing['median_ms']:.3f}ms "
            f"stddev={timing['population_stddev_ms']:.3f}ms "
            f"CV={timing['coefficient_of_variation_percent']:.4f}%"
        )

    for field, group in groups.items():

        print()
        print(f"=== Performance by {field} ===")

        for value, result in group.items():

            comparison = result["comparison"]

            print(
                f"{value}: "
                f"cases={result['case_count']} "
                f"A={comparison['A_ms']:.3f}ms "
                f"B={comparison['B_ms']:.3f}ms "
                f"C={comparison['C_ms']:.3f}ms "
                f"A/B={comparison['A_to_B_speedup']:.4f}x "
                f"B/C={comparison['B_to_C_speedup']:.4f}x "
                f"A/C={comparison['A_to_C_speedup']:.4f}x"
            )

    print()
    print("=== Without Cosmo Clock 21 ===")

    for key, value in without_cosmo["comparison"].items():
        print(f"{key}: {value}")

    print()
    print("=== Latency and memory ===")

    for version, values in metrics.items():

        print(f"\nVersion {version}")

        for key, value in values.items():
            print(f"{key}: {value}")

    output_path = REPORT_DIR / "aggregate_summary.json"

    if output_path.exists():

        assert read_json(output_path) == output

        print("Existing aggregate verified")

    else:

        atomic_write_json(output_path, output)

        assert read_json(output_path) == output

    print()
    print("Output:", output_path)
    print("PASS: Phase D aggregate benchmark verified")


if __name__ == "__main__":
    main()
