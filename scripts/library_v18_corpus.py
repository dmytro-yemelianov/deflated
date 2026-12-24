#!/usr/bin/env python3
"""Acquire the new v18 independent bodies only after validating a real freeze."""
import argparse
import json
import re
from pathlib import Path

from library_bench import sha, source_snapshot, verify_freeze
from library_release_corpus import download
from library_holdout_corpus import band

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-freeze", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source-lock", type=Path, default=ROOT / "scripts/reports/library-v18-independent-sources.json")
    args = parser.parse_args()
    freeze = json.loads(args.candidate_freeze.read_text())
    verify_freeze(freeze, source_snapshot(), sha(Path(freeze["binary"])))
    lock = json.loads(args.source_lock.read_text())
    sources = lock["sources"]
    old = json.loads((ROOT / "scripts/new_methods_sources.json").read_text())["sources"]
    old_ids = {s["id"] for s in old}
    old_blobs = {s.get("download_git_blob_sha1") for s in old}
    if len(sources) != 12 or len({s["id"] for s in sources}) != 12:
        raise ValueError("new corpus roster changed")
    if any(not re.fullmatch(r"[a-z][a-z0-9-]*", s["id"]) or s["id"] == "concat-all"
           or s["id"].endswith("-prefix600") for s in sources):
        raise ValueError("unsafe or reserved corpus identifier")
    if any(s["id"] in old_ids or s["download_git_blob_sha1"] in old_blobs for s in sources):
        raise ValueError("historical body reused in new independent corpus")
    args.out.mkdir(parents=True, exist_ok=False)
    cases, bodies = [], []

    def add(name, data, origin):
        path = args.out / (name + ".raw")
        path.write_bytes(data)
        cases.append({"name": name, "path": path.name, "scope": band(len(data)), "bytes": len(data),
                      "sha256": sha(path), "origin": origin})

    for source in sources:
        prefix = f"https://raw.githubusercontent.com/{source['repository']}/{source['commit']}/"
        if not source["url"].startswith(prefix) or not source["license_url"].startswith(prefix):
            raise ValueError("unpinned source or license URL")
        data = download(source["url"], source["download_git_blob_sha1"])
        if len(data) != source["declared_download_bytes"]:
            raise ValueError("declared source size mismatch")
        license_data = download(source["license_url"], source["license_git_blob_sha1"])
        license_path = args.out / (source["id"] + ".license")
        license_path.write_bytes(license_data)
        add(source["id"], data, {**source, "license_sha256": sha(license_path)})
        bodies.append(data)
        print(source["id"], len(data), "source/license pins verified", flush=True)
    for source, data in zip(sources, bodies):
        add(source["id"] + "-prefix600", data[:600], {"derived": "first 600 bytes of " + source["id"]})
    add("concat-all", b"".join(bodies), {"derived": "all new bodies concatenated in source-lock order"})
    manifest = {"schema_version": 1, "scope": "v18 independent evaluation: new upstream bodies, never used for decoder tuning",
                "source_lock_sha256": sha(args.source_lock), "candidate_freeze_sha256": sha(args.candidate_freeze),
                "cases": cases}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
