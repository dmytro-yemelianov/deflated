#!/usr/bin/env python3
"""Estimate decoder-only linked size using matched executable controls.

Rust and C controls retain the same file/argument/output harness as their
decoder probes. Static native libraries and linker dead stripping keep
unreachable encoders out. Compare text+initialized-data increments, not full
shared-library sizes or OS virtual mappings. Alignment and link-time code
sharing make these estimates, not additive standalone library byte counts.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tomllib
import zlib

ROOT = Path(__file__).resolve().parents[1]

RUST = '''use std::{env, fs, hint::black_box, process};
fn main() {
    let args: Vec<_> = env::args().collect();
    if args.len() != 5 { process::exit(2); }
    let gzip = match args[1].as_str() { "raw" => false, "gzip" => true, _ => process::exit(2) };
    let packet = fs::read(&args[2]).unwrap();
    let expected = fs::read(&args[3]).unwrap();
    let mut output = Vec::with_capacity(expected.len());
    BODY
    if output != expected { process::exit(2); }
    fs::write(&args[4], black_box(&output)).unwrap();
}
'''

C = r'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#if IMPL == 1
#include <zlib-ng.h>
#elif IMPL == 2
#include <libdeflate.h>
#endif
static unsigned char *read_all(const char *name, size_t *size) {
    FILE *f = fopen(name, "rb"); if (!f) exit(2);
    if (fseek(f, 0, SEEK_END)) exit(2);
    long n = ftell(f); if (n < 0 || n > (64<<20)) exit(2);
    rewind(f); *size = (size_t)n;
    unsigned char *p = malloc(*size + 1); if (!p) exit(2);
    if (fread(p, 1, *size, f) != *size || fclose(f)) exit(2);
    return p;
}
int main(int argc, char **argv) {
    if (argc != 5) return 2;
    int gzip = !strcmp(argv[1], "gzip");
    if (!gzip && strcmp(argv[1], "raw")) return 2;
    size_t packed, expected, written = 0;
    unsigned char *input = read_all(argv[2], &packed), *want = read_all(argv[3], &expected);
    unsigned char *output = malloc(expected + 1); if (!output) return 2;
#if IMPL == 0
    (void)gzip; (void)packed;
    memcpy(output, want, expected); written = expected;
#elif IMPL == 1
    zng_stream s; memset(&s, 0, sizeof(s));
    if (zng_inflateInit2(&s, gzip ? 31 : -15) != Z_OK) return 2;
    s.next_in = input; s.avail_in = (uint32_t)packed;
    s.next_out = output; s.avail_out = (uint32_t)expected + 1;
    int result = zng_inflate(&s, Z_FINISH);
    written = s.total_out;
    int valid = result == Z_STREAM_END && s.total_in == packed;
    if (zng_inflateEnd(&s) != Z_OK || !valid) return 2;
#else
    struct libdeflate_decompressor *s = libdeflate_alloc_decompressor(); if (!s) return 2;
    size_t consumed = 0;
    enum libdeflate_result result = gzip ?
        libdeflate_gzip_decompress_ex(s, input, packed, output, expected + 1, &consumed, &written) :
        libdeflate_deflate_decompress_ex(s, input, packed, output, expected + 1, &consumed, &written);
    libdeflate_free_decompressor(s);
    if (result != LIBDEFLATE_SUCCESS || consumed != packed) return 2;
#endif
    if (written != expected || memcmp(output, want, expected)) return 2;
    FILE *f = fopen(argv[4], "wb"); if (!f) return 2;
    if (fwrite(output, 1, written, f) != written || fclose(f)) return 2;
    free(input); free(want); free(output); return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.references, args.out = args.references.resolve(), args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    commands = []

    def run(command, name):
        commands.append([str(x) for x in command])
        with (args.out / f"{name}.log").open("w") as log:
            subprocess.run(commands[-1], stdout=log, stderr=subprocess.STDOUT, check=True)

    # zlib-ng's diagnostic reference is shared-only; build its pinned source
    # statically in a separate directory, preserving all timed reference files.
    zng = args.references / "zlib-ng"
    run(["cmake", "-S", zng / "source", "-B", args.out / "zlib-ng-build", "-G", "Ninja",
         "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_SHARED_LIBS=OFF", "-DZLIB_COMPAT=OFF",
         "-DZLIB_ENABLE_TESTS=OFF", "-DCMAKE_C_FLAGS_RELEASE=-O3 -DNDEBUG -ffunction-sections -fdata-sections"], "zng-configure")
    run(["cmake", "--build", args.out / "zlib-ng-build", "--parallel", "4"], "zng-build")
    project = args.out / "rust"
    (project / "src/bin").mkdir(parents=True)
    locked = {p["name"]: p["version"] for p in tomllib.loads((ROOT / "Cargo.lock").read_text())["package"]}
    (project / "Cargo.toml").write_text(
        '[workspace]\n[package]\nname="decoder-size-probe"\nversion="0.0.0"\nedition="2024"\n'
        '[dependencies]\n' + '\n'.join(f'{n}={{path={json.dumps(str(ROOT / "crates" / n))}}}'
                                        for n in ("deflate-core", "deflate-accel"))
        + f'\ncrc32fast="={locked["crc32fast"]}"\ncfg-if="={locked["cfg-if"]}"\n[profile.release]\nopt-level=3\n')
    bodies = {"control": "black_box((gzip, &packet)); output.extend_from_slice(&expected);"}
    for name, crate in (("core", "deflate_core"), ("accel", "deflate_accel")):
        bodies[name] = f'''let mut decoder = {crate}::Decompressor::new();
        if gzip {{
            if decoder.gunzip_into(&packet, &mut output, expected.len()).is_err() {{ process::exit(2); }}
        }} else {{
            match decoder.inflate_into(&packet, &mut output, expected.len()) {{
                Ok(r) if r.bytes_consumed == packet.len() => (), _ => process::exit(2)
            }}
        }}'''
    for name, body in bodies.items():
        (project / f"src/bin/{name}.rs").write_text(RUST.replace("BODY", body))
    run(["cargo", "build", "--manifest-path", project / "Cargo.toml", "--release"], "rust-build")
    source = args.out / "probe.c"
    source.write_text(C)
    dead_strip = "-Wl,-dead_strip" if platform.system() == "Darwin" else "-Wl,--gc-sections"
    native = {"c-control": (0, None, None),
              "zlib-ng": (1, zng / "install/include", args.out / "zlib-ng-build/libz-ng.a"),
              "libdeflate": (2, args.references / "libdeflate/install/include",
                             args.references / "libdeflate/install/lib/libdeflate.a")}
    binaries = {"rust-" + n: project / f"target/release/{n}" for n in bodies}
    for name, (implementation, include, archive) in native.items():
        binary = args.out / name
        command = ["clang", "-O3", "-ffunction-sections", "-fdata-sections", dead_strip,
                   f"-DIMPL={implementation}", source, "-o", binary]
        if include:
            command += ["-I", include, archive]
        run(command, name + "-build")
        binaries[name] = binary
    expected = b"decoder size probe: " * 1000
    (args.out / "expected").write_bytes(expected)
    for frame in ("raw", "gzip"):
        encoder = zlib.compressobj(6, wbits=-15 if frame == "raw" else 31)
        packet = args.out / frame
        packet.write_bytes(encoder.compress(expected) + encoder.flush())
        for name, binary in binaries.items():
            output = args.out / "decoded"
            run([binary, frame, packet, args.out / "expected", output], name + "-" + frame)
            if output.read_bytes() != expected:
                raise ValueError("probe failed byte verification")
    sizes = {}
    for name, binary in binaries.items():
        raw = subprocess.check_output(["size", str(binary)], text=True)
        fields = raw.splitlines()[-1].split()
        sizes[name] = {"text": int(fields[0]), "initialized_data": int(fields[1]),
                       "text_plus_data": int(fields[0]) + int(fields[1]), "tool_output": raw,
                       "file_bytes": binary.stat().st_size,
                       "sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}
    for name, baseline in (("rust-core", "rust-control"), ("rust-accel", "rust-control"),
                           ("zlib-ng", "c-control"), ("libdeflate", "c-control")):
        sizes[name]["decoder_increment_bytes"] = sizes[name]["text_plus_data"] - sizes[baseline]["text_plus_data"]
    receipt = {"host": platform.platform(), "rustc": subprocess.check_output(["rustc", "-vV"], text=True),
               "method": __doc__, "commands": commands, "sizes": sizes,
               "sources": {"rust_template": RUST, "rust_bodies": bodies, "c": C},
               "limitations": "Text/initialized-data increments include API glue; alignment and code sharing are non-additive. "
                              "macOS segment sizes and Linux section totals differ; compare within a host only."}
    (args.out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({n: s.get("decoder_increment_bytes") for n, s in sizes.items() if "decoder_increment_bytes" in s}))


if __name__ == "__main__":
    main()
