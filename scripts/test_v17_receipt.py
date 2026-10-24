#!/usr/bin/env python3
"""Reject incomplete or altered benchmark evidence before archiving it."""
import copy
import unittest

from archive_v17_libdeflate_gap import METHODS, paired, validate_report
from library_bench import summarize


def report():
    rows = [{"case": "witness", "scope": "tiny", "frame": frame, "encoder": encoder,
             "session": session, "method": method, "decode_ns": 10 if method == "candidate" else 20,
             "batch_calls": 100, "raw_bytes": 11, "raw_sha256": "raw", "packet_sha256": "packet"}
            for frame in ("raw", "gzip") for encoder in ("zlib", "zlib-ng", "libdeflate")
            for session in range(2) for method in METHODS]
    return {"corpus_manifest": {"cases": [{"name": "witness", "bytes": 11, "sha256": "raw"}]},
            "methods": dict.fromkeys(METHODS), "sessions": 2, "context": "reuse-state-output",
            "timer": "batched", "rows": rows, "summary": summarize(rows)}


class ReceiptTests(unittest.TestCase):
    def test_complete_evidence_and_paired_ratio(self):
        data = report()
        validate_report(data)
        self.assertEqual(paired(data["rows"])["raw"]["median_paired_speedup"], 1.0)

    def test_missing_or_duplicate_observation_is_rejected(self):
        for change in (lambda r: r.pop(), lambda r: r.append(copy.deepcopy(r[0]))):
            data = report()
            change(data["rows"])
            with self.assertRaises(ValueError):
                validate_report(data)

    def test_changed_packet_or_summary_is_rejected(self):
        for key in ("packet", "summary"):
            data = report()
            if key == "packet":
                data["rows"][0]["packet_sha256"] = "changed"
            else:
                data["summary"][0]["MB_per_s"] *= 2
            with self.assertRaises(ValueError):
                validate_report(data)

    def test_cross_python_float_roundoff_is_accepted(self):
        data = report()
        data["summary"][0]["summed_median_ns"] *= 1 + 1e-15
        validate_report(data)


if __name__ == "__main__":
    unittest.main()
