#!/usr/bin/env python3
"""Screen three small-root widths on the published TRAINING diagnostics.

The only edited source line is the private SmallLitTable alias. Preserve
patches/binaries per trial, hold source constant throughout each measurement,
and restore the initial alias afterward. No release-test body is accessed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source = ROOT / "crates/deflate-core/src/decode_table.rs"
    original = source.read_text()
    pattern = r"pub\(crate\) type SmallLitTable = PackedTable<\d+, false, true>;"
    if len(re.findall(pattern, original)) != 1:
        raise ValueError("expected exactly one private small-root alias")
    workers = ROOT / "target/library-v17/workers"
    corpora = ROOT / "target/library-v17/corpora"
    base = ROOT / "target/library-release/build/release/examples"
    commands = []

    def run(command, name):
        command = [str(x) for x in command]
        commands.append(command)
        with (out / f"{name}.log").open("w") as log:
            subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)

    def measure(name, candidate, baseline, corpus, sessions, minimum):
        run([sys.executable, ROOT / "scripts/library_bench.py", "measure", "--workers", workers,
             "--candidate", candidate, "--baseline", baseline, "--reuse", "--batched",
             "--corpus-manifest", corpora / f"{corpus}.json", "--sessions", sessions,
             "--minimum-ns", minimum, "--out", out / name, "--study", f"v18-{name}"], name)

    try:
        measure("aa-small", base / "library_decode_reuse", base / "library_decode_reuse", "small", 2, 20000000)
        for bits in (8, 9, 10):
            print(f"root{bits}: build and screen", flush=True)
            source.write_text(re.sub(pattern, f"pub(crate) type SmallLitTable = PackedTable<{1 << bits}, false, true>;", original))
            run(["cargo", "build", "--locked", "--release", "-p", "deflate-core", "--example", "library_decode_reuse",
                 "-p", "deflate-accel", "--example", "library_decode_reuse_accel", "--example", "decode_count"], f"root{bits}-build")
            directory = out / f"root{bits}-binaries"
            directory.mkdir()
            for name in ("library_decode_reuse", "library_decode_reuse_accel", "decode_count"):
                shutil.copy2(ROOT / "target/release/examples" / name, directory / name)
            patch = subprocess.check_output(["git", "diff", "HEAD", "--", "crates/deflate-core/src", "crates/deflate-core/tests"], cwd=ROOT)
            (out / f"root{bits}.patch").write_bytes(patch)
            for corpus in ("small", "dev"):
                measure(f"root{bits}-{corpus}", directory / "library_decode_reuse",
                        base / "library_decode_reuse", corpus, 3, 50000000)
    finally:
        source.write_text(original)
        (out / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        hashes = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in out.glob("root*-binaries/*")}
        (out / "binaries.json").write_text(json.dumps(hashes, indent=2) + "\n")


if __name__ == "__main__":
    main()
