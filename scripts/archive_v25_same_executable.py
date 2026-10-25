#!/usr/bin/env python3
"""Archive/replay the v25 same-executable diagnostic, without promotion claims."""
import argparse
import collections
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import re

from archive_v17_libdeflate_gap import equivalent
from library_bench import source_snapshot
from library_v25_generate import BASE, function
from library_v25_assembly import normalize as normalize_assembly

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "scripts/reports/library-decode-v25-same-executable.json.gz"
TOOLS = ("scripts/library_v25_generate.py", "scripts/library_v25_run.py",
         "tools/library-mode-probe/main.rs", "tools/library-mode-probe/core_support.rs")
INPUTS = {"arm": "library-decode-v22-isolated-reuse.json.gz", "x86": "library-decode-v24-specialized-fallthrough.json.gz"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def input_packets(arch):
    path = ROOT / "scripts/reports" / INPUTS[arch]
    r = json.loads(gzip.decompress(path.read_bytes()))
    report = r["hosts"]["arm"]["final"]["reports"]["core-reuse-dev"] if arch == "arm" else r["screens"]["core"]["report"]
    return {"archive": INPUTS[arch], "sha256": digest(path.read_bytes()),
            "packets": {row["case"] + "." + row["encoder"]: {k: row[k] for k in
                        ("raw_bytes", "raw_sha256", "packet_sha256", "packed_bytes")}
                        for row in report["rows"] if row["frame"] == "raw"}}


def analyze(report):
    out = {}
    for backend in sorted({r["backend"] for r in report["rows"]}):
        out[backend] = {}
        for comparison in ("aa", "ab"):
            rows = [r for r in report["rows"] if r["backend"] == backend and r["comparison"] == comparison]
            by = {(r["case"], r["encoder"], r["session"], r["arm"]): r for r in rows}
            values = []
            for (case, encoder, session, arm), left in by.items():
                if arm != "left":
                    continue
                right = by[case, encoder, session, "right"]
                values.append((case, session, "left-first" if left["ordinal"] < right["ordinal"] else "right-first",
                               left["ns_per_call"] / right["ns_per_call"] - 1))
            out[backend][comparison] = {"median_paired_speedup": statistics.median(v[3] for v in values),
                "per_case": {c: statistics.median(v[3] for v in values if v[0] == c) for c in sorted({v[0] for v in values})},
                "per_session": {str(s): statistics.median(v[3] for v in values if v[1] == s) for s in range(8)},
                "by_order": {o: statistics.median(v[3] for v in values if v[2] == o) for o in ("left-first", "right-first")}}
    return out


def compact(text):
    return " ".join(text.split())


def validate_sources(report, templates):
    sources = report["generated_sources"]
    if {n: digest(s.encode()) for n, s in sources.items()} != report["generated"]["files"]:
        raise ValueError("generated source hash changed")
    if report["tool_sha256"] != {n: digest(s.encode()) for n, s in templates.items()}:
        raise ValueError("diagnostic template binding changed")
    if (report["generated"]["base_commit"] != subprocess.check_output(["git", "-C", ROOT, "rev-parse", BASE], text=True).strip()
            or report["generated"]["v24_receipt_sha256"] != digest((ROOT / "scripts/reports/library-decode-v24-specialized-fallthrough.json.gz").read_bytes())):
        raise ValueError("generator source provenance changed")
    original = {}
    paths = subprocess.check_output(["git", "-C", ROOT, "ls-tree", "-r", "--name-only", BASE, "crates/deflate-core/src"], text=True).splitlines()
    for p in paths:
        text = subprocess.check_output(["git", "-C", ROOT, "show", f"{BASE}:{p}"], text=True)
        original[Path(p).name] = text
        actual = sources["core/src/" + Path(p).name]
        if p.endswith("/block.rs"):
            actual = actual.split('#[path = "mode_probe.rs"]')[0]
        elif p.endswith("/lib.rs"):
            actual = actual.split("pub use block::probe::Workspace;")[0]
        if actual.rstrip() != text.rstrip():
            raise ValueError("probe baseline source changed")
    mode = sources["core/src/mode_probe.rs"]
    for name in ("pub fn decode<", "pub fn check_state<", "fn batch<"):
        if compact(function(mode, name)) != compact(function(templates["tools/library-mode-probe/core_support.rs"], name)):
            raise ValueError("shared-workspace template changed")
    for old_name, new_name, fall in (("decode_tokens", "tokens_legacy", "true"),
                                     ("decode_tokens_initialized", "tokens_initialized", "false")):
        actual = function(mode, "fn " + new_name + "<")
        actual = re.sub(r"fn " + new_name + r"<\s*const NEW:\s*bool,\s*", "pub(crate) fn " + old_name + "<", actual, count=1)
        actual = actual.replace("batch::<NEW, " + fall + ", _, _>(", "decode_batch(")
        if compact(actual) != compact(function(original["block.rs"], "pub(crate) fn " + old_name + "<")):
            raise ValueError("token driver differs beyond batch selection")
    for old_name, new_name in (("decode_reusing", "blocks_legacy"), ("decode_initialized", "blocks_initialized")):
        actual = function(mode, "fn " + new_name + "<")
        prefix = "pub(crate) fn " if old_name == "decode_reusing" else "fn "
        actual = actual.replace("fn " + new_name + "<const NEW: bool>(", prefix + old_name + "(", 1)
        actual = actual.replace("tokens_legacy::<NEW, _, _>(", "decode_tokens(")
        actual = actual.replace("tokens_initialized::<NEW, _, _>(", "crate::block::decode_tokens_initialized(")
        if compact(actual) != compact(function(original["inflate.rs"], prefix + old_name + "(")):
            raise ValueError("block driver differs beyond batch selection")
    candidate = json.loads(gzip.decompress((ROOT / "scripts/reports/library-decode-v24-specialized-fallthrough.json.gz").read_bytes()))
    old = function(candidate["candidate_sources"]["crates/deflate-core/src/block.rs"], "fn decode_batch<const FALLTHROUGH:")
    actual = function(mode, "pub(super) fn decode_batch<const FALLTHROUGH:").replace("pub(super) ", "", 1)
    if compact(old) != compact(actual):
        raise ValueError("candidate batch differs from v24")
    if sources["src/main.rs"] != templates["tools/library-mode-probe/main.rs"]:
        raise ValueError("probe worker template changed")


def validate_host(arch, report, pins):
    if not report.get("finished_utc") or len(report["checks"]) != 17 or len(report["runs"]) != 12:
        raise ValueError("incomplete checks or timed runs")
    if {r["name"] for r in report["runs"]} != set(pins["packets"]):
        raise ValueError("incomplete/duplicate timed packet roster")
    if not report["rustc"].startswith("rustc 1.88.0 ") or report["cpu"] != (1 if arch == "x86" else None):
        raise ValueError("wrong toolchain/affinity metadata")
    capabilities = {json.loads(c["stdout"])["backends"] for c in report["checks"] if c["status"] == 0}
    if capabilities != {2 if arch == "arm" else 3}:
        raise ValueError("missing checked backend")
    if any(c["status"] or json.loads(c["stdout"])["checks"] <= 0 for c in report["checks"]):
        raise ValueError("failed scalar correspondence check")
    if len({c["command"][-4] for c in [*report["checks"], *report["runs"]]}) != 1:
        raise ValueError("more than one executable used")
    checks = {c["name"]: c for c in report["checks"]}
    if set(checks) != set(pins["packets"]) | {"synthetic-"+s for s in ("stored", "fixed", "dynamic", "mixed", "invalid-distance")}:
        raise ValueError("wrong correctness roster")
    combined = []
    for run in report["runs"]:
        if run["status"] or run["name"] not in pins["packets"]:
            raise ValueError("failed/unexpected packet run")
        pin = pins["packets"][run["name"]]
        for k in ("raw_bytes", "raw_sha256", "packet_sha256"):
            if run[k] != pin[k] or checks[run["name"]][k] != pin[k]:
                raise ValueError("packet/body binding changed")
        if run["packet_bytes"] != pin["packed_bytes"]:
            raise ValueError("packet length changed")
        case, encoder = run["name"].split(".")
        rows = [json.loads(line) for line in run["stdout"].splitlines()]
        backends = ["portable-legacy"]
        if run["raw_bytes"] >= 8192 and run["packet_bytes"] >= 64:
            backends.append("portable-initialized")
        if arch == "x86":
            backends.append("bmi-legacy")
        expected = []
        for session in range(8):
            for index in range(len(backends)):
                backend = backends[(index+session) % len(backends)]
                for pair_index in range(2):
                    comparison = "ab" if (pair_index+session) % 2 else "aa"
                    for pos in range(2):
                        arm = "right" if (pos+session//2) % 2 else "left"
                        expected.append((backend, session, comparison, arm))
        if [tuple(r[k] for k in ("backend", "session", "comparison", "arm")) for r in rows] != expected:
            raise ValueError("missing/unbalanced mode order")
        pointers = {tuple(r[k] for k in ("workspace_address", "input_address", "output_address")) for r in rows}
        if len(pointers) != 1 or any(x <= 0 for x in next(iter(pointers))):
            raise ValueError("workspace/input/output are not shared")
        funcs = collections.defaultdict(set)
        previous_end = 0
        for ordinal, r in enumerate(rows):
            if (r["ordinal"] != ordinal or r["elapsed_ns"] < 100_000_000 or r["iterations"] <= 0
                    or r["batch_calls"] != max(1, min(65536, (8 << 20) // run["raw_bytes"]))
                    or r["function_address"] <= 0
                    or r["iterations"] % r["batch_calls"] or not r["verified"]
                    or not math.isfinite(r["ns_per_call"]) or r["ns_per_call"] <= 0
                    or not equivalent(r["ns_per_call"], r["elapsed_ns"] / r["iterations"])
                    or r["begin_ns"] < previous_end):
                raise ValueError("invalid timer/iteration/verification record")
            previous_end = r["begin_ns"] + r["elapsed_ns"]
            key = r["backend"], "new" if r["comparison"] == "ab" and r["arm"] == "right" else "old"
            funcs[key].add(r["function_address"])
            combined.append({**r, "case": case, "encoder": encoder,
                             "packet_sha256": run["packet_sha256"], "raw_sha256": run["raw_sha256"]})
        if set(funcs) != {(b, m) for b in backends for m in ("old", "new")} or any(len(v) != 1 for v in funcs.values()):
            raise ValueError("A/A alias or entry address changed")
        if arch == "x86" and any(c["command"][:3] != ["taskset", "-c", "1"] for c in [*report["checks"], run]):
            raise ValueError("missing CPU affinity")
    if combined != report["rows"]:
        raise ValueError("flattened observations differ from original worker output")


def validate(receipt):
    if receipt["production_changed"] or set(receipt["hosts"]) != {"arm", "x86"}:
        raise ValueError("wrong production/host scope")
    for p, value in receipt["production_source_sha256"].items():
        if digest(subprocess.check_output(["git", "-C", ROOT, "show", f"{BASE}:{p}"])) != value:
            raise ValueError("production source changed")
    v24 = json.loads(gzip.decompress((ROOT / "scripts/reports/library-decode-v24-specialized-fallthrough.json.gz").read_bytes()))
    if receipt["production_source_sha256"] != v24["restored_source_sha256"]:
        raise ValueError("incomplete production source roster")
    for arch, report in receipt["hosts"].items():
        pins = input_packets(arch)
        if receipt["input_pins"][arch] != pins:
            raise ValueError("historical input pins changed")
        validate_sources(report, receipt["templates"])
        validate_host(arch, report, pins)
        if not equivalent(receipt["analysis"][arch], analyze(report)):
            raise ValueError("paired analysis does not reproduce")
    if receipt["hosts"]["arm"]["generated"]["files"] != receipt["hosts"]["x86"]["generated"]["files"]:
        raise ValueError("hosts did not compile identical generated source")
    assembly = receipt["assembly_x86"]
    if assembly["binary_sha256"] != receipt["hosts"]["x86"]["binary_sha256"]:
        raise ValueError("assembly binary differs from timed executable")
    anchor = next(r for r in receipt["hosts"]["x86"]["runs"] if r["name"] == assembly["anchor_run"])
    observed = {}
    for row in map(json.loads, anchor["stdout"].splitlines()):
        role = row["backend"] + (".new" if row["comparison"] == "ab" and row["arm"] == "right" else ".old")
        observed[role] = row["function_address"]
    if set(observed) != set(assembly["functions"]):
        raise ValueError("incomplete assembly entry roster")
    for role, item in assembly["functions"].items():
        if (item["runtime_address"] != observed[role] or item["runtime_address"] - item["static_address"] != assembly["load_bias"]
                or item["ops"] != normalize_assembly(item["raw"])
                or f'{item["static_address"]:016x} <{item["symbol"]}>:' not in item["raw"]
                or not re.search(rf'(?m)^{item["static_address"]:016x} [tT] {re.escape(item["symbol"])}$', assembly["raw_nm"])):
            raise ValueError("function pointer/assembly binding changed")
        for name, callee in item["callees"].items():
            if (f'call   {callee["static_address"]:x} <{name}>' not in item["raw"]
                    or f'{callee["static_address"]:016x} <{name}>:' not in callee["raw"]
                    or callee["ops"] != normalize_assembly(callee["raw"])):
                raise ValueError("outlined callee binding changed")
    comparisons = {}
    for backend in {r["backend"] for r in receipt["hosts"]["x86"]["rows"]}:
        old, new = (assembly["functions"][backend+suffix] for suffix in (".old", ".new"))
        c = {"old_instructions": len(old["ops"]), "new_instructions": len(new["ops"]), "equal": old["ops"] == new["ops"]}
        if old["callees"] or new["callees"]:
            if len(old["callees"]) != 1 or len(new["callees"]) != 1:
                raise ValueError("incomplete outlined callee pair")
            a, b = next(iter(old["callees"].values())), next(iter(new["callees"].values()))
            c.update(old_callee_instructions=len(a["ops"]), new_callee_instructions=len(b["ops"]), callee_equal=a["ops"] == b["ops"])
        comparisons[backend] = c
    if comparisons != assembly["comparison"]:
        raise ValueError("assembly comparison does not reproduce")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT / "target/library-v25")
    p.add_argument("--output", type=Path, default=OUTPUT)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    if args.check:
        receipt = json.loads(gzip.decompress(args.output.read_bytes()))
    else:
        hosts = {"arm": json.loads((args.root / "arm/report.json").read_text()),
                 "x86": json.loads((args.root / "x86-report.json").read_text())}
        receipt = {"schema_version": 1, "study": "v25 same-executable mode diagnostic; no promotion",
                   "production_changed": False, "production_source_sha256": source_snapshot(),
                   "plan": (ROOT / "docs/library-decode-v25-plan.md").read_text(),
                   "templates": {n: (ROOT / n).read_text() for n in TOOLS}, "hosts": hosts,
                   "assembly_x86": json.loads((args.root / "assembly-x86-with-callees.json").read_text()),
                   "tool_sources": {n: (ROOT / n).read_text() for n in
                                    ("scripts/archive_v25_same_executable.py", "scripts/library_v25_assembly.py",
                                     "scripts/test_library_v25.py")},
                   "input_pins": {a: input_packets(a) for a in hosts}, "analysis": {a: analyze(r) for a, r in hosts.items()},
                   "logs": {f.name: f.read_text() for f in args.root.glob("*.log")}}
    validate(receipt)
    if not args.check:
        with args.output.open("xb") as output:
            output.write(gzip.compress(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode(), mtime=0))
    print("v25 receipt: same executable/workspace/address controls, balanced paired observations; production unchanged")


if __name__ == "__main__":
    main()
