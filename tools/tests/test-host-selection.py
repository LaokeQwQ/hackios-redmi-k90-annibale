#!/usr/bin/env python3
"""Offline tests for strict host-test selection and the macOS batch."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import re
import runpy
import subprocess
import sys
import unittest
from unittest.mock import patch

runner = runpy.run_path(str(Path(__file__).resolve().parents[1] / "run-host-tests.py"))
root = runner["ROOT"]
select = runner["exact_tests"]


class ExactTests(unittest.TestCase):
    def setUp(self):
        self.one = "tools/tests/test-one.py"
        self.two = "tools/tests/test-two.py"
        self.known = [(root, root / name) for name in (self.one, self.two)]

    def test_only_full_unique_names(self):
        self.assertEqual(select(self.known, [self.two]), [self.known[1]])
        for request in ([], ["one"], ["test-one.py"], [self.one, self.one],
                        ["./" + self.one], [self.one, "tools/tests/test-missing.py"]):
            with self.subTest(request=request), self.assertRaises(ValueError):
                select(self.known, request)
        with self.assertRaises(ValueError):
            select([self.known[0]] * 2, [self.one])

    def test_mac_batch_has_every_requested_script(self):
        text = (root / ".github/workflows/k90-macos.yml").read_text(encoding="utf-8")
        names = re.findall(r"^ +([a-z0-9/-]+/test-[a-z0-9-]+\.py)(?= |$)", text, re.M)
        self.assertIn("hackios-xnu-kernel/tools/tests/test-metal-completion.py", names)
        self.assertIn("hackios-xnu-kernel/tools/tests/test-metal-shared-event.py", names)
        self.assertEqual(len(select(runner["discover"](), names)), len(names))

    def test_first_build_error_and_last_failure_are_visible(self):
        lines = [str(i) for i in range(60)]
        excerpts = runner["failure_lines"]
        self.assertEqual(excerpts(""), [])
        self.assertEqual(excerpts("\n".join(lines[:50])), lines[:50])
        report = excerpts("\n".join(lines))
        self.assertEqual(report[:20], lines[:20])
        self.assertEqual(report[-30:], lines[-30:])
        self.assertEqual(report[20], "... 10 lines omitted ...")

    def test_exit_status(self):
        for codes, cleanup, want in (((0, 0), 0, 0), ((0, 77), 0, 2), ((0, 0), 1, 1),
                                      ((77, 1), 0, 1), (("device", 0), 0, 1),
                                      ((0, "timeout"), 0, 1)):
            results = iter((code, "", 0.1) for code in codes)
            with self.subTest(codes=codes, cleanup=cleanup), patch.object(
                    sys, "argv", ["run-host-tests.py", "--exact", self.one, self.two]), patch.dict(
                    runner["main"].__globals__, discover=lambda: self.known,
                    run=lambda *args: next(results)), patch.object(
                    subprocess, "run", return_value=subprocess.CompletedProcess([], cleanup)), redirect_stdout(io.StringIO()):
                self.assertEqual(runner["main"](), want)


if __name__ == "__main__":
    unittest.main()
