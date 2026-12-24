#!/usr/bin/env python3
"""Run both frozen decoder contexts, malformed/RSS checks and size probes."""
import argparse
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
    for name in ("candidate", "freezes", "corpus", "workers", "references", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--cpu")
    parser.add_argument("--study", required=True)
    args = parser.parse_args()
    for name in ("candidate", "freezes", "corpus", "workers", "references", "out"):
        setattr(args, name, getattr(args, name).resolve())
    args.out.mkdir(parents=True, exist_ok=False)
    env_keys = ("RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS", "CARGO_BUILD_TARGET",
                "CARGO_PROFILE_RELEASE_OPT_LEVEL", "CARGO_PROFILE_RELEASE_LTO",
                "CARGO_PROFILE_RELEASE_CODEGEN_UNITS", "RUSTC_WRAPPER")
    cpu = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True) if platform.system() == "Darwin" else subprocess.check_output(["lscpu"], text=True)
    metadata = {"host": platform.platform(), "cpu": cpu.strip(), "configured_timing_cpu": args.cpu,
                "build_environment": {k: os.environ.get(k) for k in env_keys}, "runs": []}

    def execute(name, command, pin=False):
        if pin and args.cpu:
            command = ["taskset", "-c", args.cpu, *command]
        item = {"name": name, "command": [str(x) for x in command], "load_before": os.getloadavg(),
                "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        metadata["runs"].append(item)
        print(name, flush=True)
        with (args.out / f"{name}.log").open("w") as log:
            result = subprocess.run(item["command"], stdout=log, stderr=subprocess.STDOUT)
        item.update(status=result.returncode, load_after=os.getloadavg(),
                    finished_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        (args.out / "host.json").write_text(json.dumps(metadata, indent=2) + "\n")
        if result.returncode:
            raise RuntimeError(f"{name} failed; study stopped; see {args.out / (name + '.log')}")

    for context in ("reuse", "fresh"):
        name = "library_decode_reuse" if context == "reuse" else "library_decode"
        execute(context, [sys.executable, ROOT / "scripts/library_bench.py", "measure",
                          "--candidate", args.candidate / name, "--baseline", args.candidate / (name + "_accel"),
                          "--candidate-freeze", args.freezes / (name + ".json"),
                          "--baseline-freeze", args.freezes / (name + "_accel.json"),
                          "--workers", args.workers, "--corpus-manifest", args.corpus,
                          "--batched", "--levels", "1", "6", "9", "--sessions", "5",
                          "--minimum-ns", "50000000", "--out", args.out / context,
                          "--study", args.study + "-" + context, *(["--reuse"] if context == "reuse" else [])], pin=True)
    execute("rss-regression", [sys.executable, ROOT / "scripts/test_library_holdout_checks.py"])
    execute("checks", [sys.executable, ROOT / "scripts/library_holdout_checks.py",
                       "--corpus", args.corpus, "--core", args.candidate / "library_decode",
                       "--accel", args.candidate / "library_decode_accel", "--workers", args.workers,
                       "--out", args.out / "checks"])
    execute("size", [sys.executable, ROOT / "scripts/library_decoder_size.py",
                     "--references", args.references, "--out", args.out / "size"])


if __name__ == "__main__":
    main()
