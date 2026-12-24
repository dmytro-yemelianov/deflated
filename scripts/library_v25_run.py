#!/usr/bin/env python3
"""Run all v25 preflights, then balanced paired modes in one executable."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("probe", "packets", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--cpu", type=int)
    p.add_argument("--checks-only", action="store_true")
    args = p.parse_args()
    args.probe, args.packets, args.out = args.probe.resolve(), args.packets.resolve(), args.out.resolve()
    binary = args.probe / "target/release/library-mode-probe"
    generated = json.loads((args.probe / "generated.json").read_text())
    for name, expected in generated["files"].items():
        if sha(args.probe / name) != expected:
            raise ValueError("generated source changed")
    args.out.mkdir(parents=True, exist_ok=False)
    source = json.loads((args.packets / "report.json").read_text())
    cases = {c["name"]: c for c in source["corpus_manifest"]["cases"]}
    if set(cases) != {"go", "inter", "otel", "vega-weather"}:
        raise ValueError("only v11 training inputs are allowed")
    selected = {}
    for row in source["rows"]:
        if row["frame"] == "raw":
            if row["level"] != 6:
                raise ValueError("wrong encoder level")
            selected[row["case"], row["encoder"]] = row
    if set(selected) != {(c, e) for c in cases for e in ("zlib", "zlib-ng", "libdeflate")}:
        raise ValueError("incomplete encoder roster")
    receipt = {"schema_version": 1, "host": platform.platform(), "machine": platform.machine(),
               "cpu": args.cpu, "rustc": subprocess.check_output(["rustc", "-Vv"], text=True),
               "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "binary_sha256": sha(binary), "generated": generated,
               "generated_sources": {n: (args.probe / n).read_text() for n in generated["files"]},
               "source_report_sha256": sha(args.packets / "report.json"),
               "corpus_manifest": source["corpus_manifest"], "native_build": source["native_build"],
               "checks": [], "runs": [], "rows": []}
    receipt["tool_sha256"] = {n: sha(ROOT / n) for n in (
        "scripts/library_v25_generate.py", "scripts/library_v25_run.py",
        "tools/library-mode-probe/main.rs", "tools/library-mode-probe/core_support.rs")}

    def save():
        (args.out / "report.json").write_text(json.dumps(receipt, indent=2) + "\n")

    def run(mode, name, packet, body):
        command = [str(binary), mode, str(packet), str(body)]
        if args.cpu is not None:
            command = ["taskset", "-c", str(args.cpu), *command]
        log = args.out / (name + (".check" if mode == "--check" else ".measure") + ".jsonl")
        with log.open("w") as output:
            proc = subprocess.run(command, stdout=output, stderr=subprocess.PIPE, text=True)
        item = {"name": name, "command": command, "status": proc.returncode, "stderr": proc.stderr,
                "stdout": log.read_text(), "packet_sha256": sha(packet), "raw_sha256": sha(body),
                "raw_bytes": body.stat().st_size, "packet_bytes": packet.stat().st_size}
        receipt["checks" if mode == "--check" else "runs"].append(item)
        save()
        if proc.returncode:
            raise RuntimeError(f"{name} {mode} failed: {proc.stderr}")
        return item

    # Synthetic correspondence cases do not enter the timing roster.
    expected = bytes((i * 43 + i // 137) % 251 for i in range(12000))
    synthetic = args.out / "synthetic"
    synthetic.mkdir()
    body = synthetic / "expected"
    body.write_bytes(expected)
    for name, level, strategy in (("stored", 0, zlib.Z_DEFAULT_STRATEGY),
                                  ("fixed", 6, zlib.Z_FIXED), ("dynamic", 6, zlib.Z_DEFAULT_STRATEGY)):
        encoder = zlib.compressobj(level, wbits=-15, strategy=strategy)
        packet = synthetic / name
        packet.write_bytes(encoder.compress(expected) + encoder.flush())
        run("--check", "synthetic-" + name, packet, body)
    # Stored block followed by a fixed block: both must share produced history.
    packet = synthetic / "mixed"
    first = zlib.compressobj(0, wbits=-15)
    one = first.compress(expected) + first.flush()
    one = bytes([one[0] & 0xfe]) + one[1:]
    last = zlib.compressobj(6, wbits=-15, strategy=zlib.Z_FIXED)
    packet.write_bytes(one + last.compress(expected) + last.flush())
    doubled = synthetic / "doubled"
    doubled.write_bytes(expected * 2)
    run("--check", "synthetic-mixed", packet, doubled)
    packet = synthetic / "invalid-distance"
    packet.write_bytes(b"\x03\x02\x00" + bytes(128))
    empty = synthetic / "empty"
    empty.write_bytes(b"")
    run("--check", "synthetic-invalid-distance", packet, empty)
    for (case, encoder), row in sorted(selected.items()):
        packet = args.packets / f"{case}.{encoder}.raw"
        body = args.packets / f"{case}.raw"
        if sha(packet) != row["packet_sha256"] or sha(body) != row["raw_sha256"]:
            raise ValueError("source packet/body changed")
        reference = zlib.decompressobj(-15)
        if (reference.decompress(packet.read_bytes()) + reference.flush() != body.read_bytes()
                or not reference.eof or reference.unused_data):
            raise ValueError("source packet is not exact raw DEFLATE")
        run("--check", f"{case}.{encoder}", packet, body)
        print("checked", case, encoder, flush=True)
    if not args.checks_only:
        for (case, encoder), _ in sorted(selected.items()):
            item = run("--measure", f"{case}.{encoder}", args.packets / f"{case}.{encoder}.raw", args.packets / f"{case}.raw")
            rows = [json.loads(line) for line in item["stdout"].splitlines()]
            receipt["rows"].extend({**r, "case": case, "encoder": encoder,
                                    "packet_sha256": item["packet_sha256"], "raw_sha256": item["raw_sha256"]} for r in rows)
            print("measured", case, encoder, len(rows), flush=True)
            save()
    for name, expected in generated["files"].items():
        if sha(args.probe / name) != expected:
            raise ValueError("source changed during diagnostic")
    if sha(binary) != receipt["binary_sha256"]:
        raise ValueError("binary changed during diagnostic")
    if any(sha(ROOT / n) != value for n, value in receipt["tool_sha256"].items()):
        raise ValueError("diagnostic tool source changed")
    receipt["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    save()


if __name__ == "__main__":
    main()
