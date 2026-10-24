#!/usr/bin/env python3
"""Per-process counter screen for decoder candidates.

Runs the `decode_count` example (crates/deflate-accel/examples) for a fixed
number of calls under macOS `/usr/bin/time -l` (instructions retired and
cycles elapsed, no elevated privileges) or Linux `perf stat` (user-mode
instructions and cycles; needs perf_event access, for example CAP_PERFMON). Startup
is removed by subtracting a zero-call run of the same binary and packet.
Binaries are rotated within each repeat; ratios are paired per repeat.

Counts are much less sensitive to unrelated host load than wall-clock rates,
but cycles still include cache and frequency effects. This is a development
screen, not a throughput or release measurement.
"""
import argparse
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

COUNTERS = {
    "instructions": re.compile(r"^\s*(\d+)\s+instructions retired", re.M),
    "cycles": re.compile(r"^\s*(\d+)\s+cycles elapsed", re.M),
}


PERF = shutil.which("perf") if sys.platform.startswith("linux") else None


def run(binary, impl, frame, packet, expected, calls, cpu=None):
    command = [binary, impl, frame, str(packet), str(expected), str(calls)]
    if cpu is not None:
        command = ["taskset", "-c", str(cpu)] + command
    if PERF:
        command = [PERF, "stat", "-x,", "-e", "instructions:u,cycles:u"] + command
    else:
        command = ["/usr/bin/time", "-l"] + command
    start = time.perf_counter()
    proc = subprocess.run(command, capture_output=True, text=True)
    seconds = time.perf_counter() - start
    if proc.returncode != 0:
        raise SystemExit(f"{binary} {frame} {packet}: exit {proc.returncode}\n{proc.stderr}")
    if PERF:
        values = {}
        for line in proc.stderr.splitlines():
            fields = line.split(",")
            if len(fields) > 2 and fields[2].split(":")[0] in ("instructions", "cycles"):
                values[fields[2].split(":")[0]] = int(fields[0])
    else:
        values = {k: int(p.search(proc.stderr).group(1)) for k, p in COUNTERS.items()}
    values["seconds"] = seconds
    return values


def cases(packets, names, frames, encoders):
    for body in sorted(packets.glob("*.raw")):
        name = body.name[: -len(".raw")]
        if "." in name or (names and name not in names):
            continue
        for encoder in encoders:
            for frame in frames:
                packet = packets / f"{name}.{encoder}.{frame}"
                if packet.exists():
                    yield name, encoder, frame, packet, body


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bin", action="append", required=True, help="LABEL=PATH to decode_count")
    ap.add_argument("--packets", type=Path, required=True, help="library_bench output dir with packets")
    ap.add_argument("--case", action="append", default=[], help="restrict to these case names")
    ap.add_argument("--impl", default="core", choices=["core", "accel"])
    ap.add_argument("--frame", action="append", choices=["raw", "gzip"])
    ap.add_argument("--encoder", action="append", default=None)
    ap.add_argument("--target-bytes", type=int, default=200 << 20, help="decoded bytes per run")
    ap.add_argument("--min-calls", type=int, default=20000, help="minimum calls per run (small inputs)")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--cpu", type=int, help="pin each run with taskset (Linux)")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    bins = dict(b.split("=", 1) for b in args.bin)
    labels = list(bins)
    frames = args.frame or ["raw", "gzip"]
    encoders = args.encoder or ["zlib", "zlib-ng", "libdeflate"]
    selected = list(cases(args.packets, set(args.case), frames, encoders))
    if not selected:
        raise SystemExit("no cases")
    rows = []
    for repeat in range(args.repeats):
        for i, (name, encoder, frame, packet, body) in enumerate(selected):
            size = body.stat().st_size
            calls = max(args.min_calls if size < 65536 else 1, math.ceil(args.target_bytes / max(size, 1)))
            order = labels[(repeat + i) % len(labels):] + labels[: (repeat + i) % len(labels)]
            for label in order:
                base = run(bins[label], args.impl, frame, packet, body, 0, args.cpu)
                full = run(bins[label], args.impl, frame, packet, body, calls, args.cpu)
                rows.append({
                    "repeat": repeat, "case": name, "encoder": encoder, "frame": frame,
                    "label": label, "calls": calls, "bytes": size,
                    **{k: full[k] - base[k] for k in ("instructions", "cycles")},
                    "seconds": full["seconds"],
                })
            print(f"repeat {repeat} {name} {encoder} {frame}", file=sys.stderr)
    report = {"impl": args.impl, "binaries": bins, "counter": "perf" if PERF else "time -l", "rows": rows}
    args.out.write_text(json.dumps(report, indent=1))
    summarize(report)


def summarize(report):
    rows = report["rows"]
    labels = list(report["binaries"])
    base = labels[0]
    key = lambda r: (r["case"], r["encoder"], r["frame"], r["repeat"])
    by = {(key(r), r["label"]): r for r in rows}
    for frame in ("raw", "gzip"):
        for label in labels[1:]:
            for metric in ("cycles", "instructions"):
                ratios, per_case = [], {}
                for (k, l), r in by.items():
                    if l != label or k[2] != frame:
                        continue
                    b = by[(k, base)]
                    ratio = b[metric] / r[metric]
                    ratios.append(ratio)
                    per_case.setdefault(k[0], []).append(ratio)
                if not ratios:
                    continue
                cases = " ".join(
                    f"{c}:{100 * (statistics.median(v) - 1):+.1f}%" for c, v in sorted(per_case.items())
                )
                print(f"{frame:4s} {label} vs {base} {metric:12s} median {100 * (statistics.median(ratios) - 1):+6.2f}%  {cases}")
    for label in labels:
        for frame in ("raw", "gzip"):
            sel = [r for r in rows if r["label"] == label and r["frame"] == frame]
            if sel:
                cyc = sum(r["cycles"] for r in sel) / sum(r["calls"] * max(r["bytes"], 1) for r in sel)
                ins = sum(r["instructions"] for r in sel) / sum(r["calls"] * max(r["bytes"], 1) for r in sel)
                print(f"{label:10s} {frame:4s} pooled cycles/B {cyc:.3f} instr/B {ins:.3f} IPC {ins / cyc:.2f}")


if __name__ == "__main__":
    main()
