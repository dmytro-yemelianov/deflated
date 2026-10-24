#!/usr/bin/env python3
"""Sample frozen v18 x86 decoder workers with current, hash-bound source maps."""
import argparse
import collections
import json
from pathlib import Path
import re
import subprocess

from library_x86_counters import load_segments, out, sha, worker_call

SOURCES = {"block.rs": "f85dfa8dd4293286deb10feb67be0381aefb42c20c232b5444e3567da6e85f35",
           "decode_table.rs": "9d0f1620aeed85e88817448629c724a7ffa122b766d4a80d3a1b3179f0e29912"}
BLOCK = [(171, 211, "batch setup / resize / scalar fallback"),
         (217, 251, "batch setup"), (252, 252, "batch bounds"),
         (258, 261, "bit refill"), (262, 262, "literal/match dispatch"),
         (265, 287, "literal path"), (289, 304, "end / subtable dispatch"),
         (307, 316, "length/distance decode"), (319, 319, "next-action lookup"),
         (320, 323, "match commit / batch exit"), (329, 349, "word match copy"),
         (350, 372, "small-distance copy"), (375, 470, "scalar token / tail")]


def category(chain):
    for function, location in chain:
        m = re.match(r"^(.*?):(\d+)(?:\s.*)?$", location)
        if not m:
            continue
        name, line = Path(m[1]).name, int(m[2])
        if name == "decode_table.rs":
            if line == 103:
                return "match-value extraction"
            if line == 262:
                return "table lookup"
            if 264 <= line <= 268:
                return "long-code lookup"
            if 20 <= line <= 39:
                return "action-field extraction"
            return "table construction / scalar decode"
        if name == "block.rs":
            return next((label for low, high, label in BLOCK if low <= line <= high), "other block code")
        if name in ("bitstream.rs", "huffman.rs", "inflate.rs", "gzip.rs", "crc32.rs", "lz77.rs"):
            return name[:-3]
    return "no mapped core source"


def parse_samples(raw):
    maps, counts = {}, collections.Counter()
    for line in raw.splitlines():
        m = re.search(r"PERF_RECORD_MMAP2? \d+/\d+: \[(0x[0-9a-f]+)\((0x[0-9a-f]+)\) @ (0x[0-9a-f]+|0) .*?\]: [rwxps-]+ (\S+)", line)
        if m:
            maps.setdefault(m[4], []).append(tuple(int(m[i], 16) for i in (1, 2, 3)))
            continue
        m = re.match(r"\s*([0-9a-f]+) \((.*)\)", line)
        if m:
            counts[m[2], int(m[1], 16)] += 1
    return maps, counts


def resolve(binary, addresses):
    raw = out(["addr2line", "-i", "-f", "-C", "-a", "-e", binary, *map(hex, addresses)]).splitlines()
    chains, current, i = {}, None, 0
    while i < len(raw):
        if raw[i].startswith("0x"):
            current = int(raw[i], 16)
            chains[current] = []
            i += 1
        else:
            chains[current].append([raw[i], raw[i + 1]])
            i += 2
    return chains


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--codec", choices=("core", "zlib-ng", "libdeflate"), required=True)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cpu", default="1")
    parser.add_argument("--event", default="cycles:u")
    parser.add_argument("--minimum-ns", type=int, default=3_000_000_000)
    parser.add_argument("--frequency", type=int, default=4999)
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    actual = {p: sha(args.source_root / "crates/deflate-core/src" / p) for p in SOURCES}
    if actual != SOURCES:
        raise ValueError("profile source map does not match frozen v18")
    args.out.mkdir(parents=True, exist_ok=False)
    before = sha(args.binary)
    command = worker_call(args.binary, args.codec, "context-batched", "raw", args.packet.resolve(),
                          args.out.resolve() / "decoded", args.minimum_ns, args.expected.stat().st_size)
    perf_command = ["taskset", "-c", args.cpu, "perf", "record", "-q", "-F", str(args.frequency),
                    "-e", args.event, "-o", args.out / "perf.data", "--", *command]
    proc = subprocess.run([str(x) for x in perf_command], capture_output=True, text=True, check=True)
    sample = json.loads(proc.stdout)
    if (sha(args.out / "decoded") != sha(args.expected) or sha(args.binary) != before
            or sample["decode_ns"] * sample["decode_iterations"] < args.minimum_ns * .999):
        raise ValueError("profile decode or freeze failed")
    raw = out(["perf", "script", "-i", args.out / "perf.data", "--show-mmap-events", "-F", "ip,dso"])
    (args.out / "samples.txt").write_text(raw)
    maps, counts = parse_samples(raw)
    dso = collections.Counter()
    for (name, ip), count in counts.items():
        dso[name] += count
    translated = collections.Counter()
    segments = load_segments(args.binary)
    for (name, ip), count in counts.items():
        if name != str(args.binary):
            continue
        found = []
        for start, length, offset in maps.get(name, []):
            if start <= ip < start + length:
                file_offset = ip - start + offset
                found.extend(file_offset - so + va for so, va, size in segments if so <= file_offset < so + size)
        if len(found) != 1:
            raise ValueError("ambiguous or missing sample translation")
        translated[found[0]] += count
    chains = resolve(args.binary, sorted(translated)) if translated else {}
    pcs = [{"vaddr": hex(address), "samples": count, "chain": chains[address],
            "category": category(chains[address])} for address, count in sorted(translated.items())]
    categories, functions = collections.Counter(), collections.Counter()
    for pc in pcs:
        categories[pc["category"]] += pc["samples"]
        functions[pc["chain"][-1][0] if pc["chain"] else "unknown"] += pc["samples"]
    report = {"binary": str(args.binary), "binary_sha256": before, "codec": args.codec,
              "source_sha256": actual, "packet_sha256": sha(args.packet), "expected_sha256": sha(args.expected),
              "event": args.event, "command": [str(x) for x in perf_command], "sample": sample,
              "samples": sum(dso.values()), "binary_samples": sum(translated.values()),
              "dso_counts": dict(dso), "category_counts": dict(categories), "function_counts": dict(functions),
              "pcs": pcs, "segments": segments, "mmaps": maps,
              "perf_stderr": proc.stderr, "controller_sha256": sha(Path(__file__))}
    if args.codec != "core":
        report["native_symbols"] = out(["perf", "report", "-i", args.out / "perf.data", "--stdio",
                                        "--sort", "dso,symbol", "--percent-limit", "0.5", "-g", "none"])
    (args.out / "profile.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"samples": report["samples"], "categories": categories, "dso": dso}))


if __name__ == "__main__":
    main()
