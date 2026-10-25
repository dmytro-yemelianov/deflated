#!/usr/bin/env python3
"""Check v25 generation, scalar worker contracts and evidence corruption."""
import copy
import gzip
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zlib

from archive_v25_same_executable import OUTPUT, validate
from library_v25_generate import generate


class SameExecutableEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))

    def setUp(self):
        self.data = copy.deepcopy(self.receipt)

    def mutate_first_run(self, transform):
        run = self.data["hosts"]["x86"]["runs"][0]
        rows = [json.loads(line) for line in run["stdout"].splitlines()]
        transform(rows)
        run["stdout"] = "\n".join(json.dumps(r) for r in rows) + "\n"

    def test_missing_mode_arm(self):
        self.mutate_first_run(lambda rows: rows.pop())
        with self.assertRaisesRegex(ValueError, "mode order"):
            validate(self.data)

    def test_duplicate_packet_cannot_replace_another(self):
        runs = self.data["hosts"]["x86"]["runs"]
        runs[1] = copy.deepcopy(runs[0])
        with self.assertRaisesRegex(ValueError, "packet roster"):
            validate(self.data)

    def test_workspace_must_be_shared(self):
        self.mutate_first_run(lambda rows: rows[1].update(workspace_address=rows[1]["workspace_address"]+8))
        with self.assertRaisesRegex(ValueError, "not shared"):
            validate(self.data)

    def test_alias_control_uses_same_entry(self):
        def change(rows):
            next(r for r in rows if r["comparison"] == "aa" and r["arm"] == "right")["function_address"] += 16
        self.mutate_first_run(change)
        with self.assertRaisesRegex(ValueError, "alias or entry"):
            validate(self.data)

    def test_one_executable(self):
        self.data["hosts"]["x86"]["runs"][0]["command"][-4] += "-other"
        with self.assertRaisesRegex(ValueError, "more than one executable"):
            validate(self.data)

    def test_assembly_binding(self):
        self.data["assembly_x86"]["binary_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "assembly binary"):
            validate(self.data)

    def test_missing_preflight(self):
        self.data["hosts"]["arm"]["checks"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete checks"):
            validate(self.data)

    def test_outlined_callee_cannot_disappear(self):
        self.data["assembly_x86"]["functions"]["portable-initialized.old"]["callees"].clear()
        with self.assertRaisesRegex(ValueError, "outlined callee pair"):
            validate(self.data)


class GeneratedWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.generated = generate(cls.root / "probe")
        subprocess.run(["cargo", "build", "--release", "--manifest-path", str(cls.root / "probe/Cargo.toml")],
                       check=True, capture_output=True)
        cls.binary = cls.root / "probe/target/release/library-mode-probe"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_replay_generated_sources(self):
        receipt = json.loads(gzip.decompress(OUTPUT.read_bytes()))
        self.assertEqual(self.generated["files"], receipt["hosts"]["arm"]["generated"]["files"])

    def test_worker_correspondence_cases(self):
        body = bytes((i * 43 + i // 137) % 251 for i in range(12000))
        expected = self.root / "expected"
        packet = self.root / "packet"
        for data, level, strategy in [(body, 0, zlib.Z_DEFAULT_STRATEGY), (body, 6, zlib.Z_FIXED),
                                      (body, 6, zlib.Z_DEFAULT_STRATEGY), (b"", 6, zlib.Z_DEFAULT_STRATEGY)]:
            c = zlib.compressobj(level, wbits=-15, strategy=strategy)
            packet.write_bytes(c.compress(data) + c.flush())
            expected.write_bytes(data)
            r = subprocess.run([str(self.binary), "--check", str(packet), str(expected)], check=True, capture_output=True, text=True)
            self.assertGreater(json.loads(r.stdout)["checks"], 0)
        packet.write_bytes(b"\x03\x02\x00" + bytes(128))
        expected.write_bytes(b"")
        subprocess.run([str(self.binary), "--check", str(packet), str(expected)], check=True, capture_output=True)

    def test_wrong_expected_bytes_fail_before_timing(self):
        c = zlib.compressobj(6, wbits=-15)
        packet, expected = self.root / "bad-packet", self.root / "bad-expected"
        packet.write_bytes(c.compress(b"hello world") + c.flush())
        expected.write_bytes(b"xello world")
        r = subprocess.run([str(self.binary), "--measure", str(packet), str(expected)], capture_output=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, b"")


if __name__ == "__main__":
    unittest.main()
