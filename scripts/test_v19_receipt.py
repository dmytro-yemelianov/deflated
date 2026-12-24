#!/usr/bin/env python3
"""Reject missing observations, altered source and multiplexed v19 evidence."""
import copy
import gzip
import json
import unittest

from archive_v19_hotloop import OUTPUT, validate


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))

    def setUp(self):
        self.data = copy.deepcopy(self.receipt)

    def test_missing_timing_sample(self):
        self.data["screens"]["pairs"]["report"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_changed_candidate_source(self):
        self.data["sources"]["pairs"]["crates/deflate-core/src/block.rs"] += " "
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_multiplexed_branch_counters(self):
        observation = self.data["branches"]["observations"][0]
        observation["perf"] = observation["perf"].replace("100.00", "98.00")
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_missing_counter_sample(self):
        self.data["screens"]["short-copy"]["counter"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
