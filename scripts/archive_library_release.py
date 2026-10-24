#!/usr/bin/env python3
"""Archive the preregistered final evaluation; replay its complete verdict.

Receipts retain observations, source/binary freezes and malformed-input
results, never the acquired third-party source bodies.
"""
import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path

from archive_v17_libdeflate_gap import equivalent
from library_bench import summarize, verify_freeze
from library_holdout_analyze import analyze

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-release-evaluation.json.gz"


def validate_report(report, manifest):
    cases = {c["name"]: c for c in manifest["cases"]}
    encoders = {f"{e}-{l}" for e in ("zlib", "zlib-ng", "libdeflate") for l in (1, 6, 9)}
    methods = {"candidate", "baseline", "zlib-ng", "libdeflate"}
    if report["sessions"] != 5 or set(report["methods"]) != methods or not report["timer"].startswith("batched"):
        raise ValueError("wrong final protocol")
    for method, key in (("candidate", "candidate_freeze"), ("baseline", "baseline_freeze")):
        verify_freeze(report[key], report["source_sha256"], report["methods"][method]["sha256"])
    expected = {(c, f, e, s, m) for c in cases for f in ("raw", "gzip") for e in encoders
                for s in range(5) for m in methods}
    seen, packets = set(), {}
    for r in report["rows"]:
        key = tuple(r[k] for k in ("case", "frame", "encoder", "session", "method"))
        if key not in expected or key in seen:
            raise ValueError("duplicate or unexpected final sample")
        seen.add(key)
        case = cases[r["case"]]
        if r["raw_bytes"] != case["bytes"] or r["raw_sha256"] != case["sha256"]:
            raise ValueError("final corpus mismatch")
        if (r["decode_ns"] <= 0 or r["batch_calls"] < 1
                or r["decode_ns"] * r["decode_iterations"] < 50_000_000 * .999
                or r["context"] != report["context"]):
            raise ValueError("invalid final timing")
        if packets.setdefault(key[:3], r["packet_sha256"]) != r["packet_sha256"]:
            raise ValueError("final packet changed")
    if seen != expected or not equivalent(summarize(report["rows"]), report["summary"]):
        raise ValueError("incomplete observations or altered summary")


def verdict(runs, manifest):
    bands = {c["name"]: c["scope"] for c in manifest["cases"]}
    results = {}
    for name, report in runs.items():
        validate_report(report, manifest)
        cells, first = analyze(report, bands)
        results[name] = {"cells": cells, "first_call_median_ns": first}
    return results


def validate(receipt):
    if set(receipt["runs"]) != {f"{h}-{c}" for h in ("arm64", "x86") for c in ("reuse", "fresh")}:
        raise ValueError("missing final architectures or contexts")
    if hashlib.sha256(receipt["preregistration"].encode()).hexdigest() != receipt["preregistration_sha256"]:
        raise ValueError("preregistration hash changed")
    lock_sha = receipt["manifest"].get("source_lock_sha256")
    if lock_sha and hashlib.sha256(receipt.get("source_lock", "").encode()).hexdigest() != lock_sha:
        raise ValueError("independent source lock changed or missing")
    snapshots = [r["source_sha256"] for r in receipt["runs"].values()]
    if any(s != snapshots[0] for s in snapshots[1:]):
        raise ValueError("candidate sources differ across final hosts/contexts")
    for name, report in receipt["runs"].items():
        context = "reuse-state-output" if name.endswith("reuse") else "fresh-decoder-only"
        if report["context"] != context:
            raise ValueError("final context mislabeled")
    results = verdict(receipt["runs"], receipt["manifest"])
    if not equivalent(results, receipt["analysis"]):
        raise ValueError("final analysis does not reproduce")
    qualified = {name: [c for c in r["cells"] if c["qualifies"]] for name, r in results.items()}
    if bool(any(qualified.values())) != receipt["performance_gate_passed"]:
        raise ValueError("final performance verdict changed")
    for checks in receipt["malformed_memory"].values():
        if checks["disagreements"] or any(not d["agrees"] for r in checks["malformed"] for d in r["decoders"].values()):
            raise ValueError("correctness failure: final study must stop")
        if len(checks["malformed"]) != checks["malformed_rows"]:
            raise ValueError("incomplete malformed-input evidence")
        expected = {(c["name"], f): n for c in receipt["manifest"]["cases"] for f, n in (("raw", 26), ("gzip", 28))}
        if collections.Counter((r["case"], r["frame"]) for r in checks["malformed"]) != expected:
            raise ValueError("missing malformed cases/framings")
        if len(checks["memory"]) != len(receipt["manifest"]["cases"]) * 8:
            raise ValueError("missing final memory measurements")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "target/library-release")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--protocol", type=Path, default=ROOT / "docs/library-release-preregistration.md")
    parser.add_argument("--study", default="final reserved-test library evaluation")
    parser.add_argument("--source-lock", type=Path, help="required when the manifest pins a new independent source lock")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        receipt = json.loads(gzip.decompress(args.output.read_bytes()))
    else:
        manifest = json.loads((args.root / "corpus/manifest.json").read_text())
        runs = {f"{host}-{context}": json.loads((args.root / host / context / "report.json").read_text())
                for host in ("arm64", "x86") for context in ("reuse", "fresh")}
        analysis = verdict(runs, manifest)
        receipt = {"schema_version": 1, "study": args.study,
                   "preregistration": args.protocol.read_text(),
                   "preregistration_sha256": hashlib.sha256(args.protocol.read_bytes()).hexdigest(),
                   "manifest": manifest, "runs": runs, "analysis": analysis,
                   "performance_gate_passed": any(c["qualifies"] for r in analysis.values() for c in r["cells"]),
                   "malformed_memory": {h: json.loads((args.root / h / "checks/checks.json").read_text()) for h in ("arm64", "x86")},
                   "size": {h: json.loads((args.root / h / "size/receipt.json").read_text()) for h in ("arm64", "x86")},
                   "host_metadata": {h: json.loads((args.root / h / "host.json").read_text()) for h in ("arm64", "x86")},
                   "limitations": "Two shared hosts; tiny prefixes and overlapping large cases; results only cover the declared corpus."}
        if args.source_lock:
            receipt["source_lock"] = args.source_lock.read_text()
        acquisition = args.root / "acquisition-order.json"
        if acquisition.exists():
            receipt["acquisition_order"] = json.loads(acquisition.read_text())
    validate(receipt)
    if not args.check:
        args.output.write_bytes(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    count = sum(c["qualifies"] for r in receipt["analysis"].values() for c in r["cells"])
    print(f"final evaluation reproduces: {count} qualifying cells; performance gate {receipt['performance_gate_passed']}")


if __name__ == "__main__":
    main()
