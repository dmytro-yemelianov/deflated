#!/usr/bin/env python3
"""Archive/replay the accelerator-owned raw feasibility diagnostic."""
import argparse
import gzip
import json
from pathlib import Path
import platform
import re
import subprocess

from archive_v17_libdeflate_gap import equivalent, validate_report
from archive_v21_output_reuse import WORKERS, analyze, digest
from library_bench import source_snapshot
from library_v27_generate import BASE, LIB, TEST, rendered_sources

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v27-owned-raw.json.gz"
VARIANTS = {"base", "copy", "fallthrough"}
COMPARISONS = {"copy-vs-base": ("copy", "base"),
               "fallthrough-vs-base": ("fallthrough", "base"),
               "fallthrough-vs-copy": ("fallthrough", "copy")}
GATES = {"raw_paired_min": .02, "raw_pooled_min": 0., "gzip_paired_min": -.02}
GENERATOR = ("scripts/library_v27_generate.py", "scripts/library_v25_generate.py",
             "tools/library-owned-probe/raw_support.rs", "tools/library-owned-probe/raw_tests.rs")


def signal(analysis):
    return (analysis["paired"]["raw"]["median_paired_speedup"] >= GATES["raw_paired_min"]
            and analysis["raw_pooled_speedup"] >= GATES["raw_pooled_min"]
            and analysis["paired"]["gzip"]["median_paired_speedup"] >= GATES["gzip_paired_min"])


def capture(root, host):
    binaries = {}
    for variant in sorted(VARIANTS):
        binaries[variant] = {}
        for worker in sorted(WORKERS):
            p = root / f"{variant}-{host}-binaries" / worker
            size = subprocess.check_output(["size", str(p)], text=True)
            text, data = map(int, size.splitlines()[-1].split()[:2])
            binaries[variant][worker] = {"sha256": digest(p.read_bytes()), "file_bytes": p.stat().st_size,
                                        "text": text, "data": data, "size_output": size,
                                        "symbols": subprocess.check_output(["nm", "-C", str(p)], text=True)}
    cpu = ["sysctl", "-n", "machdep.cpu.brand_string"] if host == "arm" else ["lscpu"]
    result = {"host": platform.platform(), "cpu": subprocess.check_output(cpu, text=True),
              "rustc": subprocess.check_output(["rustc", "-Vv"], text=True), "binaries": binaries}
    (root / f"metadata-{host}.json").write_text(json.dumps(result, indent=2) + "\n")


def packets(report):
    return {(r["case"], r["frame"], r["encoder"]): r["packet_sha256"] for r in report["rows"]}


def validate(receipt):
    base = subprocess.check_output(["git", "-C", ROOT, "rev-parse", BASE], text=True).strip()
    if (receipt["base_commit"] != base or receipt["production_changed"]
            or receipt["gates"] != GATES or set(receipt["screens"]) != set(COMPARISONS)):
        raise ValueError("wrong baseline, scope, gates or comparisons")
    if receipt["generator_sources"] != {p: (ROOT / p).read_text() for p in GENERATOR}:
        raise ValueError("generator/templates differ from frozen diagnostic")
    for variant in ("copy", "fallthrough"):
        expected = rendered_sources(variant)
        if receipt["generated_sources"][variant] != expected:
            raise ValueError("generated source does not replay")
        sources = receipt["candidate_sources"][variant]
        if set(sources) != set(receipt["restored_source_sha256"]) | (set(expected) - {LIB, TEST}):
            raise ValueError("incomplete source roster")
        for p, code in sources.items():
            original = expected[p] if p in expected else subprocess.check_output(
                ["git", "-C", ROOT, "show", f"{base}:{p}"], text=True)
            if code != original:
                raise ValueError("core or unrelated source changed")
    for p, sha in receipt["restored_source_sha256"].items():
        if digest(subprocess.check_output(["git", "-C", ROOT, "show", f"{base}:{p}"])) != sha:
            raise ValueError("production restoration differs from baseline")
    if set(receipt["metadata"]) != {"arm", "x86"}:
        raise ValueError("missing architecture")
    for arch, metadata in receipt["metadata"].items():
        bs = metadata["binaries"]
        if set(bs) != VARIANTS or any(set(b) != WORKERS for b in bs.values()):
            raise ValueError("incomplete worker roster")
        for variant, workers in bs.items():
            for name, b in workers.items():
                if tuple(map(int, b["size_output"].splitlines()[-1].split()[:2])) != (b["text"], b["data"]):
                    raise ValueError("linked size does not reproduce")
                if ((arch == "arm" or name in {"library_decode", "library_decode_reuse"})
                        and b["sha256"] != bs["base"][name]["sha256"]):
                    raise ValueError("core/ARM worker identity invariant failed")
        if receipt["restored_binaries"][arch] != {n: b["sha256"] for n, b in bs["base"].items()}:
            raise ValueError("restored workers differ")
    bs = receipt["metadata"]["x86"]["binaries"]
    controls = receipt["controls"]
    if set(controls) not in ({"aa-x86-dev"}, {"aa-x86-dev", "aa-x86-dev-repeat"}):
        raise ValueError("wrong control roster")
    for name, control in controls.items():
        validate_report(control)
        methods = control["methods"]
        if (control["sessions"] != 2 or control["minimum_ns"] != 20_000_000
                or methods["candidate"]["binary"] == methods["baseline"]["binary"]
                or any(methods[m]["sha256"] != bs["base"]["library_decode_reuse_accel"]["sha256"]
                       for m in ("candidate", "baseline"))):
            raise ValueError("wrong distinct-path A/A control")
    unstable = any(abs(a["median_paired_speedup"]) > .02 for a in analyze(controls["aa-x86-dev"])["paired"].values())
    if unstable != ("aa-x86-dev-repeat" in controls):
        raise ValueError("incorrect control repeat")
    control = controls["aa-x86-dev-repeat" if unstable else "aa-x86-dev"]
    if any(abs(a["median_paired_speedup"]) > .02 for a in analyze(control)["paired"].values()):
        raise ValueError("unstable final control")
    for name, (candidate, baseline) in COMPARISONS.items():
        item = receipt["screens"][name]
        r = item["report"]
        validate_report(r)
        hashes = {p: digest(s.encode()) for p, s in receipt["candidate_sources"][candidate].items()}
        if (r["sessions"] != 3 or r["minimum_ns"] != 50_000_000 or r["source_sha256"] != hashes
                or r["corpus_manifest"] != control["corpus_manifest"] or r["rejection_contracts"] != 336
                or {c["name"] for c in r["corpus_manifest"]["cases"]} != {"go", "inter", "otel", "vega-weather"}
                or r["host"] != control["host"] or r["rustc"] != control["rustc"]
                or any(x["level"] != 6 or x["decode_ns"] * x["decode_iterations"] < 50_000_000 * .999 for x in r["rows"])):
            raise ValueError("incomplete screen protocol/source binding")
        for method, variant in (("candidate", candidate), ("baseline", baseline)):
            binary = bs[variant]["library_decode_reuse_accel"]
            if r["methods"][method]["sha256"] != binary["sha256"] or r["methods"][method]["bytes"] != binary["file_bytes"]:
                raise ValueError("timed binary differs from frozen variant")
        if r["methods"]["candidate"]["binary"] != control["methods"]["candidate"]["binary"] and candidate == "fallthrough":
            raise ValueError("fall-through path differs from A/A path")
        if baseline == "base" and r["methods"]["baseline"]["binary"] != control["methods"]["baseline"]["binary"]:
            raise ValueError("baseline path differs from A/A path")
        if (packets(r) != packets(control) or any(r["methods"][m]["sha256"] != control["methods"][m]["sha256"]
                                                for m in ("zlib-ng", "libdeflate"))):
            raise ValueError("packets/native workers changed")
        if not equivalent(item["analysis"], analyze(r)):
            raise ValueError("analysis does not reproduce")
    if receipt["useful_primary_signal"] != signal(receipt["screens"]["fallthrough-vs-base"]["analysis"]):
        raise ValueError("diagnostic signal does not reproduce")
    for variant in ("copy", "fallthrough"):
        log = receipt["logs"][f"{variant}-tests-x86.log"]
        if sum(map(int, re.findall(r"test result: ok\. (\d+) passed", log))) != 241:
            raise ValueError("incomplete x86 variant tests")
        if "decoder state bytes: core=" not in receipt["logs"][f"{variant}-owned-x86.log"]:
            raise ValueError("missing raw correspondence/state size check")
    for arch in ("arm", "x86"):
        if sum(map(int, re.findall(r"test result: ok\. (\d+) passed", receipt["logs"][f"restored-tests-{arch}.log"]))) != 240:
            raise ValueError("incomplete restored workspace tests")


def build(root):
    read = lambda n: json.loads((root / n).read_text())
    screens = {n: read(n + "/report.json") for n in COMPARISONS}
    result = {"schema_version": 1, "study": "v27 accelerator-owned raw feasibility diagnostic",
              "base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", BASE], text=True).strip(),
              "production_changed": False, "gates": GATES,
              "scope": "v11 four-file x86 reuse primary diagnostic; no promotion or synergy claim",
              "plan": (ROOT / "docs/library-decode-v27-plan.md").read_text(),
              "generator_sources": {p: (ROOT / p).read_text() for p in GENERATOR},
              "generated_sources": {v: rendered_sources(v) for v in ("copy", "fallthrough")},
              "candidate_sources": {v: read(v + "-sources.json") for v in ("copy", "fallthrough")},
              "restored_source_sha256": source_snapshot(),
              "metadata": {a: read(f"metadata-{a}.json") for a in ("arm", "x86")},
              "restored_binaries": {a: read(f"restored-binaries-{a}.json") for a in ("arm", "x86")},
              "controls": {p.parent.name: json.loads(p.read_text()) for p in sorted(root.glob("aa-x86-dev*/report.json"))},
              "screens": {n: {"report": r, "analysis": analyze(r)} for n, r in screens.items()},
              "logs": {p.name: p.read_text() for p in sorted(root.glob("*.log"))},
              "tool_sources": {p: (ROOT / p).read_text() for p in (
                  "scripts/archive_v27_owned_raw.py", "scripts/test_v27_owned_raw.py", "scripts/library_bench.py",
                  "scripts/archive_v17_libdeflate_gap.py", "scripts/archive_v21_output_reuse.py")}}
    result["useful_primary_signal"] = signal(result["screens"]["fallthrough-vs-base"]["analysis"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "target/library-v27")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--capture-host", choices=("arm", "x86"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.capture_host:
        capture(args.root, args.capture_host)
        return
    receipt = json.loads(gzip.decompress(args.output.read_bytes())) if args.check else build(args.root)
    validate(receipt)
    if not args.check:
        with args.output.open("xb") as output:
            output.write(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    print("v27 receipt: generation, core/ARM image identity, three comparisons and exact restoration replay")


if __name__ == "__main__":
    main()
