#!/usr/bin/env python3
"""Exercise worker status and Linux parent-image contamination in RSS accounting."""
import platform
import sys
import unittest

from library_holdout_checks import peak_rss


class PeakRssTests(unittest.TestCase):
    def test_worker_exit_status_is_retained(self):
        status, rss = peak_rss([sys.executable, "-c", "raise SystemExit(2)"])
        self.assertEqual(status, 2)
        self.assertGreater(rss, 0)

    @unittest.skipUnless(platform.system() == "Linux", "Linux fork/exec regression")
    def test_large_python_parent_is_not_charged_to_worker(self):
        parent = bytearray(64 << 20)
        for page in range(0, len(parent), 4096):
            parent[page] = 1
        status, rss = peak_rss(["/bin/true"])
        self.assertEqual(status, 0)
        self.assertLess(rss, len(parent) // 2)


if __name__ == "__main__":
    unittest.main()
