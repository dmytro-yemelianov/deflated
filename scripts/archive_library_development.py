#!/usr/bin/env python3
"""Retain and replay the v18 training screens and two-host development final."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

from archive_v17_libdeflate_gap import (
    RUNS, counter_summary, equivalent, paired, pooled_mb_s, validate_report,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v18-development.json.gz"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observation(report):
    return {"report": report, "paired": paired(report["rows"]),
            "pooled": pooled_mb_s(report["rows"])}


def validate(receipt):
    if set(receipt["hosts"]) != {"arm64", "x86"}:
        raise ValueError("both development hosts are required")
    for host in receipt["hosts"].values():
        if set(host["timed"]) != set(RUNS):
            raise ValueError("incomplete development final")
        if len(host["runner"]["runs"]) != 10 or any(r["status"] for r in host["runner"]["runs"]):
            raise ValueError("runner did not complete")
        for name, item in host["timed"].items():
            report = item["report"]
            validate_report(report)
            if report["sessions"] != (2 if name.startswith("aa-") else 5):
                raise ValueError("incorrect session count")
            if not equivalent(item, observation(report)):
                raise ValueError("development analysis changed")
            if any(report["source_sha256"].get(p) != hashlib.sha256(s.encode()).hexdigest()
                   for p, s in receipt["candidate_sources"].items()):
                raise ValueError("development candidate source changed")
            if name.startswith("aa-") and report["methods"]["candidate"]["sha256"] != report["methods"]["baseline"]["sha256"]:
                raise ValueError("A/A binaries differ")
        expected = {f"count-{i}-{c}" for i in ("core", "accel") for c in ("dev", "small")}
        if set(host["counters"]) != expected:
            raise ValueError("missing counter runs")
        for name, item in host["counters"].items():
            report = item["report"]
            corpus = "small" if name.endswith("small") else "dev"
            cases = host["timed"][f"core-{corpus}"]["report"]["corpus_manifest"]["cases"]
            expected_rows = {(c["name"], f, e, r, l) for c in cases for f in ("raw", "gzip")
                             for e in ("zlib", "zlib-ng", "libdeflate") for r in range(3) for l in ("base", "candidate")}
            rows = report["rows"]
            seen = {tuple(r[k] for k in ("case", "frame", "encoder", "repeat", "label")) for r in rows}
            if seen != expected_rows or len(seen) != len(rows) or any(r[k] <= 0 for r in rows for k in ("cycles", "instructions")):
                raise ValueError("invalid counter matrix")
            if not equivalent(item["summary"], counter_summary(report)):
                raise ValueError("counter analysis changed")
    for item in receipt["screens"].values():
        validate_report(item["report"])
        if not equivalent(item, observation(item["report"])):
            raise ValueError("screen analysis changed")
    checks = receipt["checks"]
    if len(checks["arm64_fuzz_runs"]) != 10 or checks["x86_accel_fuzz_runs"] < 1:
        raise ValueError("bounded fuzz runs incomplete")
    if checks["packaging"]["status"] != "archive consumers passed; nothing published":
        raise ValueError("archive consumers failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "target/library-v18")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        receipt = json.loads(gzip.decompress(args.output.read_bytes()))
    else:
        import re
        files = subprocess.check_output(["git", "-C", ROOT, "ls-files", "crates/deflate-core/src", "crates/deflate-accel/src"], text=True).splitlines()
        receipt = {"schema_version": 1, "study": "v18 cached dynamic code-length lookahead",
                   "base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "e709816"], text=True).strip(),
                   "scope": "v11/v15 development pools only; independent benchmark bodies not yet acquired",
                   "candidate_sources": {p: (ROOT / p).read_text() for p in files},
                   "source_diff": subprocess.check_output(["git", "-C", ROOT, "diff", "e709816", "--", "crates/deflate-core"], text=True),
                   "plan": (ROOT / "docs/library-decode-v18-plan.md").read_text(),
                   "tools_sha256": {p: sha(ROOT / "scripts" / p) for p in (
                       "archive_library_development.py", "library_development_run.py", "library_v18_roots.py",
                       "library_bench.py", "library_count_screen.py")},
                   "patches": {str(p.relative_to(args.root)): p.read_text() for p in sorted(args.root.rglob("*.patch"))},
                   "screen_binaries": {str(p.relative_to(args.root)): sha(p) for p in sorted(args.root.glob("**/*-binaries/*")) if p.is_file()},
                   "screen_commands": json.loads((args.root / "roots/commands.json").read_text()),
                   "screens": {}, "hosts": {}, "checks": {
                       "logs": {p.name: p.read_text() for p in sorted(args.root.glob("*.log"))},
                       "arm64_fuzz_runs": [int(n) for n in re.findall(r"^Done (\d+) runs", (args.root / "fuzz.log").read_text(), re.M)],
                       "x86_accel_fuzz_runs": int(re.search(r"^Done (\d+) runs", (args.root / "x86-fuzz.log").read_text(), re.M)[1]),
                       "packaging": json.loads((args.root / "package-check/receipt.json").read_text()),
                   }}
        for p in sorted(args.root.glob("**/report.json")):
            if any(part.startswith("final-") for part in p.relative_to(args.root).parts):
                continue
            receipt["screens"][str(p.parent.relative_to(args.root))] = observation(json.loads(p.read_text()))
        for host in ("arm64", "x86"):
            directory = args.root / f"final-{host}"
            timed = {name: observation(json.loads((directory / name / "report.json").read_text())) for name in RUNS}
            counters = {}
            for name in (f"count-{i}-{c}" for i in ("core", "accel") for c in ("dev", "small")):
                report = json.loads((directory / f"{name}.json").read_text())
                counters[name] = {"report": report, "summary": counter_summary(report)}
            receipt["hosts"][host] = {"timed": timed, "counters": counters,
                                      "runner": json.loads((directory / "run.json").read_text())}
    validate(receipt)
    if not args.check:
        args.output.write_bytes(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    print("v18 development receipt: complete training matrices and analyses reproduce")


if __name__ == "__main__":
    main()
