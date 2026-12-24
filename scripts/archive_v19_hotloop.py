#!/usr/bin/env python3
"""Archive and replay the four rejected v19 x86 development screens."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess

from archive_v17_libdeflate_gap import counter_summary, equivalent, paired, pooled_mb_s, validate_report
from library_bench import source_snapshot
from library_branch_screen import METRICS, parse, summarize as branch_summary

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v19-hotloop.json.gz"
VARIANTS = ("pairs", "branch", "short-length", "short-copy")
BRANCH_LABELS = {"base": "base", "pairs": "pairs", "branch": "branch", "length": "short-length", "copy": "short-copy"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def analysis(report):
    pooled = pooled_mb_s(report["rows"])
    times = {m: sum(r["decode_ns"] for r in report["rows"] if r["frame"] == "raw" and r["method"] == m)
             for m in ("baseline", "candidate")}
    return {"paired": paired(report["rows"]), "pooled": pooled,
            "raw_pooled_speedup": times["baseline"] / times["candidate"] - 1}


def validate(receipt):
    if set(receipt["screens"]) != set(VARIANTS) or receipt["production_changed"]:
        raise ValueError("wrong negative-screen roster")
    for label, item in receipt["screens"].items():
        r = item["report"]
        validate_report(r)
        if (r["sessions"] != 3 or r["minimum_ns"] != 50_000_000
                or any(row["decode_ns"] * row["decode_iterations"] < 50_000_000 * .999 for row in r["rows"])
                or {c["name"] for c in r["corpus_manifest"]["cases"]} != {"go", "inter", "otel", "vega-weather"}
                or not equivalent(item["analysis"], analysis(r))):
            raise ValueError("altered screen analysis")
        a = item["analysis"]
        if a["paired"]["raw"]["median_paired_speedup"] >= .02 or a["raw_pooled_speedup"] >= .03:
            raise ValueError("a candidate cleared the declared raw screen")
        sources = {p: digest(s.encode()) for p, s in receipt["sources"][label].items()}
        if sources != r["source_sha256"]:
            raise ValueError("candidate sources differ from timed sources")
        for method, binary in (("candidate", label), ("baseline", "base")):
            if r["methods"][method]["sha256"] != receipt["binaries"][binary]["library_decode_reuse"]:
                raise ValueError("timed binary binding changed")
        counter = item["counter"]
        cases = {c["name"] for c in r["corpus_manifest"]["cases"]}
        expected = {(c, f, e, n, l) for c in cases for f in ("raw", "gzip")
                    for e in ("zlib", "zlib-ng", "libdeflate") for n in range(3) for l in counter["binaries"]}
        rows = counter["rows"]
        seen = {tuple(row[k] for k in ("case", "frame", "encoder", "repeat", "label")) for row in rows}
        if len(counter["binaries"]) != 2 or seen != expected or len(rows) != len(expected):
            raise ValueError("incomplete fixed-work counter matrix")
        if any(row[m] <= 0 for row in rows for m in ("cycles", "instructions")):
            raise ValueError("invalid fixed-work counter")
        if not equivalent(counter_summary(counter), item["counter_summary"]):
            raise ValueError("counter summary changed")
    if set(receipt["controls"]) != {"aa-dev", "aa-dev-pinned"} or receipt["control_used"] != "aa-dev-pinned":
        raise ValueError("wrong A/A control selection")
    for r in receipt["controls"].values():
        validate_report(r)
        if (r["sessions"] != 2 or r["minimum_ns"] != 20_000_000
                or r["methods"]["candidate"]["sha256"] != r["methods"]["baseline"]["sha256"]):
            raise ValueError("A/A control differs")
        if r["methods"]["candidate"]["sha256"] != receipt["binaries"]["base"]["library_decode_reuse"]:
            raise ValueError("A/A is not the declared baseline")
    b = receipt["branches"]
    expected = {(c, n, l) for c in ("go", "inter") for n in range(3) for l in BRANCH_LABELS}
    seen = {(r["case"], r["repeat"], r["label"]) for r in b["rows"]}
    if seen != expected or len(b["rows"]) != len(expected) or len(b["observations"]) != len(expected) * 2:
        raise ValueError("incomplete branch matrix")
    for label, source in BRANCH_LABELS.items():
        if b["binaries"][label]["sha256"] != receipt["binaries"][source]["decode_count"]:
            raise ValueError("branch binary binding changed")
    for row in b["rows"]:
        size = b["inputs"][row["case"]]["bytes"]
        if row["calls"] != math.ceil(b["target_bytes"] / max(size, 1)):
            raise ValueError("branch work changed")
        packet = next(r for r in receipt["screens"]["short-copy"]["report"]["rows"]
                      if r["case"] == row["case"] and r["encoder"] == "zlib" and r["frame"] == "raw")
        if (b["inputs"][row["case"]]["packet_sha256"] != packet["packet_sha256"]
                or b["inputs"][row["case"]]["body_sha256"] != packet["raw_sha256"]
                or size != packet["raw_bytes"]):
            raise ValueError("branch corpus differs from timed corpus")
        obs = [o for o in b["observations"] if all(o[k] == row[k] for k in ("case", "repeat", "label"))]
        if sorted(o["calls"] for o in obs) != [0, row["calls"]]:
            raise ValueError("missing startup/full observation")
        zero, full = sorted(obs, key=lambda o: o["calls"])
        start, end = parse(zero["perf"]), parse(full["perf"])
        if any(end[m] - start[m] != row[m] or row[m] <= 0 for m in METRICS):
            raise ValueError("branch counters do not replay")
    if not equivalent(b["summary"], branch_summary(b)):
        raise ValueError("branch summary changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "target/library-v19")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        receipt = json.loads(gzip.decompress(args.output.read_bytes()))
    else:
        def read(name):
            return json.loads((args.root / name).read_text())
        receipt = {"schema_version": 1, "study": "v19 x86 hot-loop negative screen",
                   "base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "eed0a5c"], text=True).strip(),
                   "production_changed": False, "restored_source_sha256": source_snapshot(),
                   "plan": (ROOT / "docs/library-decode-v19-plan.md").read_text(),
                   "scope": "v11 four-file training pool only; no independent bodies or ARM measurements",
                   "sources": read("sources.json"), "binaries": read("binaries.json"), "host": read("host.json"),
                   "branches": read("branches.json"), "screens": {},
                   "controls": {n: read(n + "/report.json") for n in ("aa-dev", "aa-dev-pinned")},
                   "control_used": "aa-dev-pinned",
                   "patches": {p.name: p.read_text() for p in sorted(args.root.glob("*.patch"))},
                   "logs": {p.name: p.read_text() for p in sorted(args.root.glob("*.log"))},
                   "tool_sha256": {n: digest((ROOT / "scripts" / n).read_bytes()) for n in (
                       "archive_v19_hotloop.py", "library_branch_screen.py", "library_count_screen.py", "library_bench.py")}}
        if subprocess.check_output(["git", "-C", ROOT, "diff", "eed0a5c", "--", "crates/deflate-core", "crates/deflate-accel"]):
            raise ValueError("production source was not restored")
        for label in VARIANTS:
            r = read(label + "-dev/report.json")
            counter = read(label + "-count.json")
            receipt["screens"][label] = {"report": r, "analysis": analysis(r), "counter": counter,
                                         "counter_summary": counter_summary(counter)}
    validate(receipt)
    if not args.check:
        with args.output.open("xb") as output:
            output.write(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    print("v19 receipt: four rejected screens, complete counters, unchanged production source")


if __name__ == "__main__":
    main()
