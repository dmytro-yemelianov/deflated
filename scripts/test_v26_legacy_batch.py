#!/usr/bin/env python3
"""Protect v26 source-position invariants and cross-backend rejection."""
import copy
import gzip
import json
import unittest

from archive_v26_legacy_batch import OUTPUT, SOURCE, passes, validate


class LegacyBatchEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))

    def setUp(self):
        self.data = copy.deepcopy(self.receipt)

    def test_accelerator_gain_cannot_override_core_loss(self):
        a = {i: s["analysis"] for i, s in self.data["screens"].items()}
        self.assertGreater(a["accel"]["paired"]["raw"]["median_paired_speedup"], .02)
        self.assertGreater(a["accel"]["raw_pooled_speedup"], 0)
        self.assertLess(a["core"]["paired"]["raw"]["median_paired_speedup"], -.02)
        self.assertFalse(passes(a))

    def test_missing_timing_row(self):
        self.data["screens"]["core"]["report"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_same_semantics_whitespace_still_changes_source_positions(self):
        self.data["patch"] = self.data["patch"].replace("+                legacy_batch(", "+                legacy_batch (", 1)
        self.data["candidate_sources"][SOURCE] = self.data["candidate_sources"][SOURCE].replace("legacy_batch(lit", "legacy_batch (lit", 1)
        with self.assertRaisesRegex(ValueError, "prefix/source positions"):
            validate(self.data)

    def test_kernel_copy_must_match_frozen_algorithm(self):
        self.data["patch"] = self.data["patch"].replace("if cursor > stop || next > last", "if cursor >= stop || next > last", 1)
        self.data["candidate_sources"][SOURCE] = self.data["candidate_sources"][SOURCE].replace("if cursor > stop || next > last", "if cursor >= stop || next > last", 1)
        with self.assertRaisesRegex(ValueError, "kernel differs from frozen"):
            validate(self.data)

    def test_restoration_requires_worker_identity(self):
        self.data["restored_binaries"]["arm"]["library_decode_reuse"] = "0" * 64
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_changed_timed_worker(self):
        self.data["screens"]["accel"]["report"]["methods"]["candidate"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_guard_cannot_be_relaxed(self):
        self.data["gates"]["other_paired_min"] = -.10
        with self.assertRaises(ValueError):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
