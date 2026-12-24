#!/usr/bin/env python3
"""Build library archives and exercise their public API outside the workspace.

The core is unpublished, so use a local crates.io patch while preparing the
accelerator archive. The external consumers patch to EXTRACTED archives,
verifying packaged source rather than workspace path dependencies. No upload.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    commands = []

    def run(command, name, cwd=ROOT):
        commands.append(command)
        with (args.out / f"{name}.log").open("w") as log:
            subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, check=True)

    for name in ("deflate-core", "deflate-accel"):
        command = ["cargo", "package", "--allow-dirty", "--no-verify", "-p", name]
        if name == "deflate-accel":
            command += ["--config", "patch.crates-io.deflate-core.path=" + json.dumps(str(ROOT / "crates/deflate-core"))]
        run(command, name)
        archive = ROOT / "target/package" / f"{name}-0.1.0.crate"
        (args.out / archive.name).write_bytes(archive.read_bytes())
        with tarfile.open(archive) as bundle:
            bundle.extractall(args.out / "unpacked", filter="data")
    patches = "\n".join(f'{n} = {{ path = {json.dumps(str(args.out / "unpacked" / (n + "-0.1.0")))} }}'
                        for n in ("deflate-core", "deflate-accel"))
    consumer = args.out / "consumer"
    (consumer / "src").mkdir(parents=True)
    (consumer / "Cargo.toml").write_text(
        '[workspace]\n[package]\nname="library-package-consumer"\nversion="0.0.0"\nedition="2024"\n'
        '[dependencies]\ndeflate-core="0.1.0"\ndeflate-accel="0.1.0"\n[patch.crates-io]\n' + patches + '\n')
    (consumer / "src/main.rs").write_text('''use deflate_core::{deflate, Decompressor};
fn main() {
    let input = b"external package consumer: external package consumer";
    let raw = deflate(input);
    let gzip = deflate_core::gzip::gzip(input, input.len()).unwrap();
    let mut output = Vec::new();
    let mut core = Decompressor::new();
    let mut accel = deflate_accel::Decompressor::new();
    let result = core.inflate_into(&raw, &mut output, input.len()).unwrap();
    assert_eq!(result.bytes_consumed, raw.len());
    assert_eq!(output, input);
    accel.inflate_into(&raw, &mut output, input.len()).unwrap();
    assert_eq!(output, input);
    core.gunzip_into(&gzip, &mut output, input.len()).unwrap();
    assert_eq!(output, input);
    accel.gunzip_into(&gzip, &mut output, input.len()).unwrap();
    assert_eq!(output, input);
    assert!(core.inflate_into(&raw, &mut output, input.len()-1).is_err());
    assert!(output.is_empty());
    println!("packaged core and accelerator: raw/gzip API checks passed");
}
''')
    run(["cargo", "run", "--release"], "consumer", consumer)
    portable = args.out / "no-std-consumer"
    (portable / "src").mkdir(parents=True)
    (portable / "Cargo.toml").write_text(
        '[workspace]\n[package]\nname="portable-package-consumer"\nversion="0.0.0"\nedition="2024"\n'
        '[dependencies]\ndeflate-core="0.1.0"\n[patch.crates-io]\n' + patches.splitlines()[0] + '\n')
    (portable / "src/lib.rs").write_text('''#![no_std]
extern crate alloc;
pub fn decode(input: &[u8]) -> Result<alloc::vec::Vec<u8>, deflate_core::Error> {
    deflate_core::inflate_with_limit(input, 65536)
}
''')
    run(["cargo", "check", "--lib"], "no-std-consumer", portable)
    receipt = {"rustc": subprocess.check_output(["rustc", "-vV"], text=True), "commands": commands,
               "archives_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in args.out.glob("*.crate")},
               "consumer_lock": (consumer / "Cargo.lock").read_text(),
               "status": "archive consumers passed; nothing published"}
    (args.out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(receipt["status"])


if __name__ == "__main__":
    main()
