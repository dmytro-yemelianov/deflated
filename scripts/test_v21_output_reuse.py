#!/usr/bin/env python3
"""Reject incomplete output-reuse evidence and an ignored accelerator regression."""
import copy
import gzip
import json
import unittest

from archive_v21_output_reuse import OUTPUT, passes, validate


class OutputReuseEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))

    def setUp(self):
        self.data = copy.deepcopy(self.receipt)

    def test_core_gain_cannot_override_accelerator_regression(self):
        a = self.data["trials"]["bounded-slice"]["analysis"]
        self.assertGreater(a["core"]["paired"]["raw"]["median_paired_speedup"], .02)
        self.assertGreater(a["core"]["raw_pooled_speedup"], 0)
        self.assertFalse(passes(a))

    def test_lost_timing_row(self):
        self.data["trials"]["bounded-slice"]["reports"]["accel"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_substituted_candidate_binary(self):
        r = self.data["trials"]["whole-storage"]["reports"]["core"]
        r["methods"]["candidate"]["sha256"] = r["methods"]["baseline"]["sha256"]
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_changed_patch(self):
        item = self.data["trials"]["bounded-slice"]
        item["patch"] = item["patch"].replace("+        if out.len() < end {", "+        if out.len() <= end {")
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_relaxed_backend_guard(self):
        self.data["gates"]["accel_paired_min"] = -.10
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_missing_completed_fuzz(self):
        self.data["logs"]["restored-fuzz-x86-accel_gunzip.log"] = "incomplete"
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_restoration_requires_binary_identity(self):
        self.data["restored_binaries"]["arm"]["library_decode_reuse"] = "0" * 64
        with self.assertRaises(ValueError):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
