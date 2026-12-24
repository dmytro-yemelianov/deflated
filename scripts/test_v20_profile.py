#!/usr/bin/env python3
"""Reject incomplete or mislabeled v20 profiling and trial evidence."""
import copy
import gzip
import json
import unittest

from archive_v20_profile import OUTPUT, validate


class ProfileEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))

    def setUp(self):
        self.data = copy.deepcopy(self.receipt)

    def test_missing_profile(self):
        self.data["profiles"].pop("lines-core-go-cycles")
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_lost_sampled_pc(self):
        self.data["profiles"]["lines-core-go-cycles"]["report"]["pcs"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_mislabeled_event(self):
        self.data["profiles"]["lines-core-go-branch"]["report"]["event"] = "cycles:u"
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_line_binary_cannot_be_claimed_as_stock(self):
        p = self.data["profiles"]
        p["lines-core-go-cycles"]["report"]["binary_sha256"] = p["stock-core-go-cycles"]["report"]["binary_sha256"]
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_missing_counter_row(self):
        self.data["masked"]["counters"]["count-core-dev"]["report"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_instruction_comparison_binding(self):
        self.data["root_view"]["code"]["library_decode_reuse"]["candidate_ops"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
