#!/usr/bin/env python3
"""Protect the v27 generated-source, worker-isolation and timing evidence."""
import copy
import gzip
import json
import unittest

from archive_v27_owned_raw import OUTPUT, validate


class OwnedRawEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))

    def setUp(self):
        self.data = copy.deepcopy(self.receipt)

    def test_core_source_must_stay_unchanged(self):
        self.data["candidate_sources"]["copy"]["crates/deflate-core/src/block.rs"] += "\n"
        with self.assertRaisesRegex(ValueError, "core or unrelated"):
            validate(self.data)

    def test_generated_kernel_must_replay(self):
        self.data["generated_sources"]["fallthrough"]["crates/deflate-accel/src/raw.rs"] += "\n"
        with self.assertRaisesRegex(ValueError, "generated source"):
            validate(self.data)

    def test_core_worker_must_be_identical(self):
        self.data["metadata"]["x86"]["binaries"]["copy"]["library_decode_reuse"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "identity invariant"):
            validate(self.data)

    def test_missing_timing(self):
        self.data["screens"]["fallthrough-vs-copy"]["report"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_control_requires_distinct_executable_paths(self):
        methods = self.data["controls"]["aa-x86-dev"]["methods"]
        methods["candidate"]["binary"] = methods["baseline"]["binary"]
        with self.assertRaisesRegex(ValueError, "distinct-path"):
            validate(self.data)

    def test_wrong_timed_variant(self):
        self.data["screens"]["fallthrough-vs-base"]["report"]["methods"]["candidate"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "timed binary"):
            validate(self.data)

    def test_baseline_must_use_the_controlled_path(self):
        self.data["screens"]["fallthrough-vs-base"]["report"]["methods"]["baseline"]["binary"] += ".elsewhere"
        with self.assertRaisesRegex(ValueError, "baseline path"):
            validate(self.data)

    def test_primary_signal_must_recompute(self):
        self.data["useful_primary_signal"] = not self.data["useful_primary_signal"]
        with self.assertRaisesRegex(ValueError, "signal does not reproduce"):
            validate(self.data)

    def test_restoration_and_verdict_are_required(self):
        self.data["restored_binaries"]["arm"]["library_decode_accel"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "restored workers"):
            validate(self.data)

    def test_primary_signal_does_not_allow_production_promotion(self):
        self.data["production_changed"] = True
        with self.assertRaisesRegex(ValueError, "scope"):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
