#!/usr/bin/env python3
"""Generate a diagnostic crate from immutable baseline/v24 source snapshots."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = "606d83c"


def function(source, signature):
    start = source.index(signature)
    body = source.index("{", start)
    depth = 1
    end = body + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


def generate(out):
    out.mkdir(parents=True, exist_ok=False)
    files = subprocess.check_output(["git", "-C", ROOT, "ls-tree", "-r", "--name-only", BASE,
                                     "crates/deflate-core/src"], text=True).splitlines()
    original = {p: subprocess.check_output(["git", "-C", ROOT, "show", f"{BASE}:{p}"], text=True) for p in files}
    for p, text in original.items():
        dest = out / "core/src" / Path(p).name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
    (out / "Cargo.toml").write_text('[workspace]\n[package]\nname="library-mode-probe"\nversion="0.0.0"\nedition="2024"\nrust-version="1.88"\n[dependencies]\nmode-core={path="core"}\n[profile.release]\nopt-level=3\n')
    (out / "core/Cargo.toml").write_text('[package]\nname="mode-core"\nversion="0.0.0"\nedition="2024"\nrust-version="1.88"\n[features]\nresearch-tuning=[]\n')
    (out / "src").mkdir()
    (out / "src/main.rs").write_text((ROOT / "tools/library-mode-probe/main.rs").read_text())
    block = original["crates/deflate-core/src/block.rs"]
    inflate = original["crates/deflate-core/src/inflate.rs"]
    v24 = json.loads(gzip.decompress((ROOT / "scripts/reports/library-decode-v24-specialized-fallthrough.json.gz").read_bytes()))
    candidate = v24["candidate_sources"]["crates/deflate-core/src/block.rs"]
    support = (ROOT / "tools/library-mode-probe/core_support.rs").read_text() + "\n"
    for name, replacement, fall in (("decode_tokens", "tokens_legacy", True),
                                    ("decode_tokens_initialized", "tokens_initialized", False)):
        text = function(block, f"pub(crate) fn {name}<")
        text = text.replace(f"pub(crate) fn {name}<", f"fn {replacement}<const NEW: bool, ", 1)
        text = text.replace("decode_batch(", f"batch::<NEW, {str(fall).lower()}, _, _>(")
        support += "#[inline(always)]\n" + text + "\n\n"
    for name, replacement in (("decode_reusing", "blocks_legacy"), ("decode_initialized", "blocks_initialized")):
        signature = ("pub(crate) fn " if name == "decode_reusing" else "fn ") + name + "("
        text = function(inflate, signature).replace(signature, f"fn {replacement}<const NEW: bool>(", 1)
        text = text.replace("crate::block::decode_tokens_initialized(", "tokens_initialized::<NEW, _, _>(")
        text = text.replace("decode_tokens(", "tokens_legacy::<NEW, _, _>(")
        support += "#[inline(always)]\n" + text + "\n\n"
    text = function(candidate, "fn decode_batch<const FALLTHROUGH:")
    support += "mod candidate {\nuse super::*;\n#[inline(always)]\npub(super) " + text + "\n}\n"
    (out / "core/src/mode_probe.rs").write_text(support)
    (out / "core/src/block.rs").write_text(block + '\n#[path = "mode_probe.rs"]\npub(crate) mod probe;\n')
    lib = original["crates/deflate-core/src/lib.rs"]
    (out / "core/src/lib.rs").write_text(lib + "\npub use block::probe::Workspace;\n")
    subprocess.run(["cargo", "fmt", "--all", "--manifest-path", str(out / "Cargo.toml")], check=True)
    hashes = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(out.rglob("*")) if p.is_file()}
    receipt = {"base_commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", BASE], text=True).strip(),
               "v24_receipt_sha256": hashlib.sha256((ROOT / "scripts/reports/library-decode-v24-specialized-fallthrough.json.gz").read_bytes()).hexdigest(),
               "files": hashes}
    (out / "generated.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    print(json.dumps(generate(p.parse_args().out)))
