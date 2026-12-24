#!/usr/bin/env python3
"""Acquire the reserved TEST partition, only after freezing a release candidate.

Selection and derivations mirror v16: all identity-extracted bodies with Git
blob pins, 600-byte prefixes, then a concatenation in inventory order. The
already compressed archive without a blob pin is excluded. No bodies are
redistributed; licenses and source pins are verified and recorded locally.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from library_holdout_corpus import band

ROOT = Path(__file__).resolve().parents[1]
MAX_DOWNLOAD = 32 << 20


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    inventory = json.loads((ROOT / "scripts/new_methods_sources.json").read_text())["sources"]
    return [s for s in inventory if s["partition"] == "test"
            and s.get("extraction", "identity") == "identity" and s.get("download_git_blob_sha1")]


def download(url, expected):
    with urlopen(url, timeout=60) as response:
        data = response.read(MAX_DOWNLOAD + 1)
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    if len(data) > MAX_DOWNLOAD or blob != expected:
        raise ValueError(f"source pin mismatch: {url}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--candidate-freeze", type=Path, required=True,
                        help="release candidate source/binary freeze, written before acquisition")
    args = parser.parse_args()
    freeze = json.loads(args.candidate_freeze.read_text())
    if not freeze.get("sources") or not freeze.get("binary_sha256"):
        raise ValueError("a real candidate freeze is required")
    args.out.mkdir(parents=True, exist_ok=False)
    cases, bodies = [], []

    def add(name, data, origin):
        path = f"{name}.raw"
        (args.out / path).write_bytes(data)
        cases.append({"name": name, "path": path, "scope": band(len(data)), "bytes": len(data),
                      "sha256": sha(data), "origin": origin})

    for source in sources():
        data = download(source["url"], source["download_git_blob_sha1"])
        if len(data) != source["declared_download_bytes"]:
            raise ValueError("declared source size differs")
        license_data = download(source["license_url"], source["license_git_blob_sha1"])
        license_path = source["id"] + ".license"
        (args.out / license_path).write_bytes(license_data)
        bodies.append(data)
        add(source["id"], data, {"source_id": source["id"], "url": source["url"],
                                 "git_blob_sha1": source["download_git_blob_sha1"],
                                 "license": source["license"], "license_path": license_path,
                                 "license_sha256": sha(license_data), "class": source.get("class")})
        print(source["id"], len(data), "source/license pins verified", flush=True)
    for source, data in zip(sources(), bodies):
        add(source["id"] + "-prefix600", data[:600], {"derived": "first 600 bytes of " + source["id"]})
    add("concat-all", b"".join(bodies), {"derived": "all test bodies concatenated in inventory order"})
    manifest = {"schema_version": 1, "scope": "final library evaluation: reserved test partition; never used for library tuning",
                "candidate_freeze_sha256": sha(args.candidate_freeze.read_bytes()),
                "inventory_sha256": sha((ROOT / "scripts/new_methods_sources.json").read_bytes()), "cases": cases}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
