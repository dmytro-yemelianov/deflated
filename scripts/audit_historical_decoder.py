#!/usr/bin/env python3
"""Audit the immutable decoder supplement in its own source revision.

Its lock pins the audit tool itself and the shared workspace manifest/lock.
Run that unchanged audit from the lock's commit, preserving the evidence while
allowing the active library's dependency graph to develop independently.
"""
import subprocess
import tempfile
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    revision = subprocess.check_output(
        ["git", "log", "-1", "--format=%H", "--", "scripts/reports/new-methods-decoder-lock.json"],
        cwd=ROOT, text=True).strip()
    if not revision:
        raise RuntimeError("full Git history is required for the historical audit")
    lock_path = "scripts/reports/new-methods-decoder-lock.json"
    lock_bytes = (ROOT / lock_path).read_bytes()
    if lock_bytes != subprocess.check_output(["git", "show", f"{revision}:{lock_path}"], cwd=ROOT):
        raise ValueError("historical decoder lock has uncommitted changes")
    lock = json.loads(lock_bytes)
    # Inspect today's published evidence too: running an old checkout must
    # never hide tampering with receipts in the active working tree.
    for path, expected in lock["evidence_sha256"].items():
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"historical evidence changed: {path}")
    for path, expected in (("scripts/new_methods_decoder_lock.py", lock["lock_tool_sha256"]),
                           ("scripts/reports/new-methods-reference-lock.json", lock["v1_reference_lock_sha256"])):
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"historical lock input changed: {path}")
    (ROOT / "target").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="decoder-lock-audit-", dir=ROOT / "target") as directory:
        checkout = Path(directory) / "source"
        subprocess.run(["git", "worktree", "add", "--detach", str(checkout), revision], cwd=ROOT, check=True)
        try:
            subprocess.run(["python3", "scripts/new_methods_decoder_lock.py", "--check"], cwd=checkout, check=True)
        finally:
            subprocess.run(["git", "worktree", "remove", str(checkout)], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
