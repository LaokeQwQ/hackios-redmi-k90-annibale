#!/usr/bin/env python3
"""Exercise the real runner and report checker against a disposable issue inventory."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1]


class HostReport(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.root = Path(space.name)
        self.tools = self.root / "tools"
        self.tools.mkdir()
        for name in ("issue-coverage.py", "run-host-tests.py", "check-batch-clean.py"):
            shutil.copyfile(TOOLS / name, self.tools / name)
        self.matrix = self.root / "docs/progress/2026-12-24-issue-coverage.md"
        self.matrix.parent.mkdir(parents=True)
        self.out = self.root / "result.json"
        self.one = self.tools / "release/test-one.py"
        self.two = self.tools / "release/test-two.py"
        self.one.parent.mkdir()
        self.one.write_text("print('private-test-output')\n", encoding="utf-8")
        self.two.write_text("raise SystemExit(0)\n", encoding="utf-8")
        text = ("**3 条 Issue（2 开放、1 关闭），0 条评论**\n"
                "**0 条已接入、3 条部分覆盖、0 条待定位、0 条平台限制**\n")
        for n, tests in enumerate(("\x60R:one\x60", "\x60R:one\x60 \x60R:two\x60", "manual"), 1):
            url = f"https://github.com/iola1999/hackios-redmi-k90-annibale/issues/{n}"
            state = "关闭" if n == 2 else "开放"
            text += (f"| [#{n}]({url}) | {state} | 0 | private-row-text | 部分 | {tests} | "
                     "manual | 2026-12-24T00:00:00Z |\n")
        self.matrix.write_text(text, encoding="utf-8")

    def invoke(self, code, *args):
        proc = subprocess.run([sys.executable, *args], cwd=self.root, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=25, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, code, proc.stdout)
        return proc.stdout

    def generate(self, code=0):
        self.invoke(code, self.tools / "run-host-tests.py", "--issue-matrix", "--issue-report", self.out)
        return json.loads(self.out.read_bytes())

    def verify(self, code=0):
        return self.invoke(code, self.tools / "issue-coverage.py", "--report", self.out)

    def test_dedup_and_privacy(self):
        obj = self.generate()
        self.assertEqual(len(obj["tests"]), 2)
        self.assertEqual(obj["device"], "NOT_TESTED")
        self.assertEqual(obj["issues"]["3"], {"host": "NO-TEST", "tests": []})
        self.assertIn("HOST-PASS (2): #1 #2", self.verify())
        for value in ("private-test-output", "private-row-text", self.root.name):
            self.assertNotIn(value, self.out.read_text(encoding="ascii"))

    def test_propagate_skip(self):
        self.two.write_text("raise SystemExit(77)\n", encoding="utf-8")
        self.assertEqual(self.generate(2)["issues"]["2"]["host"], "HOST-INCOMPLETE")
        self.assertIn("HOST-INCOMPLETE (1): #2", self.verify(2))

    def test_failure_and_non_utf8_output(self):
        self.two.write_text("import sys\nsys.stdout.buffer.write(bytes([255]))\nraise SystemExit(1)\n")
        self.assertEqual(self.generate(1)["issues"]["2"]["host"], "HOST-FAIL")
        self.assertIn("HOST-FAIL (1): #2", self.verify(1))

    def test_report_requires_all_issues_and_all_scripts(self):
        original = self.generate()
        for key in ("issues", "tests", "inputs"):
            bad = copy.deepcopy(original)
            bad[key].popitem()
            self.out.write_text(json.dumps(bad))
            self.assertIn("issue coverage:", self.verify(1))
        for key, value in (("device", "PASS"), ("format", True), ("extra", "field")):
            self.out.write_text(json.dumps({**original, key: value}))
            self.assertIn("issue coverage:", self.verify(1))
        self.out.write_text('{"format": 1, ' + json.dumps(original)[1:])
        self.assertIn("duplicate report field", self.verify(1))

    def test_reject_inconsistent_issue_verdict_and_mapping(self):
        report = self.generate()
        report["issues"]["3"]["host"] = "HOST-PASS"
        self.out.write_text(json.dumps(report))
        self.assertIn("inconsistent verdict", self.verify(1))
        report["issues"]["3"] = report["issues"]["1"]
        self.out.write_text(json.dumps(report))
        self.assertIn("inconsistent verdict", self.verify(1))

    def test_script_and_row_changes(self):
        self.generate()
        old = self.one.read_bytes()
        self.one.write_bytes(old.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.verify()
        self.one.write_bytes(old + b"# changed\n")
        self.assertIn("stale report", self.verify(1))
        self.one.write_bytes(old)
        self.matrix.write_bytes(self.matrix.read_bytes().replace(b"private-row-text", b"new-issue"))
        self.assertIn("stale report", self.verify(1))

    def test_no_report_if_input_changed_during_run(self):
        self.two.write_text("from pathlib import Path\np = Path(__file__).with_name('test-one.py')\n"
                            "p.write_bytes(b'print(1)')\n")
        self.invoke(2, self.tools / "run-host-tests.py", "--issue-matrix", "--issue-report", self.out)
        self.assertFalse(self.out.exists())

    def test_exclusive_output_and_complete_selection(self):
        runner = self.tools / "run-host-tests.py"
        self.invoke(2, runner, "--issue-report", self.out)
        self.invoke(2, runner, "--issue-matrix", "--issue-report", self.out, "one")
        self.assertFalse(self.out.exists())
        self.out.write_bytes(b"prior")
        self.invoke(2, runner, "--issue-matrix", "--issue-report", self.out)
        self.assertEqual(self.out.read_bytes(), b"prior")


if __name__ == "__main__":
    unittest.main()
