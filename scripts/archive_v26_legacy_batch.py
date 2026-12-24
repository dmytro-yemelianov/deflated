#!/usr/bin/env python3
"""Replay the rejected v26 literal-to-nonliteral transition screen."""
import argparse
import gzip
import json
from pathlib import Path
import re
import subprocess
import tempfile

from archive_v17_libdeflate_gap import equivalent, validate_report
from archive_v21_output_reuse import WORKERS, analyze, digest
from library_bench import source_snapshot
from library_v25_generate import function

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v26-legacy-batch.json.gz"
SOURCE = "crates/deflate-core/src/block.rs"
GATES = {"accel_raw_paired_min": .02, "accel_raw_pooled_min": 0., "other_paired_min": -.02}


def passes(analysis):
    accel = analysis["accel"]
    return (accel["paired"]["raw"]["median_paired_speedup"] >= GATES["accel_raw_paired_min"]
            and accel["raw_pooled_speedup"] >= GATES["accel_raw_pooled_min"]
            and all(a["paired"][f]["median_paired_speedup"] >= GATES["other_paired_min"]
                    for a in analysis.values() for f in ("raw", "gzip")))


def validate(receipt):
    base = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "18dccf5"], text=True).strip()
    if receipt["base_commit"] != base or receipt["production_changed"] or receipt["gates"] != GATES:
        raise ValueError("wrong baseline, gates or verdict")
    if set(receipt["screens"]) != {"core", "accel"}:
        raise ValueError("missing backend screen")
    patch = receipt["patch"]
    roster = subprocess.check_output(["git", "apply", "--numstat", "-z"], input=patch.encode()).decode()
    if {r.split("\t", 2)[2] for r in roster.split("\0") if r} != {SOURCE}:
        raise ValueError("unexpected patch paths")
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        (directory / SOURCE).parent.mkdir(parents=True)
        (directory / SOURCE).write_bytes(subprocess.check_output(["git", "-C", ROOT, "show", f"{base}:{SOURCE}"]))
        subprocess.run(["git", "apply"], input=patch.encode(), cwd=directory, check=True, capture_output=True)
        if (directory / SOURCE).read_text() != receipt["candidate_sources"][SOURCE]:
            raise ValueError("patch does not recreate timed source")
    restored = receipt["restored_source_sha256"]
    if set(restored) != set(receipt["candidate_sources"]):
        raise ValueError("source roster changed")
    for p, sha in restored.items():
        original = subprocess.check_output(["git", "-C", ROOT, "show", f"{base}:{p}"])
        if digest(original) != sha or (p != SOURCE and receipt["candidate_sources"][p] != original.decode()):
            raise ValueError("restoration or unrelated source changed")
    hashes = {p: digest(s.encode()) for p, s in receipt["candidate_sources"].items()}
    code = receipt["candidate_sources"][SOURCE]
    original = subprocess.check_output(["git", "-C", ROOT, "show", f"{base}:{SOURCE}"], text=True)
    call = "decode_batch(lit, dist, r.byte_window(), r.bit_pos() % 8, out, cursor)"
    marker = "// Legacy batches use fall-through;"
    expected = original[:original.index("#[cfg(test)]\nmod batch_tests")].replace(call, call.replace("decode_batch", "legacy_batch"), 1)
    if code[:code.index(marker)] != expected:
        raise ValueError("original production prefix/source positions changed")
    v23 = json.loads(gzip.decompress((ROOT / "scripts/reports/library-decode-v23-fallthrough.json.gz").read_bytes()))
    kernel = function(v23["candidate_sources"][SOURCE], "fn decode_batch<").replace("fn decode_batch<", "fn legacy_batch<", 1)
    if function(code, "fn legacy_batch<") != kernel:
        raise ValueError("legacy kernel differs from frozen fall-through")
    binaries = receipt["metadata"]["x86"]["binaries"]
    control = receipt["control"]
    validate_report(control)
    if (control["sessions"] != 2 or control["minimum_ns"] != 20_000_000
            or any(control["methods"][m]["sha256"] != binaries["base"]["library_decode_reuse"]["sha256"]
                   for m in ("candidate", "baseline"))
            or any(abs(v["median_paired_speedup"]) > .02 for v in analyze(control)["paired"].values())):
        raise ValueError("unstable or nonidentical A/A control")
    packet_map = lambda r: {(x["case"], x["frame"], x["encoder"]): x["packet_sha256"] for x in r["rows"]}
    for implementation, item in receipt["screens"].items():
        r = item["report"]
        validate_report(r)
        if (r["sessions"] != 3 or r["minimum_ns"] != 50_000_000 or r["source_sha256"] != hashes
                or r["corpus_manifest"] != control["corpus_manifest"] or r["rejection_contracts"] != 336
                or {c["name"] for c in r["corpus_manifest"]["cases"]} != {"go", "inter", "otel", "vega-weather"}
                or r["host"] != control["host"] or r["rustc"] != control["rustc"]
                or any(x["level"] != 6 or x["decode_ns"] * x["decode_iterations"] < 50_000_000 * .999 for x in r["rows"])):
            raise ValueError("incomplete screen protocol or source binding")
        worker = "library_decode_reuse" + ("_accel" if implementation == "accel" else "")
        if any(r["methods"][m]["sha256"] != binaries[v][worker]["sha256"]
               for m, v in (("candidate", "candidate"), ("baseline", "base"))):
            raise ValueError("timed worker hash changed")
        if packet_map(r) != packet_map(control) or any(r["methods"][m]["sha256"] != control["methods"][m]["sha256"]
                                                     for m in ("zlib-ng", "libdeflate")):
            raise ValueError("packet/native worker changed")
        if not equivalent(item["analysis"], analyze(r)):
            raise ValueError("analysis does not reproduce")
    if passes({i: s["analysis"] for i, s in receipt["screens"].items()}):
        raise ValueError("candidate actually cleared promotion gate")
    for arch in ("arm", "x86"):
        for workers in receipt["metadata"][arch]["binaries"].values():
            if set(workers) != WORKERS:
                raise ValueError("incomplete frozen binary roster")
        expected = {n: b["sha256"] for n, b in receipt["metadata"][arch]["binaries"]["base"].items()}
        if receipt["restored_binaries"][arch] != expected:
            raise ValueError("restored release workers differ")
    for name, count in (("candidate-tests-arm.log", 237), ("candidate-all-features-arm.log", 241),
                        ("restored-tests-arm.log", 236), ("restored-all-features-arm.log", 240), ("restored-tests-x86.log", 240)):
        if sum(map(int, re.findall(r"test result: ok\. (\d+) passed", receipt["logs"][name]))) != count:
            raise ValueError("incomplete candidate/restored tests")


def build(root):
    read = lambda n: json.loads((root / n).read_text())
    screens = {i: read(f"screen-x86-{i}-dev/report.json") for i in ("core", "accel")}
    return {"schema_version": 1, "study": "v26 dedicated legacy batch negative screen",
            "base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "18dccf5"], text=True).strip(),
            "production_changed": False, "gates": GATES,
            "scope": "v11 four-file development only; no ARM/small/fresh timings, promotion finals or independent data",
            "plan": (ROOT / "docs/library-decode-v26-plan.md").read_text(),
            "patch": (root / "legacy-batch.patch").read_text(), "candidate_sources": read("candidate-sources.json"),
            "restored_source_sha256": source_snapshot(), "metadata": {a: read(f"metadata-{a}.json") for a in ("arm", "x86")},
            "restored_binaries": {a: read(f"restored-binaries-{a}.json") for a in ("arm", "x86")},
            "control": read("aa-x86-dev/report.json"),
            "screens": {i: {"report": r, "analysis": analyze(r)} for i, r in screens.items()},
            "logs": {p.name: p.read_text() for p in root.glob("*.log")},
            "tool_sources": {n: (ROOT / "scripts" / n).read_text() for n in (
                "archive_v26_legacy_batch.py", "test_v26_legacy_batch.py", "library_v25_generate.py",
                "library_bench.py", "archive_v17_libdeflate_gap.py", "archive_v21_output_reuse.py")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "target/library-v26")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    receipt = json.loads(gzip.decompress(args.output.read_bytes())) if args.check else build(args.root)
    validate(receipt)
    if not args.check:
        with args.output.open("xb") as output:
            output.write(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    print("v26 receipt: accelerator gain fails core guard; source-position invariant replays; v22 workers restored on both hosts")


if __name__ == "__main__":
    main()
