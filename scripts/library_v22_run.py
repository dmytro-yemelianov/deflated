#!/usr/bin/env python3
"""Run v22 development regression screens or five-session reuse finals."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from archive_v17_libdeflate_gap import paired

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate", "baseline", "workers", "corpora", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--host", choices=("arm", "x86"), required=True)
    parser.add_argument("--phase", choices=("screen", "final"), required=True)
    parser.add_argument("--cpu")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    receipt = {"host": args.host, "phase": args.phase, "cpu": args.cpu,
               "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "runs": []}

    def run(name, reuse, corpus, worker, sessions, minimum, control=False):
        command = [sys.executable, str(ROOT / "scripts/library_bench.py"), "measure",
                   "--candidate", str((args.baseline if control else args.candidate) / worker),
                   "--baseline", str(args.baseline / worker), "--workers", str(args.workers),
                   "--batched", "--sessions", str(sessions), "--minimum-ns", str(minimum),
                   "--corpus-manifest", str(args.corpora / (corpus + ".json")),
                   "--out", str(args.out / name), "--study", f"v22-{args.host}-{args.phase}-{name}"]
        if reuse:
            command.append("--reuse")
        if args.cpu:
            command = ["taskset", "-c", args.cpu, *command]
        item = {"name": name, "command": command, "load_before": os.getloadavg()}
        receipt["runs"].append(item)
        print(name, flush=True)
        with (args.out / (name + ".log")).open("w") as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        item.update(status=status, load_after=os.getloadavg())
        (args.out / "run.json").write_text(json.dumps(receipt, indent=2) + "\n")
        if status:
            raise RuntimeError(f"{name} failed")
        return json.loads((args.out / name / "report.json").read_text())

    for reuse in ((True, False) if args.phase == "screen" else (True,)):
        context = "reuse" if reuse else "fresh"
        for corpus in ("dev", "small"):
            if args.phase == "screen" and args.host == "x86" and reuse and corpus == "dev":
                continue  # The separately recorded primary screen is complete.
            if args.phase == "screen":
                name = f"aa-{context}-{corpus}"
                r = run(name, reuse, corpus, "library_decode_reuse" if reuse else "library_decode",
                        2, 20_000_000, control=True)
                if any(abs(f["median_paired_speedup"]) > .02 for f in paired(r["rows"]).values()):
                    r = run(name + "-repeat", reuse, corpus,
                            "library_decode_reuse" if reuse else "library_decode", 2, 20_000_000, control=True)
                    if any(abs(f["median_paired_speedup"]) > .02 for f in paired(r["rows"]).values()):
                        raise RuntimeError("unstable repeated A/A control")
            for implementation, suffix in (("core", ""), ("accel", "_accel")):
                worker = ("library_decode_reuse" if reuse else "library_decode") + suffix
                run(f"{implementation}-{context}-{corpus}", reuse, corpus, worker,
                    3 if args.phase == "screen" else 5, 50_000_000)
    receipt["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (args.out / "run.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
