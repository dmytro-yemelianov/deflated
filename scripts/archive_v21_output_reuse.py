#!/usr/bin/env python3
"""Archive/replay rejected initialized-output trials without changing old receipts."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from archive_v17_libdeflate_gap import equivalent, paired, pooled_mb_s, validate_report
from library_bench import source_snapshot

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v21-output-reuse.json.gz"
VARIANTS = {"bounded-slice": "screen", "whole-storage": "whole-storage"}
CHANGED = (
    "crates/deflate-core/src/block.rs", "crates/deflate-core/src/inflate.rs",
    "crates/deflate-core/tests/initialized_output_tests.rs",
    "fuzz/fuzz_targets/reuse.rs", "fuzz/fuzz_targets/accel_gunzip.rs",
)
GATES = {"core_raw_paired_min": .02, "core_raw_pooled_min": 0., "accel_paired_min": -.02}
WORKERS = {"library_decode", "library_decode_reuse", "library_decode_accel", "library_decode_reuse_accel", "decode_count"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def analyze(report):
    ns = {m: sum(r["decode_ns"] for r in report["rows"] if r["frame"] == "raw" and r["method"] == m)
          for m in ("candidate", "baseline")}
    return {"paired": paired(report["rows"]), "pooled": pooled_mb_s(report["rows"]),
            "raw_pooled_speedup": ns["baseline"] / ns["candidate"] - 1}


def passes(analyses):
    core, accel = analyses["core"], analyses["accel"]
    return (core["paired"]["raw"]["median_paired_speedup"] >= GATES["core_raw_paired_min"]
            and core["raw_pooled_speedup"] >= GATES["core_raw_pooled_min"]
            and all(accel["paired"][f]["median_paired_speedup"] >= GATES["accel_paired_min"]
                    for f in ("raw", "gzip")))


def replay_patch(base, patch):
    # Only these known files can be changed; replay outside the working checkout.
    roster = subprocess.check_output(["git", "apply", "--numstat", "-z"], input=patch.encode()).decode()
    if {x.split("\t", 2)[2] for x in roster.split("\0") if x} != set(CHANGED):
        raise ValueError("unexpected patch paths")
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        for p in CHANGED:
            (directory / p).parent.mkdir(parents=True, exist_ok=True)
            result = subprocess.run(["git", "-C", ROOT, "show", f"{base}:{p}"], capture_output=True)
            if result.returncode == 0:
                (directory / p).write_bytes(result.stdout)
            elif p != CHANGED[2]:
                raise ValueError("missing baseline source")
        subprocess.run(["git", "apply"], input=patch.encode(), cwd=directory, check=True, capture_output=True)
        return {p: (directory / p).read_text() for p in CHANGED}


def validate(receipt):
    base = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "f9531c8"], text=True).strip()
    if (receipt["base_commit"] != base or receipt["production_changed"] or receipt["gates"] != GATES
            or set(receipt["trials"]) != set(VARIANTS)):
        raise ValueError("wrong baseline, gates or verdict")
    expected_sources = receipt["restored_source_sha256"]
    for p, sha in expected_sources.items():
        if digest(subprocess.check_output(["git", "-C", ROOT, "show", f"{base}:{p}"])) != sha:
            raise ValueError("restored runtime differs from baseline")
    binaries = receipt["binaries"]["x86"]
    control = receipt["control"]
    validate_report(control)
    if (control["sessions"] != 2 or control["minimum_ns"] != 20_000_000
            or {c["name"] for c in control["corpus_manifest"]["cases"]} != {"go", "inter", "otel", "vega-weather"}
            or any(control["methods"][m]["sha256"] != binaries["base"]["library_decode_reuse"]
                   for m in ("candidate", "baseline"))):
        raise ValueError("wrong identical-worker control")
    for name, item in receipt["trials"].items():
        changed = replay_patch(base, item["patch"])
        if changed != item["changed_sources"]:
            raise ValueError("patch does not recreate archived sources")
        hashes = {p: digest(s.encode()) for p, s in item["sources"].items()}
        if set(hashes) != set(expected_sources):
            raise ValueError("incomplete timed source roster")
        if any(item["sources"][p] != changed[p] for p in CHANGED[:2]):
            raise ValueError("patch differs from timed runtime")
        if set(item["reports"]) != {"core", "accel"} or set(item["analysis"]) != {"core", "accel"}:
            raise ValueError("missing backend")
        for implementation, r in item["reports"].items():
            validate_report(r)
            if (r["sessions"] != 3 or r["minimum_ns"] != 50_000_000 or r["source_sha256"] != hashes
                    or r["corpus_manifest"] != control["corpus_manifest"] or r["rejection_contracts"] != 336
                    or r["host"] != control["host"] or r["rustc"] != control["rustc"]
                    or any(row["level"] != 6 or row["decode_ns"] * row["decode_iterations"] < 50_000_000 * .999
                           for row in r["rows"])):
                raise ValueError("wrong screen sources, corpus, host or timer")
            worker = "library_decode_reuse" + ("_accel" if implementation == "accel" else "")
            if any(r["methods"][m]["sha256"] != binaries[b][worker]
                   for m, b in (("candidate", name), ("baseline", "base"))):
                raise ValueError("wrong timed binary")
            packet_map = lambda report: {(row["case"], row["frame"], row["encoder"]): row["packet_sha256"]
                                         for row in report["rows"]}
            if (packet_map(r) != packet_map(control)
                    or any(r["methods"][m]["sha256"] != control["methods"][m]["sha256"]
                           for m in ("zlib-ng", "libdeflate"))):
                raise ValueError("packets or native workers differ from control")
            if not equivalent(item["analysis"][implementation], analyze(r)):
                raise ValueError("analysis does not reproduce")
        if passes(item["analysis"]):
            raise ValueError("a candidate cleared the declared gate")
    for arch in ("arm", "x86"):
        if any(set(workers) != WORKERS for workers in receipt["binaries"][arch].values()):
            raise ValueError("incomplete worker roster")
        if receipt["restored_binaries"][arch] != receipt["binaries"][arch]["base"]:
            raise ValueError("restored release binaries differ")
        for target in ("reuse", "accel_gunzip"):
            log = receipt["logs"][f"restored-fuzz-{arch}-{target}.log"]
            if not re.search(r"^Done \d+ runs in 6[01] second", log, re.M):
                raise ValueError("missing completed bounded fuzz run")
    retained = receipt["retained_sources"]
    if set(retained) != set(CHANGED[2:]) or any(
            retained[p] != receipt["trials"]["whole-storage"]["changed_sources"][p] for p in retained):
        raise ValueError("retained tests/fuzz differ from checked sources")
    for name in ("restored-make-test.log", "restored-all-features.log", "restored-tests-x86.log"):
        if "initialized_output_tests.rs" not in receipt["logs"][name] or "3 passed; 0 failed" not in receipt["logs"][name]:
            raise ValueError("retained public correspondence tests did not pass")


def build(root):
    def read(name):
        return json.loads((root / name).read_text())
    receipt = {"schema_version": 1, "study": "v21 initialized-output negative screen",
               "base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "f9531c8"], text=True).strip(),
               "production_changed": False, "gates": GATES,
               "scope": "v11 four-file development pool; no independent data, ARM/small/fresh timings or promotion finals",
               "plan": (ROOT / "docs/library-decode-v21-plan.md").read_text(),
               "retained_sources": {p: (ROOT / p).read_text() for p in CHANGED[2:]},
               "restored_source_sha256": source_snapshot(), "host": read("host.json"),
               "binaries": {a: read(f"binaries-{a}.json") for a in ("arm", "x86")},
               "restored_binaries": {a: read(f"restored-binaries-{a}.json") for a in ("arm", "x86")},
               "control": read("aa-x86-dev/report.json"), "trials": {},
               "logs": {p.name: p.read_text() for p in sorted(root.glob("*.log"))},
               "tool_sources": {n: (ROOT / "scripts" / n).read_text() for n in
                                ("archive_v21_output_reuse.py", "library_bench.py", "archive_v17_libdeflate_gap.py")}}
    for name, prefix in VARIANTS.items():
        reports = {i: read(f"{prefix}-x86-{i}-dev/report.json") for i in ("core", "accel")}
        initial = name == "bounded-slice"
        receipt["trials"][name] = {"reports": reports, "analysis": {i: analyze(r) for i, r in reports.items()},
                                  "sources": read("initial-sources.json" if initial else "whole-storage-sources.json"),
                                  "changed_sources": read(f"{name}-changed-sources.json"),
                                  "patch": (root / ("initialized-output.patch" if initial else "whole-storage.patch")).read_text()}
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "target/library-v21")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    receipt = json.loads(gzip.decompress(args.output.read_bytes())) if args.check else build(args.root)
    validate(receipt)
    if not args.check:
        with args.output.open("xb") as output:
            output.write(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    print("v21 receipt: two rejected trials, four complete screens, patches replay, runtime restored")


if __name__ == "__main__":
    main()
