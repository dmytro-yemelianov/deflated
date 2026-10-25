#!/usr/bin/env python3
"""Reject missing v24 evidence and distinguish instructions from relocations."""
import copy
import gzip
import json
import unittest

from archive_v24_specialized_fallthrough import OUTPUT, normalize_instructions, passes, validate


class SpecializedFallthroughTests(unittest.TestCase):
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
        self.data["screens"]["core"]["report"]["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_changed_candidate_source(self):
        self.data["candidate_sources"]["crates/deflate-core/src/block.rs"] += "\n"
        with self.assertRaisesRegex(ValueError, "patch does not recreate"):
            validate(self.data)

    def test_missing_instruction(self):
        self.data["assembly"]["candidate"]["mnemonic_ops"].pop()
        with self.assertRaisesRegex(ValueError, "assembly binding/normalization"):
            validate(self.data)

    def test_wrong_assembly_binary(self):
        self.data["assembly"]["candidate"]["binary_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "assembly binding/normalization"):
            validate(self.data)

    def test_restored_binary_identity(self):
        self.data["restored_binaries"]["x86"]["library_decode_reuse"] = "0" * 64
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_relaxed_guard(self):
        self.data["gates"]["other_paired_min"] = -.10
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_relocations_hashes_and_byte_continuations(self):
        first = '''1000: ff 15 46 05 07 00 call *0x70546(%rip) # target
1006: 75 08 jne 1010 <_ZN4test17h0123456789abcdefE+0x10>
1008: 00 00 00
'''
        second = '''2000: ff 15 16 04 07 00 call *0x70416(%rip) # relocated
2006: 75 08 jne 2010 <_ZN4test17hfedcba9876543210E+0x10>
2008: 11 22 33
'''
        self.assertEqual(len(normalize_instructions(first)), 2)
        self.assertEqual(normalize_instructions(first), normalize_instructions(second))

    def test_branch_target_change_is_not_normalized_away(self):
        first = '1000: 75 08 jne 1010 <_ZN4test17h0123456789abcdefE+0x10>'
        self.assertNotEqual(normalize_instructions(first), normalize_instructions(first.replace('+0x10', '+0x11')))


if __name__ == "__main__":
    unittest.main()
