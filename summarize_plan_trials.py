"""Produce Markdown tables from local, private plan benchmark JSONL files."""
from collections import defaultdict
import json
from math import ceil
from pathlib import Path
from statistics import mean, median
import sys

from benchmark_plan_grid import metrics


def table(columns, rows):
    print("| " + " | ".join(columns) + " |")
    print("|" + "---|" * len(columns))
    for row in rows:
        print("| " + " | ".join("–" if v is None else f"{v:.2f}" if isinstance(v, float)
                                else str(v) for v in row) + " |")
    print()


def load(path):
    with path.open() as f:
        return [json.loads(line) for line in f]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def controls(root):
    signatures = set()
    records, details = [], []
    for mode in ("A", "B", "C", "D", "T16", "T32"):
        samples = load(root / f"control-{mode}.jsonl")
        require([x["iteration"] for x in samples] == list(range(4)), mode)
        for x in samples:
            sequence = tuple((r["destination"], r["best"]) for r in x["routes"])
            require(len(sequence) == 5 and x["cache"] == mode, mode)
            signatures.add((json.dumps(x["request"], sort_keys=True), x["sha"], sequence))
        warm = samples[1:]

        def total(k):
            return median(sum(r.get(k, 0) for r in x["routes"]) for x in warm)

        def pair(name):
            return f"{total(name + '_hit')}/{total(name + '_miss')}"

        last = warm[-1]["routes"][-1]
        records.append([mode, median(x["ms"] for x in warm), total("ms"), pair("segment"),
                        pair("tree"), total("nearest"), total("local"), total("fallback"),
                        f"{last['segment_size']}/{last['tree_size']}", max(x["rss"] for x in samples)])
        details.append([mode, *[median(x["routes"][i]["ms"] for x in warm) for i in range(5)],
                        *[total(k + "_ms") for k in ("segment_hit", "segment_miss", "tree_hit", "tree_miss")]])
    require(len(signatures) == 1, "Cache intervention changed input, destination order or output")
    table("条件 API 経路計 区間H/M 木H/M 通常 局所 再探索 格納数(区間/木) RSS_KiB".split(), records)
    table("条件 経路1 経路2 経路3 経路4 経路5 区間H 区間M 木H 木M".split(), details)


FIELDS = ("avg", "low", "retained", "nearest", "pair", "landmarks", "compositions")


def grid(root):
    groups = defaultdict(list)
    for x in load(root / "grid2.jsonl"):
        groups[x["weight"], x["scale"]].append(x)
    require(len(groups) == 24, "incomplete grid")
    values = []
    pools = None
    for (weight, scale), items in groups.items():
        require(len({x["case"] for x in items}) == len(items) == 4, "missing pool")
        fingerprint = {x["case"]: x["pool"] for x in items}
        if pools is None:
            pools = fingerprint
        require(fingerprint == pools, "different candidate pools")
        values.append([weight, scale, *[mean(x[k] for x in items) for k in FIELDS]])
    table("λ 尺度m 平均点 最低点 保持率 最小m 平均m 名所数 構図数".split(), values)


def timings(samples):
    ms = sorted(x["ms"] for x in samples)
    return [len(ms), median(ms), ms[ceil(.95 * len(ms)) - 1], mean(ms), ms[-1]]


def reports(root, prefix):
    groups = defaultdict(list)
    paths = sorted(root.glob(prefix + "-*.jsonl"))
    if prefix == "perf":
        expected = {f"perf-{v}_{i}" for v in "ABC" for i in (1, 2)}
        require({p.stem for p in paths} == expected, "expected two runs per version")
    for path in paths:
        variant = path.stem.split("-", 1)[1].split("_")[0]
        samples = load(path)
        require(samples and all(x["routes"] is None for x in samples), str(path))
        if prefix in ("perf", "screen"):
            cases = {"regular", "moon_dawn", "short_slack", "north", "landmark", "noon"}
            repeats = 25 if prefix == "perf" else 2
            expected = {(name, i) for name in cases for i in range(repeats + 1)}
            actual = {(x["case"], x["iteration"]) for x in samples}
            require(actual == expected and len(samples) == len(expected), str(path))
        for i, item in enumerate(samples):
            item["first"] = i == 0
            groups[variant, item["case"]].append(item)
    require(groups, "no results")
    if prefix == "screen":
        require(len(groups) == 30, "expected five settings for six scenarios")
    reference = "1.00-50" if prefix == "screen" else "A"
    output, quality, cold = [], [], []
    for (variant, case), samples in sorted(groups.items()):
        require(len({x["sha"] for x in samples}) == 1, f"unstable output: {variant} {case}")
        ref = groups[reference, case][0]
        require(all(x["request"] == ref["request"] for x in samples), "request mismatch")
        body = samples[0]["response"]
        rows = body["results"]
        baseline = ref["response"]["results"]
        stats = metrics([r["shooting"] for r in rows], [r["shooting"] for r in baseline])
        duration = mean(r["route"]["estimated_duration_seconds"] for r in rows) if rows else None
        ok = body["checked_locations"] - body["too_late"] - body["no_route"]
        quality.append([case, variant, len(rows), f"{ok}/{body['checked_locations']}",
                        *[stats[k] for k in FIELDS], duration])
        warm = [x for x in samples if x["iteration"]]
        first = [x for x in samples if x["first"]]
        # RSS is a process high-water mark, not a per-case allocation.
        peak = max(x["rss"] for (v, _), batch in groups.items() if v == variant for x in batch)
        output.append([case, variant, *timings(warm), peak])
        if first:
            cold.append([case, variant, *timings(first), peak])
    table("条件 版 件数 到着可 平均点 最低点 保持率 最小m 平均m 名所数 構図数 移動秒".split(), sorted(quality))
    headers = "条件 版 n P50 P95 平均 最大 RSS_KiB".split()
    for label, data in [("warm", output), ("cold", cold)]:
        print("#### " + label + "\n")
        table(headers, sorted(data))


if __name__ == "__main__":
    folder, section = Path(sys.argv[1]), sys.argv[2]
    if section == "control":
        controls(folder)
    elif section == "grid":
        grid(folder)
    else:
        reports(folder, section)
