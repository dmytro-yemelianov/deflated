#!/usr/bin/env python3
"""Restore the published v11/v15 DEVELOPMENT corpora from pinned raw bodies.

Only historical training sources are read. Both the Git blob pins and the
archived corpus hashes must match; validation and test sources are untouched.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def receipt(name):
    return json.loads(gzip.decompress((ROOT / "scripts/reports" / name).read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bodies", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sources = {s["id"]: s for s in json.loads(
        (ROOT / "scripts/new_methods_sources.json").read_text())["sources"]}
    old_dev = receipt("library-decode-v11-crc-accelerator.json.gz")["reused_decode_report"]["corpus_manifest"]
    old_small = receipt("library-decode-v15-small-latency.json.gz")["small_corpus_manifest"]
    bodies, dev = {}, []
    for case in old_dev["cases"]:
        name = case["name"]
        source = sources[name]
        if source["partition"] != "train" or source.get("extraction", "identity") != "identity":
            raise ValueError("only historical training bodies are permitted")
        data = (args.bodies / f"{name}.raw").read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if (blob != source["download_git_blob_sha1"] or len(data) != case["bytes"]
                or sha(data) != case["sha256"]):
            raise ValueError(f"source/archive pin mismatch: {name}")
        bodies[name] = data
        dev.append({**case, "path": f"dev/{name}.raw", "origin": source})
    small, contents = [], {}
    for case in old_small["cases"]:
        name = case["name"]
        if name == "empty":
            data = b""
        elif name == "hello":
            data = b"hello world"
        else:
            source = "vega-weather" if name.startswith("vega-") else name.split("-")[0]
            data = bodies[source][:case["bytes"]]
        if len(data) != case["bytes"] or sha(data) != case["sha256"]:
            raise ValueError(f"small-corpus archive pin mismatch: {name}")
        path = f"small/{name}.raw"
        small.append({**case, "path": path})
        contents[path] = data
    args.out.mkdir(parents=True, exist_ok=False)
    contents.update({f"dev/{name}.raw": data for name, data in bodies.items()})
    for relative, data in contents.items():
        path = args.out / relative
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    for name, cases in [("dev", dev), ("small", small)]:
        manifest = {"schema_version": 1, "scope": f"v17 {name}: restored v11/v15 training diagnostics; not holdout",
                    "cases": cases}
        (args.out / f"{name}.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(f"{name}: {len(cases)} cases; all source and archive pins verified")


if __name__ == "__main__":
    main()
