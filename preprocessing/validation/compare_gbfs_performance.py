"""Compare baseline and optimized GBFS client results."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = ROOT / "data/cache/bikeshare/performance"


def load(label):

    return json.loads(
        (DIRECTORY / f"{label}.json")
        .read_text(encoding="utf-8")
    )


def main():

    baseline = load("baseline")
    optimized = load("optimized")

    assert baseline["all_checks_passed"]
    assert optimized["all_checks_passed"]

    baseline_reports = {
        (item["provider"], item["feed"]): item
        for item in baseline["reports"]
    }

    optimized_reports = {
        (item["provider"], item["feed"]): item
        for item in optimized["reports"]
    }

    assert baseline_reports.keys() == optimized_reports.keys()

    comparisons = []

    for key, before in baseline_reports.items():

        after = optimized_reports[key]

        assert before["station_count"] == after["station_count"]
        assert before["file_size_bytes"] == after["file_size_bytes"]
        assert before["repeat"] == after["repeat"]
        assert before["warmup"] == after["warmup"]

        assert before["output_sha256"] == after["output_sha256"], (
            f"Output mismatch: {key}"
        )

        before_ms = before["total"]["median_ms"]
        after_ms = after["total"]["median_ms"]

        before_norm = before["normalization"]["median_ms"]
        after_norm = after["normalization"]["median_ms"]

        report = {
            "provider": key[0],
            "feed": key[1],
            "baseline_ms": before_ms,
            "optimized_ms": after_ms,
            "speedup": before_ms / after_ms,
            "reduction_percent": (
                (before_ms - after_ms) / before_ms * 100
            ),
            "baseline_normalization_ms": before_norm,
            "optimized_normalization_ms": after_norm,
            "normalization_speedup": before_norm / after_norm,
            "output_identical": True,
        }

        comparisons.append(report)

        print(f"\n=== {key[0]} / {key[1]} ===")

        print(f"Baseline:      {before_ms:.3f} ms")
        print(f"Optimized:     {after_ms:.3f} ms")
        print(f"Speedup:       {report['speedup']:.3f}x")
        print(
            f"Reduction:     "
            f"{report['reduction_percent']:.2f}%"
        )

        print(
            f"Normalization: "
            f"{before_norm:.3f} -> {after_norm:.3f} ms"
        )

        print("Output SHA256: IDENTICAL")

    before_total = sum(
        item["baseline_ms"] for item in comparisons
    )

    after_total = sum(
        item["optimized_ms"] for item in comparisons
    )

    summary = {
        "comparisons": comparisons,
        "baseline_total_ms": before_total,
        "optimized_total_ms": after_total,
        "total_speedup": before_total / after_total,
        "total_reduction_percent": (
            (before_total - after_total) / before_total * 100
        ),
        "all_outputs_identical": True,
    }

    output = DIRECTORY / "comparison.json"

    output.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n=== SUMMARY ===")
    print(f"Baseline:  {before_total:.3f} ms")
    print(f"Optimized: {after_total:.3f} ms")
    print(f"Speedup:   {summary['total_speedup']:.3f}x")
    print(
        f"Reduction: "
        f"{summary['total_reduction_percent']:.2f}%"
    )
    print("All outputs identical: True")
    print("Saved:", output)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
