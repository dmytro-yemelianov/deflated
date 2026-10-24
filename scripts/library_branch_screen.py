#!/usr/bin/env python3
"""Fixed-work Linux branch counters for frozen decoder workers (training only)."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess

METRICS = ("instructions", "cycles", "branches", "branch-misses")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse(raw):
    out = {}
    for line in raw.splitlines():
        fields = line.split(",")
        if len(fields) >= 5 and fields[2].split(":")[0] in METRICS:
            if float(fields[4]) < 99.9:
                raise ValueError("multiplexed branch counters")
            out[fields[2].split(":")[0]] = int(fields[0])
    if set(out) != set(METRICS):
        raise ValueError("missing hardware counters")
    return out


def summarize(report):
    rows = report["rows"]
    base, *labels = report["binaries"]
    by = {(r["case"], r["repeat"], r["label"]): r for r in rows}
    return {case: {label: {metric: statistics.median(
        by[case, repeat, label][metric] / by[case, repeat, base][metric] - 1
        for repeat in range(report["repeats"])) for metric in METRICS}
        for label in labels} for case in report["cases"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", action="append", required=True, help="LABEL=decode_count")
    parser.add_argument("--packets", type=Path, required=True)
    parser.add_argument("--case", action="append", required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--target-bytes", type=int, default=128 << 20)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    binaries = dict(item.split("=", 1) for item in args.bin)
    if len(binaries) != len(args.bin) or len(binaries) < 2 or args.repeats < 1 or args.target_bytes < 1:
        raise ValueError("invalid counter roster")
    labels = list(binaries)
    report = {"host": platform.platform(), "cpu": args.cpu, "load_before": os.getloadavg(),
              "cases": args.case, "repeats": args.repeats, "target_bytes": args.target_bytes,
              "binaries": {label: {"path": path, "sha256": sha(Path(path))} for label, path in binaries.items()},
              "rows": [], "observations": [], "inputs": {}}
    for case in args.case:
        body, packet = args.packets / (case + ".raw"), args.packets / (case + ".zlib.raw")
        size = body.stat().st_size
        report["inputs"][case] = {"bytes": size, "body_sha256": sha(body), "packet_sha256": sha(packet)}
        calls = math.ceil(args.target_bytes / max(size, 1))
        for repeat in range(args.repeats):
            order = labels[repeat % len(labels):] + labels[:repeat % len(labels)]
            for label in order:
                counts = []
                for n in (0, calls):
                    command = ["taskset", "-c", str(args.cpu), "perf", "stat", "-x,", "-e",
                               "{" + ",".join(m + ":u" for m in METRICS) + "}",
                               binaries[label], "core", "raw", str(packet), str(body), str(n)]
                    proc = subprocess.run(command, capture_output=True, text=True, check=True)
                    counts.append(parse(proc.stderr))
                    report["observations"].append({"case": case, "repeat": repeat, "label": label,
                                                   "calls": n, "command": command, "perf": proc.stderr})
                row = {"case": case, "repeat": repeat, "label": label, "calls": calls,
                       **{m: counts[1][m] - counts[0][m] for m in METRICS}}
                if any(row[m] <= 0 for m in METRICS):
                    raise ValueError("nonpositive startup-adjusted counter")
                report["rows"].append(row)
            print(case, repeat, "completed", flush=True)
    if any(sha(Path(binaries[label])) != entry["sha256"] for label, entry in report["binaries"].items()):
        raise ValueError("counter binary changed")
    report.update(load_after=os.getloadavg())
    report["summary"] = summarize(report)
    with args.out.open("x") as output:
        output.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
