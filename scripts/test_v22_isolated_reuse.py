#!/usr/bin/env python3
"""Reject incomplete v22 evidence and promotion with a failed raw/fresh guard."""
import copy
import gzip
import json
import re
import unittest

from archive_v22_isolated_reuse import OUTPUT, analyze, regression_files, validate
from library_bench import summarize


class IsolatedReuseEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))

    def setUp(self):
        self.data = copy.deepcopy(self.receipt)

    def change_candidate_time(self, group, name, factor, frame=None):
        r = group["reports"][name]
        for row in r["rows"]:
            if row["method"] == "candidate" and (frame is None or row["frame"] == frame):
                row["decode_ns"] *= factor
        r["summary"] = summarize(r["rows"])
        group["analysis"][name] = analyze(r)
        group["file_regressions"][name] = regression_files(r)

    def test_missing_fresh_matrix(self):
        self.data["hosts"]["arm"]["screen"]["reports"].pop("core-fresh-small")
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_lost_final_row(self):
        self.data["hosts"]["x86"]["final"]["reports"]["accel-reuse-small"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_failed_raw_gate_even_with_recomputed_summaries(self):
        self.change_candidate_time(self.data["hosts"]["x86"]["final"], "core-reuse-dev", 1.10, "raw")
        with self.assertRaisesRegex(ValueError, "paired promotion gate failed"):
            validate(self.data)

    def test_fresh_regression_cannot_hide_behind_reuse_gain(self):
        self.change_candidate_time(self.data["hosts"]["arm"]["screen"], "core-fresh-dev", 1.10)
        with self.assertRaisesRegex(ValueError, "paired promotion gate failed"):
            validate(self.data)

    def test_unstable_control_requires_recorded_repeat(self):
        self.change_candidate_time(self.data["hosts"]["arm"]["screen"], "aa-fresh-small", 1.10)
        with self.assertRaisesRegex(ValueError, "A/A control/repeat policy failed"):
            validate(self.data)

    def test_patch_changes_need_matching_frozen_source(self):
        self.data["patch"] = self.data["patch"].replace(
            "+        if out.len() >= 8192 && limit >= 8192 && input.len() >= 64 {",
            "+        if out.len() >= 8191 && limit >= 8192 && input.len() >= 64 {")
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_initialized_driver_cannot_leak_into_accelerator(self):
        self.data["hosts"]["x86"]["metadata"]["binaries"]["candidate"]["library_decode_reuse_accel"]["symbols"] += "\ndecode_initialized\n"
        with self.assertRaisesRegex(ValueError, "not isolated"):
            validate(self.data)

    def test_missing_completed_fuzz_target(self):
        logs = self.data["verification"]["logs"]
        logs["candidate-fuzz-arm.log"] = re.sub(r"^Done .*", "interrupted", logs["candidate-fuzz-arm.log"], count=1, flags=re.M)
        with self.assertRaisesRegex(ValueError, "missing bounded fuzz completion"):
            validate(self.data)

    def test_relaxed_promotion_threshold(self):
        self.data["gates"]["x86_core_raw_paired_min"] = 0
        with self.assertRaises(ValueError):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
