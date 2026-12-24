#!/usr/bin/env python3
"""Guard final evidence completeness and both independently frozen workers."""
import copy
import unittest

from archive_library_release import validate_report
from library_bench import summarize


def fixture():
    manifest = {"cases": [{"name": "source", "scope": "small", "bytes": 100, "sha256": "raw"}]}
    sources = {"a.rs": "digest"}
    methods = {m: {"sha256": m} for m in ("candidate", "baseline", "zlib-ng", "libdeflate")}
    rows = [{"case": "source", "scope": "small", "raw_bytes": 100, "raw_sha256": "raw",
             "packet_sha256": "packet", "frame": f, "encoder": f"{e}-{level}", "session": session,
             "method": method, "decode_ns": 100., "decode_iterations": 500000,
             "batch_calls": 100, "context": "reuse-state-output"}
            for f in ("raw", "gzip") for e in ("zlib", "zlib-ng", "libdeflate")
            for level in (1, 6, 9) for session in range(5) for method in methods]
    return manifest, {"methods": methods, "sessions": 5, "timer": "batched", "rows": rows,
                      "context": "reuse-state-output", "source_sha256": sources,
                      "candidate_freeze": {"sources": sources, "binary_sha256": "candidate"},
                      "baseline_freeze": {"sources": sources, "binary_sha256": "baseline"},
                      "summary": summarize(rows)}


class ReleaseEvidenceTests(unittest.TestCase):
    def test_complete_final_roster_is_accepted(self):
        manifest, report = fixture()
        validate_report(report, manifest)

    def test_missing_sample_and_changed_packet_are_rejected(self):
        for mutation in ("missing", "packet"):
            manifest, report = fixture()
            if mutation == "missing":
                report["rows"].pop()
            else:
                report["rows"][0]["packet_sha256"] = "changed"
            with self.assertRaises(ValueError):
                validate_report(report, manifest)

    def test_accelerator_needs_its_own_matching_freeze(self):
        manifest, report = fixture()
        report["baseline_freeze"] = copy.deepcopy(report["candidate_freeze"])
        with self.assertRaises(ValueError):
            validate_report(report, manifest)


if __name__ == "__main__":
    unittest.main()
