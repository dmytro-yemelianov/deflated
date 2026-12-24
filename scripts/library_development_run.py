#!/usr/bin/env python3
"""Run a named decoder development iteration against a frozen baseline.

Build both sets of example workers before invoking this script. This uses
only the restored development corpora, and never accesses release holdouts.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True, help="candidate example-binary directory")
    parser.add_argument("--baseline", type=Path, required=True, help="baseline example-binary directory")
    parser.add_argument("--workers", type=Path, required=True)
    parser.add_argument("--corpora", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--study", required=True)
    parser.add_argument("--cpu", help="Linux CPU affinity, applied to every worker")
    args = parser.parse_args()
    for key in ("candidate", "baseline", "workers", "corpora", "out"):
        setattr(args, key, getattr(args, key).resolve())
    args.out.mkdir(parents=True, exist_ok=False)
    metadata = {"host": platform.platform(), "machine": platform.machine(),
                "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "cpu": args.cpu, "runs": []}

    def execute(name, command):
        if args.cpu:
            command = ["taskset", "-c", args.cpu, *command]
        item = {"name": name, "command": [str(x) for x in command],
                "load_before": os.getloadavg()}
        metadata["runs"].append(item)
        print(name, flush=True)
        with (args.out / f"{name}.log").open("w") as log:
            result = subprocess.run(item["command"], stdout=log, stderr=subprocess.STDOUT)
        item.update(status=result.returncode, load_after=os.getloadavg())
        (args.out / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
        if result.returncode:
            raise RuntimeError(f"{name} failed; see {args.out / (name + '.log')}")

    for corpus in ("dev", "small"):
        command = [sys.executable, ROOT / "scripts/library_bench.py", "measure",
                   "--workers", args.workers, "--candidate", args.baseline / "library_decode_reuse",
                   "--baseline", args.baseline / "library_decode_reuse", "--reuse", "--batched",
                   "--corpus-manifest", args.corpora / f"{corpus}.json", "--sessions", "2",
                   "--minimum-ns", "20000000", "--out", args.out / f"aa-{corpus}",
                   "--study", f"{args.study}-aa-{corpus}"]
        execute(f"aa-{corpus}", command)
    for implementation, suffix in (("core", ""), ("accel", "_accel")):
        for corpus, minimum in (("dev", 50_000_000), ("small", 50_000_000)):
            name = f"{implementation}-{corpus}"
            execute(name, [sys.executable, ROOT / "scripts/library_bench.py", "measure",
                           "--workers", args.workers,
                           "--candidate", args.candidate / f"library_decode_reuse{suffix}",
                           "--baseline", args.baseline / f"library_decode_reuse{suffix}",
                           "--reuse", "--batched", "--corpus-manifest", args.corpora / f"{corpus}.json",
                           "--sessions", "5", "--minimum-ns", str(minimum), "--out", args.out / name,
                           "--study", f"{args.study}-{name}"])
    # Counter screens have separate processes and are never mixed into timings.
    for implementation in ("core", "accel"):
        for corpus in ("dev", "small"):
            name = f"count-{implementation}-{corpus}"
            command = [sys.executable, ROOT / "scripts/library_count_screen.py",
                       "--bin", f"base={args.baseline / 'decode_count'}",
                       "--bin", f"candidate={args.candidate / 'decode_count'}", "--impl", implementation,
                       "--packets", args.out / f"{implementation}-{corpus}", "--repeats", "3",
                       "--target-bytes", "20000000", "--min-calls", "20000",
                       "--out", args.out / f"{name}.json"]
            if args.cpu:
                command += ["--cpu", args.cpu]
            execute(name, command)
    metadata["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    metadata["report_sha256"] = {
        str(p.relative_to(args.out)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(args.out.glob("*/report.json"))}
    (args.out / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()
