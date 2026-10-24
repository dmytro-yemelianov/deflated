#!/usr/bin/env python3
"""Replay the v20 frozen profiles, line controls and rejected distance trials."""
import argparse
import collections
import difflib
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess

from archive_v17_libdeflate_gap import RUNS, counter_summary, equivalent, paired, pooled_mb_s, validate_report
from library_decode_profile import SOURCES, category, parse_samples

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v20-profile.json.gz"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalize_asm(raw):
    ops = []
    for line in raw.splitlines():
        m = re.match(r"^\s*[0-9a-f]+:\s+(.*)", line)
        if m:
            op = re.sub(r"#.*", "", m[1]).strip()
            op = re.sub(r"\b[0-9a-f]+ <([^>]+)>", r"<\1>", op)
            ops.append(re.sub(r"0x[0-9a-f]+\(%rip\)", "RIP", op))
    return ops


def analyze(report):
    ns = {m: sum(r["decode_ns"] for r in report["rows"] if r["frame"] == "raw" and r["method"] == m)
          for m in ("candidate", "baseline")}
    return {"paired": paired(report["rows"]), "pooled": pooled_mb_s(report["rows"]),
            "raw_pooled_speedup": ns["baseline"] / ns["candidate"] - 1}


def validate_trial(report, sessions):
    validate_report(report)
    if (report["sessions"] != sessions or report["minimum_ns"] != 50_000_000
            or any(r["decode_ns"] * r["decode_iterations"] < 50_000_000 * .999 for r in report["rows"])):
        raise ValueError("wrong trial timer or session count")
    a = analyze(report)
    if a["paired"]["raw"]["median_paired_speedup"] >= .02 or (
            a["raw_pooled_speedup"] >= .03 and a["paired"]["raw"]["median_paired_speedup"] > 0):
        raise ValueError("a distance trial cleared the raw gate")


def validate_profile(item):
    r = item["report"]
    maps, counts = parse_samples(item["raw_samples"])
    if {name: [list(x) for x in entries] for name, entries in maps.items()} != r["mmaps"]:
        raise ValueError("published mmap records changed")
    dso = collections.Counter()
    translated = collections.Counter()
    for (name, ip), count in counts.items():
        dso[name] += count
        if name == r["binary"]:
            found = []
            for start, length, offset in maps.get(name, []):
                if start <= ip < start + length:
                    file_offset = ip - start + offset
                    found.extend(file_offset - so + va for so, va, size in r["segments"] if so <= file_offset < so + size)
            if len(found) != 1:
                raise ValueError("invalid ELF/sample translation")
            translated[found[0]] += count
    actual = {int(pc["vaddr"], 16): pc["samples"] for pc in r["pcs"]}
    if len(actual) != len(r["pcs"]) or actual != translated:
        raise ValueError("sampled PCs are incomplete or altered")
    if dict(dso) != r["dso_counts"] or sum(dso.values()) != r["samples"] or sum(translated.values()) != r["binary_samples"]:
        raise ValueError("sample totals changed")
    if r["samples"] <= 0 or r["source_sha256"] != SOURCES:
        raise ValueError("missing samples or wrong source map")
    cats, funcs = collections.Counter(), collections.Counter()
    for pc in r["pcs"]:
        c = category(pc["chain"])
        if pc["category"] != c:
            raise ValueError("source attribution changed")
        cats[c] += pc["samples"]
        funcs[pc["chain"][-1][0] if pc["chain"] else "unknown"] += pc["samples"]
    if dict(cats) != r["category_counts"] or dict(funcs) != r["function_counts"]:
        raise ValueError("profile summaries changed")
    if (r["command"][:3] != ["taskset", "-c", "1"]
            or r["sample"]["decode_ns"] * r["sample"]["decode_iterations"] < 3_000_000_000 * .999):
        raise ValueError("wrong profile affinity or duration")


def validate(receipt):
    expected = {f"stock-{i}-{c}-cycles" for i in ("core", "accel") for c in ("go", "inter")}
    expected |= {f"lines-{i}-{c}-{e}" for i in ("core", "accel") for c in ("go", "inter") for e in ("cycles", "branch", "l1")}
    expected |= {f"{i}-{c}-cycles" for i in ("zlib-ng", "libdeflate") for c in ("go", "inter")}
    if set(receipt["profiles"]) != expected or receipt["production_changed"]:
        raise ValueError("wrong profile roster or production verdict")
    if {p: digest(s.encode()) for p, s in receipt["profile_sources"].items()} != SOURCES:
        raise ValueError("frozen profile source changed")
    for label, item in receipt["profiles"].items():
        validate_profile(item)
        r = item["report"]
        event = {"cycles": "cycles:u", "branch": "br_misp_retired.all_branches:upp", "l1": "mem_load_retired.l1_miss:upp"}[label.rsplit("-", 1)[1]]
        if r["event"] != event or r["command"][r["command"].index("-e") + 1] != event:
            raise ValueError("sampled event mislabeled")
        if r["controller_sha256"] != digest(receipt["tool_sources"]["library_decode_profile.py"].encode()):
            raise ValueError("profile controller binding changed")
        case = "go" if "-go-" in label else "inter"
        control = receipt["line_controls"]["accel" if "accel" in label else "core"]
        packet = next(row for row in control["rows"] if row["case"] == case and row["frame"] == "raw" and row["encoder"] == "zlib")
        if r["packet_sha256"] != packet["packet_sha256"] or r["expected_sha256"] != packet["raw_sha256"]:
            raise ValueError("profile packets differ from controlled inputs")
        method = "candidate" if label.startswith("lines-") else "baseline"
        if label.startswith("zlib-ng-"): method = "zlib-ng"
        if label.startswith("libdeflate-"): method = "libdeflate"
        if r["binary_sha256"] != control["methods"][method]["sha256"]:
            raise ValueError("profile binary differs from control")
    for control in receipt["line_controls"].values():
        validate_report(control)
        if control["sessions"] != 3:
            raise ValueError("wrong line-control session count")
    for implementation, entry in receipt["profile_asm"].items():
        a, b = normalize_asm(entry["stock"]), normalize_asm(entry["lines"])
        name = "library_decode_reuse" + ("_accel" if implementation == "accel" else "")
        summary = next(x for x in receipt["code_comparison"][name] if x["function"] == entry["function"])
        if (not a or not b or len(a) != summary["stock_instructions"] or len(b) != summary["line_instructions"]
                or summary["exact_sequence"] != (a == b)
                or not equivalent(summary["matching_ratio"], difflib.SequenceMatcher(a=a, b=b, autojunk=False).ratio())):
            raise ValueError("stock/line instruction comparison changed")
    wide = receipt["masked"]
    if (len(wide["runner"]["runs"]) != 10 or not wide["runner"].get("finished_utc")
            or any(run["status"] != 0 for run in wide["runner"]["runs"])):
        raise ValueError("masked-entry runner did not complete")
    hashes = {p: digest(s.encode()) for p, s in receipt["masked_sources"].items()}
    if set(wide["timed"]) != set(RUNS):
        raise ValueError("incomplete masked-entry matrix")
    for name, r in wide["timed"].items():
        validate_report(r)
        if r["source_sha256"] != hashes:
            raise ValueError("masked-entry source changed")
        if name.startswith("aa-"):
            if r["sessions"] != 2 or r["methods"]["candidate"]["sha256"] != r["methods"]["baseline"]["sha256"]:
                raise ValueError("A/A control is not identical")
        else:
            if r["sessions"] != 5:
                raise ValueError("masked-entry final is incomplete")
            if name.endswith("dev"): validate_trial(r, 5)
        if not equivalent(wide["analysis"][name], analyze(r)):
            raise ValueError("masked-entry analysis changed")
        worker = "library_decode_reuse" + ("_accel" if name.startswith("accel-") else "")
        candidate = "base" if name.startswith("aa-") else "masked"
        if (r["methods"]["candidate"]["sha256"] != receipt["binaries"][candidate][worker]
                or r["methods"]["baseline"]["sha256"] != receipt["binaries"]["base"][worker]):
            raise ValueError("masked-entry binary binding changed")
    if set(wide["counters"]) != {f"count-{i}-{c}" for i in ("core", "accel") for c in ("dev", "small")}:
        raise ValueError("missing masked-entry counter screen")
    for name, r in wide["counters"].items():
        corpus = "small" if name.endswith("small") else "dev"
        cases = {c["name"] for c in wide["timed"]["core-" + corpus]["corpus_manifest"]["cases"]}
        expected_rows = {(c, f, e, n, l) for c in cases for f in ("raw", "gzip") for e in ("zlib", "zlib-ng", "libdeflate")
                         for n in range(3) for l in ("base", "candidate")}
        rows = r["report"]["rows"]
        keys = {tuple(row[k] for k in ("case", "frame", "encoder", "repeat", "label")) for row in rows}
        if keys != expected_rows or len(rows) != len(expected_rows):
            raise ValueError("incomplete masked-entry counter matrix")
        if any(row[m] <= 0 for row in rows for m in ("cycles", "instructions")):
            raise ValueError("nonpositive masked-entry counter")
        if not equivalent(r["summary"], counter_summary(r["report"])):
            raise ValueError("counter summary changed")
    root = receipt["root_view"]
    if set(root["timed"]) != {"core", "accel"} or set(root["code"]) != {"library_decode_reuse", "library_decode_reuse_accel"}:
        raise ValueError("incomplete root-view screen")
    hashes = {p: digest(s.encode()) for p, s in receipt["root_view_sources"].items()}
    for implementation, r in root["timed"].items():
        validate_trial(r, 3)
        if hashes != r["source_sha256"] or not equivalent(root["analysis"][implementation], analyze(r)):
            raise ValueError("root-view sources or analysis changed")
        worker = "library_decode_reuse" + ("_accel" if implementation == "accel" else "")
        if (r["methods"]["candidate"]["sha256"] != receipt["binaries"]["root-view"][worker]
                or r["methods"]["baseline"]["sha256"] != receipt["binaries"]["base"][worker]
                or root["code"][worker]["baseline_sha256"] != r["methods"]["baseline"]["sha256"]
                or root["code"][worker]["candidate_sha256"] != r["methods"]["candidate"]["sha256"]):
            raise ValueError("root-view binary/instruction binding changed")
    for entry in root["code"].values():
        a, b = normalize_asm(entry["baseline_asm"]), normalize_asm(entry["candidate_asm"])
        if not a or not b or entry["identical"] or a != entry["baseline_ops"] or b != entry["candidate_ops"] or entry["identical"] != (a == b):
            raise ValueError("root-view instruction comparison changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "target/library-v20")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        receipt = json.loads(gzip.decompress(args.output.read_bytes()))
    else:
        def read(name): return json.loads((args.root / name).read_text())
        timed = {n: read("screen-x86/" + n + "/report.json") for n in RUNS}
        counters = {}
        for n in (f"count-{i}-{c}" for i in ("core", "accel") for c in ("dev", "small")):
            r = read("screen-x86/" + n + ".json")
            counters[n] = {"report": r, "summary": counter_summary(r)}
        root_timed = {i: read(f"root-view-{i}-dev/report.json") for i in ("core", "accel")}
        receipt = {"schema_version": 1, "study": "v20 current-v18 profiles and rejected distance dependencies",
                   "base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "8e4ba6c"], text=True).strip(),
                   "production_changed": False, "plan": (ROOT / "docs/library-decode-v20-plan.md").read_text(),
                   "profile_sources": {p: subprocess.check_output(["git", "-C", ROOT, "show", "8e4ba6c:crates/deflate-core/src/" + p], text=True) for p in SOURCES},
                   "profiles": {p.parent.name: {"report": json.loads(p.read_text()), "raw_samples": (p.parent / "samples.txt").read_text()}
                                for p in sorted((args.root / "profiles").glob("*/profile.json"))},
                   "profile_asm": read("profile-asm.json"), "code_comparison": read("code-comparison.json"),
                   "line_controls": {i: read("line-control-" + i + "/report.json") for i in ("core", "accel")},
                   "masked": {"timed": timed, "analysis": {n: analyze(r) for n, r in timed.items()}, "counters": counters,
                              "runner": read("screen-x86/run.json")},
                   "masked_sources": read("masked-sources.json"), "root_view_sources": read("root-view-sources.json"),
                   "root_view": {"timed": root_timed, "analysis": {n: analyze(r) for n, r in root_timed.items()}, "code": read("root-view-code.json")},
                   "binaries": read("binaries.json"), "host": read("host.json"),
                   "patches": {p.name: p.read_text() for p in sorted(args.root.glob("*.patch"))},
                   "logs": {p.name: p.read_text() for p in sorted(args.root.glob("*.log"))},
                   "scope": "restored v11/v15 development pools only; no independent body acquired or tuned",
                   "tool_sources": {n: (ROOT / "scripts" / n).read_text() for n in ("library_decode_profile.py", "archive_v20_profile.py", "library_x86_counters.py")}}
        if subprocess.check_output(["git", "-C", ROOT, "diff", "8e4ba6c", "--", "crates/deflate-core", "crates/deflate-accel"]):
            raise ValueError("production sources were not restored")
    validate(receipt)
    if not args.check:
        with args.output.open("xb") as output:
            output.write(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    print("v20 receipt: 20 profiles, complete trial matrices, both candidates rejected; production unchanged")


if __name__ == "__main__":
    main()
