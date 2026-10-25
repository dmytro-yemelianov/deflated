#!/usr/bin/env python3
"""Freeze and replay v22 isolated-raw development evidence and promotion gates."""
import argparse
import gzip
import json
from pathlib import Path
import platform
import re
import statistics
import subprocess
import tempfile

from archive_v17_libdeflate_gap import equivalent, paired, validate_report
from archive_v21_output_reuse import WORKERS, analyze, digest

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v22-isolated-reuse.json.gz"
CHANGED = ("crates/deflate-core/src/block.rs", "crates/deflate-core/src/inflate.rs",
           "crates/deflate-accel/src/lib.rs", "crates/deflate-core/tests/initialized_output_tests.rs")
GATES = {"x86_core_raw_paired_min": .02, "x86_core_raw_pooled_min": 0., "other_paired_min": -.02}
TIMED = {f"{i}-{c}-{p}" for i in ("core", "accel") for c in ("reuse", "fresh") for p in ("dev", "small")}
FINALS = {n for n in TIMED if "-reuse-" in n}
CONTROLS = {f"aa-{c}-{p}" for c in ("reuse", "fresh") for p in ("dev", "small")}


def phase(root, name):
    directory = root / name
    if directory.exists():
        return {"runner": json.loads((directory / "run.json").read_text()),
                "reports": {p.parent.name: json.loads(p.read_text()) for p in directory.glob("*/report.json")},
                "logs": {p.name: p.read_text() for p in directory.glob("*.log")}}
    return json.loads((root / (name + ".json")).read_text())


def capture(root, host):
    binaries = {}
    for variant in ("base", "candidate"):
        binaries[variant] = {}
        for worker in sorted(WORKERS):
            p = root / f"{variant}-{host}-binaries" / worker
            raw = subprocess.check_output(["size", str(p)], text=True)
            text, data = map(int, raw.splitlines()[-1].split()[:2])
            binaries[variant][worker] = {"sha256": digest(p.read_bytes()), "file_bytes": p.stat().st_size,
                                         "text": text, "data": data, "size_output": raw,
                                         "symbols": subprocess.check_output(["nm", "-C", str(p)], text=True)}
    cpu = ["sysctl", "-n", "machdep.cpu.brand_string"] if host == "arm" else ["lscpu"]
    result = {"host": platform.platform(), "cpu": subprocess.check_output(cpu, text=True),
              "rustc": subprocess.check_output(["rustc", "-Vv"], text=True), "binaries": binaries}
    (root / f"metadata-{host}.json").write_text(json.dumps(result, indent=2) + "\n")


def packet_map(report):
    return {(r["case"], r["frame"], r["encoder"]): r["packet_sha256"] for r in report["rows"]}


def regression_files(report):
    result = []
    for frame, values in paired(report["rows"]).items():
        for case, speedup in values["per_case_median_speedup"].items():
            if speedup < -.05:
                ns = {m: statistics.median(r["decode_ns"] for r in report["rows"]
                                          if r["case"] == case and r["frame"] == frame and r["method"] == m)
                      for m in ("baseline", "candidate")}
                times = {(r["encoder"], r["session"], r["method"]): r["decode_ns"] for r in report["rows"]
                         if r["case"] == case and r["frame"] == frame}
                delta = statistics.median(t - times[(e, s, "baseline")] for (e, s, m), t in times.items()
                                          if m == "candidate")
                result.append({"case": case, "frame": frame, "speedup": speedup, "ns": ns,
                               "median_paired_delta_ns": delta})
    return result


def replay(base, patch):
    roster = subprocess.check_output(["git", "apply", "--numstat", "-z"], input=patch.encode()).decode()
    if {r.split("\t", 2)[2] for r in roster.split("\0") if r} != set(CHANGED):
        raise ValueError("wrong candidate patch roster")
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        for p in CHANGED:
            (directory / p).parent.mkdir(parents=True, exist_ok=True)
            (directory / p).write_bytes(subprocess.check_output(["git", "-C", ROOT, "show", f"{base}:{p}"]))
        subprocess.run(["git", "apply"], cwd=directory, input=patch.encode(), check=True, capture_output=True)
        return {p: (directory / p).read_text() for p in CHANGED}


def check_report(report, name, sessions, minimum, binaries, sources):
    reuse = "-reuse-" in name
    expected_context = "reuse-state-output" if reuse else "fresh-decoder-only"
    if report["context"] != expected_context:
        raise ValueError("mislabeled decoder context")
    # The shared matrix validator checks reuse at the top level; row/summary
    # validation is context-neutral. Check the real context above first.
    validate_report({**report, "context": "reuse-state-output"})
    corpus = "small" if name.endswith("small") else "dev"
    roster = {c["name"] for c in report["corpus_manifest"]["cases"]}
    if ((len(roster) != 13 if corpus == "small" else roster != {"go", "inter", "otel", "vega-weather"})
            or report["sessions"] != sessions or report["minimum_ns"] != minimum
            or any(row["level"] != 6 or row["context"] != expected_context
                   or row["decode_ns"] * row["decode_iterations"] < minimum * .999 for row in report["rows"])):
        raise ValueError("wrong corpus, sessions or timer")
    if report["rejection_contracts"] != len(roster) * 84:
        raise ValueError("incomplete rejection contracts")
    worker = ("library_decode_reuse" if reuse else "library_decode") + ("_accel" if name.startswith("accel-") else "")
    control = name.startswith("aa-")
    for method, variant in (("candidate", "base" if control else "candidate"), ("baseline", "base")):
        b = binaries[variant][worker]
        if report["methods"][method]["sha256"] != b["sha256"] or report["methods"][method]["bytes"] != b["file_bytes"]:
            raise ValueError("timed binary differs from frozen worker")
    if not control and report["source_sha256"] != sources:
        raise ValueError("timed source differs from frozen candidate")


def validate(receipt):
    base = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "a6ac78c"], text=True).strip()
    if receipt["base_commit"] != base or receipt["gates"] != GATES or not receipt["production_changed"]:
        raise ValueError("wrong baseline, gates or promotion verdict")
    if replay(base, receipt["patch"]) != receipt["changed_sources"]:
        raise ValueError("patch does not recreate the frozen candidate")
    sources = {p: digest(s.encode()) for p, s in receipt["candidate_sources"].items()}
    for p, text in receipt["candidate_sources"].items():
        expected = receipt["changed_sources"][p] if p in CHANGED else subprocess.check_output(
            ["git", "-C", ROOT, "show", f"{base}:{p}"], text=True)
        if text != expected:
            raise ValueError("candidate has an unrelated source change")
    block = receipt["candidate_sources"][CHANGED[0]]
    start, end = block.index('// `produced` is the only logical history.'), block.index('// All writes are inside initialized')
    old_block = subprocess.check_output(["git", "-C", ROOT, "show", f"{base}:{CHANGED[0]}"], text=True)
    if (block[:start] + block[end:]).split("#[cfg(test)]")[0] != old_block.split("#[cfg(test)]")[0]:
        raise ValueError("shared token loop source changed")
    driver = receipt["candidate_sources"][CHANGED[1]]
    old_driver = subprocess.check_output(["git", "-C", ROOT, "show", f"{base}:{CHANGED[1]}"], text=True)
    if driver.split("// Keep initialized storage handling")[0] != old_driver.split("/// Whole-buffer DEFLATE/gzip decoder")[0]:
        raise ValueError("shared block driver source changed")
    if set(receipt["hosts"]) != {"arm", "x86"}:
        raise ValueError("missing architecture")
    for arch, host in receipt["hosts"].items():
        binaries = host["metadata"]["binaries"]
        if set(binaries) != {"base", "candidate"} or any(set(b) != WORKERS for b in binaries.values()):
            raise ValueError("incomplete frozen worker roster")
        for variant, workers in binaries.items():
            for worker, binary in workers.items():
                text, data = map(int, binary["size_output"].splitlines()[-1].split()[:2])
                if (text, data) != (binary["text"], binary["data"]):
                    raise ValueError("linked size does not reproduce")
                expected = variant == "candidate" and worker in {"library_decode_reuse", "decode_count"}
                if ("decode_initialized" in binary["symbols"]) != expected:
                    raise ValueError("initialized driver is not isolated from fresh/accelerator workers")
        screen, final = host["screen"], host["final"]
        repeats = {n for n in screen["reports"] if n.endswith("-repeat")}
        if set(screen["reports"]) != TIMED | CONTROLS | repeats or set(final["reports"]) != FINALS:
            raise ValueError("incomplete context/corpus/backend matrices")
        for group, sessions in ((screen, 3), (final, 5)):
            runner = group["runner"]
            if not runner.get("finished_utc") or any(r["status"] for r in runner["runs"]):
                raise ValueError("runner did not complete")
            for run in runner["runs"]:
                if arch == "x86" and run["command"][:3] != ["taskset", "-c", "1"]:
                    raise ValueError("missing x86 CPU affinity")
            for name, report in group["reports"].items():
                control = name.startswith("aa-")
                name_base = name.removesuffix("-repeat")
                check_report(report, name_base, 2 if control else sessions,
                             20_000_000 if control else 50_000_000, binaries, sources)
                reference = screen["reports"]["aa-reuse-" + ("small" if name_base.endswith("small") else "dev")]
                if (packet_map(report) != packet_map(reference)
                        or any(report["methods"][m]["sha256"] != reference["methods"][m]["sha256"]
                               for m in ("zlib-ng", "libdeflate"))):
                    raise ValueError("packet/native-worker binding changed")
                if not equivalent(group["analysis"][name], analyze(report)) or not equivalent(
                        group["file_regressions"][name], regression_files(report)):
                    raise ValueError("timing analysis does not reproduce")
                if not control:
                    a = group["analysis"][name]
                    special = arch == "x86" and name == "core-reuse-dev"
                    for frame in ("raw", "gzip"):
                        lower = GATES["x86_core_raw_paired_min"] if special and frame == "raw" else GATES["other_paired_min"]
                        if a["paired"][frame]["median_paired_speedup"] < lower:
                            raise ValueError("paired promotion gate failed")
                    if special and a["raw_pooled_speedup"] < GATES["x86_core_raw_pooled_min"]:
                        raise ValueError("pooled promotion gate failed")
        for name in CONTROLS:
            first = screen["analysis"][name]["paired"]
            unstable = any(abs(v["median_paired_speedup"]) > .02 for v in first.values())
            repeat = name + "-repeat"
            if unstable != (repeat in repeats) or (unstable and any(
                    abs(v["median_paired_speedup"]) > .02 for v in screen["analysis"][repeat]["paired"].values())):
                raise ValueError("A/A control/repeat policy failed")
    verification = receipt["verification"]
    logs = verification["logs"]
    for name, count in (("candidate-make-test-arm.log", 236), ("candidate-all-features-arm.log", 240),
                        ("candidate-workspace-tests-x86.log", 236), ("candidate-all-features-x86.log", 240)):
        if sum(map(int, re.findall(r"test result: ok\. (\d+) passed", logs[name]))) != count:
            raise ValueError("incomplete workspace tests")
    if "20197 streams, 3 oracles, 0 findings" not in logs["candidate-make-test-arm.log"] or "1654 oracle checks passed" not in logs["candidate-make-test-arm.log"]:
        raise ValueError("missing Lean/zlib or framing differential")
    for arch in ("arm", "x86"):
        fuzz_logs = [logs["candidate-fuzz-arm.log"]] if arch == "arm" else [logs[f"candidate-fuzz-x86-{t}.log"]
                     for t in ("reuse", "inflate", "differential", "accel_gunzip")]
        completions = re.findall(r"^Done (\d+) runs in (\d+) second", "\n".join(fuzz_logs), re.M)
        if len(completions) != (10 if arch == "arm" else 4) or any(int(n) <= 0 or not 60 <= int(t) <= 65 for n, t in completions):
            raise ValueError("missing bounded fuzz completion")
    if verification["packaging"]["status"] != "archive consumers passed; nothing published":
        raise ValueError("package/no_std consumers did not pass")


def build(root):
    read = lambda name: json.loads((root / name).read_text())
    receipt = {"schema_version": 1, "study": "v22 isolated portable raw initialized-output reuse",
               "base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "a6ac78c"], text=True).strip(),
               "production_changed": True, "gates": GATES,
               "scope": "unchanged v11/v15 development pools only; no new independent release claim",
               "plan": (ROOT / "docs/library-decode-v22-plan.md").read_text(),
               "patch": (root / "isolated-output.patch").read_text(),
               "candidate_sources": read("candidate-sources.json"), "changed_sources": read("candidate-changed-sources.json"),
               "hosts": {}, "verification": {"logs": {p.name: p.read_text() for p in root.glob("*.log")},
                                               "packaging": read("package-check-final/receipt.json")},
               "tool_sources": {n: (ROOT / "scripts" / n).read_text() for n in
                                ("archive_v22_isolated_reuse.py", "library_v22_run.py", "library_bench.py",
                                 "archive_v17_libdeflate_gap.py", "archive_v21_output_reuse.py", "check_library_packages.py",
                                 "test_v22_isolated_reuse.py")}}
    for arch in ("arm", "x86"):
        screen, final = phase(root, f"regression-{arch}"), phase(root, f"final-{arch}")
        if arch == "x86":
            screen["reports"].update({"aa-reuse-dev": read("aa-x86-dev/report.json"),
                                     **{f"{i}-reuse-dev": read(f"screen-x86-{i}-dev/report.json") for i in ("core", "accel")}})
        for group in (screen, final):
            group["analysis"] = {n: analyze(r) for n, r in group["reports"].items()}
            group["file_regressions"] = {n: regression_files(r) for n, r in group["reports"].items()}
        receipt["hosts"][arch] = {"metadata": read(f"metadata-{arch}.json"), "screen": screen, "final": final}
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "target/library-v22")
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
    print("v22 receipt: both hosts, fresh/reused screens, five-session finals and all promotion gates pass")


if __name__ == "__main__":
    main()
