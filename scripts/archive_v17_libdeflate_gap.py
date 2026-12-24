#!/usr/bin/env python3
"""Archive fresh v17 completion runs; --check replays all stored analyses.

Historical ARM exploratory artifacts are missing and the old x86 timing run
aborted. Only the new complete runs supply evidence in this receipt.
"""
import argparse
import gzip
import hashlib
import json
import math
import re
import statistics
import subprocess
from pathlib import Path
from library_bench import summarize

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v17-libdeflate-gap.json.gz"
RUNS = ("aa-dev", "aa-small", "core-dev", "core-small", "accel-dev", "accel-small")
METHODS = {"candidate", "baseline", "zlib-ng", "libdeflate"}


def equivalent(a, b):
    # Python 3.12 changed float summation; archived 3.11 summaries can differ
    # by a few ulps when replayed on newer Python. All rosters stay exact.
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equivalent(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equivalent(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
    return a == b

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def counter_summary(report):
    rows = report["rows"]
    labels = list(report["binaries"])
    base = labels[0]
    by = {((r["case"], r["encoder"], r["frame"], r["repeat"]), r["label"]): r for r in rows}
    out = {}
    for label in labels[1:]:
        for frame in ("raw", "gzip"):
            for metric in ("cycles", "instructions"):
                ratios, per_case = [], {}
                for (key, l), r in by.items():
                    if l != label or key[2] != frame:
                        continue
                    ratio = by[(key, base)][metric] / r[metric]
                    ratios.append(ratio)
                    per_case.setdefault(key[0], []).append(ratio)
                if ratios:
                    out[f"{label}/{frame}/{metric}"] = {
                        "median_reduction": statistics.median(ratios) - 1,
                        "per_case": {c: statistics.median(v) - 1 for c, v in sorted(per_case.items())},
                    }
    pooled = {}
    for label in labels:
        for frame in ("raw", "gzip"):
            sel = [r for r in rows if r["label"] == label and r["frame"] == frame]
            if sel:
                work = sum(r["calls"] * max(r["bytes"], 1) for r in sel)
                pooled[f"{label}/{frame}"] = {
                    "cycles_per_byte": sum(r["cycles"] for r in sel) / work,
                    "instructions_per_byte": sum(r["instructions"] for r in sel) / work,
                }
    return {"base": base, "ratios": out, "pooled": pooled}

def paired(rows, a="candidate", b="baseline"):
    ns = {(r["case"], r["frame"], r["encoder"], r["session"], r["method"]): r["decode_ns"]
          for r in rows}
    out = {}
    for frame in ("raw", "gzip"):
        ratios = {}
        for (case, f, encoder, session, method), value in ns.items():
            if f == frame and method == a and (case, f, encoder, session, b) in ns:
                ratios.setdefault(case, []).append(ns[(case, f, encoder, session, b)] / value)
        every = [x for values in ratios.values() for x in values]
        if every:
            out[frame] = {
                "median_paired_speedup": statistics.median(every) - 1,
                "per_case_median_speedup": {c: statistics.median(v) - 1 for c, v in ratios.items()},
            }
    return out

def pooled_mb_s(rows):
    out = {}
    for frame in ("raw", "gzip"):
        ns, by = {}, {}
        for r in rows:
            if r["frame"] == frame:
                ns[r["method"]] = ns.get(r["method"], 0) + r["decode_ns"]
                by[r["method"]] = by.get(r["method"], 0) + r["raw_bytes"]
        out[frame] = {m: round(by[m] / ns[m] * 1e3, 1) for m in sorted(ns)}
    return out


def validate_report(report):
    cases = {c["name"]: c for c in report["corpus_manifest"]["cases"]}
    if not cases or len(cases) != len(report["corpus_manifest"]["cases"]):
        raise ValueError("invalid corpus roster")
    if (set(report["methods"]) != METHODS or report["sessions"] < 2
            or report["context"] != "reuse-state-output" or not report["timer"].startswith("batched")):
        raise ValueError("wrong methods, context or timer")
    expected = {(c, f, e, s, m) for c in cases for f in ("raw", "gzip")
                for e in ("zlib", "zlib-ng", "libdeflate") for s in range(report["sessions"]) for m in METHODS}
    seen, packets = set(), {}
    for r in report["rows"]:
        key = tuple(r[k] for k in ("case", "frame", "encoder", "session", "method"))
        if key not in expected or key in seen:
            raise ValueError("duplicate or unexpected timing row")
        seen.add(key)
        case = cases[r["case"]]
        if (not math.isfinite(r["decode_ns"]) or r["decode_ns"] <= 0 or r["batch_calls"] < 1
                or r["raw_sha256"] != case["sha256"] or r["raw_bytes"] != case["bytes"]):
            raise ValueError("invalid timing or corpus hash")
        if packets.setdefault(key[:3], r["packet_sha256"]) != r["packet_sha256"]:
            raise ValueError("packet changed between samples")
    if seen != expected:
        raise ValueError("missing timing rows")
    if not equivalent(report["summary"], summarize(report["rows"])):
        raise ValueError("throughput summary does not reproduce")


def validate_receipt(receipt):
    if set(receipt["hosts"]) != {"arm64", "x86-64"}:
        raise ValueError("both architectures are required")
    verification = receipt["verification"]
    if len(verification["arm64_fuzz_runs"]) != 10 or verification["x86_accel_fuzz_runs"] < 1:
        raise ValueError("missing completed fuzz targets")
    for checks in verification["malformed_memory"].values():
        if checks["disagreements"] or any(not d["agrees"] for r in checks["malformed"] for d in r["decoders"].values()):
            raise ValueError("malformed-input disagreement")
    if verification["packaging"]["status"] != "archive consumers passed; nothing published":
        raise ValueError("package consumers did not pass")
    hashes = {p: hashlib.sha256(s.encode()).hexdigest() for p, s in receipt["candidate_sources"].items()}
    for host, data in receipt["hosts"].items():
        if set(data["timed"]) != set(RUNS):
            raise ValueError(f"missing runs: {host}")
        for name, r in data["timed"].items():
            validate_report(r)
            if not equivalent(paired(r["rows"]), data["paired"][name]) or not equivalent(pooled_mb_s(r["rows"]), data["pooled"][name]):
                raise ValueError(f"analysis does not reproduce: {host}/{name}")
            if any(r["source_sha256"].get(p) != h for p, h in hashes.items()):
                raise ValueError(f"source snapshot differs: {host}/{name}")
            if name.startswith("aa-") and r["methods"]["candidate"]["sha256"] != r["methods"]["baseline"]["sha256"]:
                raise ValueError("A/A workers differ")
        expected = {f"count-{i}-{c}" for i in ("core", "accel") for c in ("dev", "small")}
        if set(data["counters"]) != expected:
            raise ValueError("missing counter screens")
        for name, screen in data["counters"].items():
            if not equivalent(counter_summary(screen["report"]), screen["summary"]):
                raise ValueError(f"counter summary does not reproduce: {host}/{name}")
            corpus = "small" if name.endswith("small") else "dev"
            cases = data["timed"][f"core-{corpus}"]["corpus_manifest"]["cases"]
            expected_rows = {(c["name"], f, e, r, l) for c in cases for f in ("raw", "gzip")
                             for e in ("zlib", "zlib-ng", "libdeflate") for r in range(3) for l in ("base", "candidate")}
            rows = screen["report"]["rows"]
            seen = {tuple(r[k] for k in ("case", "frame", "encoder", "repeat", "label")) for r in rows}
            if seen != expected_rows or len(seen) != len(rows):
                raise ValueError("incomplete or duplicate counter matrix")
            if any(r[k] <= 0 for r in rows for k in ("cycles", "instructions")):
                raise ValueError("nonpositive startup-adjusted counter")


def build(args):
    files = subprocess.check_output(["git", "-C", ROOT, "ls-files", "crates/deflate-core/src",
                                     "crates/deflate-accel/src"], text=True).splitlines()
    receipt = {
        "schema_version": 2, "study": "v17 completion: packed actions, table preparation, braided CRC",
        "base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "b8d0d31"], text=True).strip(),
        "candidate_sources": {p: (ROOT / p).read_text() for p in files},
        "final_source_diff": subprocess.check_output(["git", "-C", ROOT, "diff", "b8d0d31", "--", "crates/deflate-core"], text=True),
        "scope": "v11/v15 training diagnostics only; no validation or test source accessed",
        "provenance": "Fresh completion runs only. Historical exploratory ARM artifacts are missing; old x86 timing aborted.",
        "tools_sha256": {p: sha(ROOT / "scripts" / p) for p in ("archive_v17_libdeflate_gap.py", "library_v17_run.py",
                         "library_v17_corpus.py", "library_count_screen.py", "library_bench.py")},
        "checks": {p.name: p.read_text() for p in sorted(args.run_root.glob("*.log"))}, "hosts": {},
        "verification": {
            "arm64_fuzz_runs": [int(n) for n in re.findall(r"^Done (\d+) runs", (args.run_root / "fuzz.log").read_text(), re.M)],
            "x86_accel_fuzz_runs": int(re.search(r"^Done (\d+) runs", (args.run_root / "x86-validation/x86-fuzz.log").read_text(), re.M)[1]),
            "malformed_memory": {
                "arm64": json.loads((args.run_root / "arm64-checks/checks.json").read_text()),
                "x86-64": json.loads((args.run_root / "x86-validation/checks/checks.json").read_text()),
            },
            "packaging": json.loads((args.run_root / "package-smoke-final/receipt.json").read_text()),
        },
    }
    for host, directory in (("arm64", args.run_root / "arm64"), ("x86-64", args.run_root / "x86")):
        timed = {n: json.loads((directory / n / "report.json").read_text()) for n in RUNS}
        counters = {}
        for impl in ("core", "accel"):
            for corpus in ("dev", "small"):
                name = f"count-{impl}-{corpus}"
                report = json.loads((directory / f"{name}.json").read_text())
                counters[name] = {"report": report, "summary": counter_summary(report)}
        receipt["hosts"][host] = {"timed": timed, "paired": {n: paired(r["rows"]) for n, r in timed.items()},
                                  "pooled": {n: pooled_mb_s(r["rows"]) for n, r in timed.items()}, "counters": counters,
                                  "runner": json.loads((directory / "run.json").read_text())}
    validate_receipt(receipt)
    args.output.write_bytes(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    print(f"wrote {args.output} ({args.output.stat().st_size} bytes)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", type=Path, default=ROOT / "target/library-v17")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        validate_receipt(json.loads(gzip.decompress(args.output.read_bytes())))
        print("v17 receipt: both architectures, complete matrices and all summaries reproduce")
    else:
        build(args)


if __name__ == "__main__":
    main()
