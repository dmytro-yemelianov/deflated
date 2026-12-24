#!/usr/bin/env python3
"""Generate the pinned accelerator-owned raw diagnostic, without editing core."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess

from library_v25_generate import function

ROOT = Path(__file__).resolve().parents[1]
BASE = "9d64985"
LIB = "crates/deflate-accel/src/lib.rs"
RAW = "crates/deflate-accel/src/raw.rs"
CANONICAL = "crates/deflate-accel/src/raw/canonical.rs"
PACKED = "crates/deflate-accel/src/raw/decode_table.rs"
TEST = "crates/deflate-accel/tests/owned_raw_tests.rs"


def original(path):
    return subprocess.check_output(["git", "-C", ROOT, "show", f"{BASE}:{path}"], text=True)


def sources(variant):
    if variant not in {"copy", "fallthrough"}:
        raise ValueError("unknown diagnostic variant")
    block = original("crates/deflate-core/src/block.rs")
    inflate = original("crates/deflate-core/src/inflate.rs")
    canonical = original("crates/deflate-core/src/huffman.rs")
    canonical = canonical[:canonical.index("\n#[cfg(test)]\nmod reuse_tests")]
    canonical = canonical.replace("crate::bitstream", "deflate_core::bitstream").replace("crate::error", "deflate_core::error")
    packed = original("crates/deflate-core/src/decode_table.rs")
    packed = packed[:packed.index("\n#[cfg(test)]")]
    packed = packed.replace("crate::huffman", "super::canonical").replace("crate::", "deflate_core::")
    raw = (ROOT / "tools/library-owned-probe/raw_support.rs").read_text() + "\n"
    for name, attr in (("decode_tokens", "always"), ("decode_batch", "always"),
                       ("copy_match", "always"), ("copy_small_distance", "never"),
                       ("decode_slice_token", ""), ("decode_huff_tail", "")):
        signature = ("pub(crate) fn " if name == "decode_tokens" else "fn ") + name
        code = function(block, signature)
        if name == "decode_batch" and variant == "fallthrough":
            v23 = json.loads(gzip.decompress((ROOT / "scripts/reports/library-decode-v23-fallthrough.json.gz").read_bytes()))
            code = function(v23["candidate_sources"]["crates/deflate-core/src/block.rs"], "fn decode_batch<")
        raw += (f"#[inline({attr})]" if attr else "#[inline]") + "\n" + code + "\n\n"
    start = block.index("// Owns only working tables")
    end = block.index("#[cfg(test)]\nmod batch_tests")
    raw += block[start:end] + "\n"
    driver = function(inflate, "pub(crate) fn decode_reusing(")
    driver = driver.replace("crate::block::DynamicTables", "DynamicTables")
    raw += "#[inline(always)]\n" + driver + "\n"
    raw = raw.replace("crate::huffman", "deflate_core::huffman")
    lib = original(LIB)
    lib = lib.replace("pub struct Decompressor {\n", "pub struct Decompressor {\n    #[cfg(target_arch = \"x86_64\")]\n    raw: raw::DynamicTables,\n", 1)
    lib = lib.replace("self.inner.release_buffers();", "self.inner.release_buffers();\n        #[cfg(target_arch = \"x86_64\")]\n        { self.raw = raw::DynamicTables::default(); }", 1)
    lib = lib.replace("x86::inflate_into(&mut self.inner,", "x86::inflate_into(&mut self.raw,", 1)
    signature = "pub(super) fn inflate_into(\n        inner: &mut deflate_core::Decompressor,"
    lib = lib.replace(signature, "pub(super) fn inflate_into(\n        inner: &mut super::raw::DynamicTables,", 1)
    lib = lib.replace("        inner.inflate_into(input, out, limit)\n", "        super::raw::inflate_into(inner, input, out, limit)\n", 1)
    lib += '\n#[cfg(target_arch = "x86_64")]\nmod raw;\n'
    return {LIB: lib, RAW: raw, CANONICAL: canonical, PACKED: packed,
            TEST: (ROOT / "tools/library-owned-probe/raw_tests.rs").read_text()}


def generate(out, variant):
    for p, code in rendered_sources(variant).items():
        dest = out / p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(code)


def rendered_sources(variant):
    return {p: subprocess.check_output(
        ["rustfmt", "--edition", "2024", "--config", "skip_children=true", "--emit", "stdout"],
        input=code, text=True) for p, code in sources(variant).items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--variant", choices=("copy", "fallthrough"), required=True)
    args = p.parse_args()
    generate(args.out, args.variant)
