#!/usr/bin/env python3
"""Reject incomplete v23 evidence or promotion that ignores core regression."""
import copy
import gzip
import json
import unittest

from archive_v23_fallthrough import OUTPUT, passes, validate


class FallthroughEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))

    def setUp(self):
        self.data = copy.deepcopy(self.receipt)

    def test_accelerator_gain_cannot_override_core_regression(self):
        a = {i: s["analysis"] for i, s in self.data["screens"].items()}
        self.assertGreater(a["accel"]["paired"]["raw"]["median_paired_speedup"], .02)
        self.assertGreater(a["accel"]["raw_pooled_speedup"], 0)
        self.assertLess(a["core"]["paired"]["raw"]["median_paired_speedup"], -.02)
        self.assertFalse(passes(a))

    def test_missing_timing_row(self):
        self.data["screens"]["accel"]["report"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_changed_patch(self):
        self.data["candidate_sources"]["crates/deflate-core/src/block.rs"] += "\n"
        with self.assertRaisesRegex(ValueError, "patch does not recreate"):
            validate(self.data)

    def test_missing_counter_observation(self):
        self.data["branches"]["observations"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_changed_counter_subtraction(self):
        self.data["branches"]["rows"][0]["instructions"] += 1
        with self.assertRaisesRegex(ValueError, "counter subtraction"):
            validate(self.data)

    def test_wrong_counter_worker(self):
        self.data["branches"]["binaries"]["candidate"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_restored_worker_identity(self):
        self.data["restored_binaries"]["arm"]["decode_count"] = "0" * 64
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_relaxed_backend_guard(self):
        self.data["gates"]["other_paired_min"] = -.10
        with self.assertRaises(ValueError):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
