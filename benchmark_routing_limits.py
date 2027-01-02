"""Compare CSR thresholds against a saved compare_routing baseline."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import compare_routing as comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="before.json with signatures")
    parser.add_argument("limits", nargs="*", type=int, default=[128, 0, 32, 64, 256])
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__ or min(args.limits) < 0:
        parser.error("Enable assertions and use nonnegative thresholds")
    if args.worker:
        sys.path.insert(0, str(comparison.ROOT / "backend"))
        from src.algorithm.routing import road_network
        road_network.LOCAL_SEARCH_LIMIT = args.limits[0]
        comparison.worker("after", args.worker)
        return

    baseline = json.loads(args.baseline.read_text())
    parent = comparison.PERF
    parent.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="thresholds-", dir=parent))
    print(folder, flush=True)
    for index, limit in enumerate(args.limits):
        dest = folder / f"{index:02d}-{limit}"
        dest.mkdir()
        with (dest / "run.log").open("w") as log:
            subprocess.run([sys.executable, __file__, str(args.baseline), str(limit),
                            "--worker", str(dest)], stdout=log, stderr=subprocess.STDOUT,
                           check=True)
        report = comparison.compare(baseline, json.loads((dest / "after.json").read_text()))
        report["threshold"] = limit
        (dest / "comparison.json").write_text(json.dumps(report, indent=2))
        if not report["equivalent"]:
            raise SystemExit(f"Route mismatch: {dest}")
        data = report["after"]
        print(limit, "matched", *(round(data[k], 2) for k in
              ("mean_ms", "p95_ms", "cold_ms", "peak_rss_mib")),
              data["calls"]["_csr_route"], flush=True)


if __name__ == "__main__":
    main()
