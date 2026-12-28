#!/usr/bin/env python3
"""Offline tests for strict host-test selection and the macOS batch."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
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
        self.assertIn("hackios-xnu-userland/tools/tests/test-camera-graph.py", names)
        self.assertIn("hackios-xnu-userland/tools/tests/test-camera-switch-teardown.py", names)
        self.assertEqual(len(select(runner["discover"](), names)), len(names))

    def test_upstream_and_fork_discovery(self):
        names = [
            "tools/tests/test-issue-report.py", "tools/k90auto/tests/test-package-services.py",
            "tools/tests/test-check-docs.py", "tools/test-device-boot-once.py",
            "hackios-xnu-userland/tools/apfs/test_wfs_clone.py",
            "hackios-xnu-userland/tools/apfs/test_wfs_random.py",
            "hackios-xnu-userland/tools/mesa/tests/test-ir3-a830-fixes.py",
            "hackios-xnu-userland/tools/mesa/tests/test-ir3-uclz.py",
            "hackios-xnu-userland/tools/mesa/tests/test-ir3-output-contracts.py",
        ]
        known = runner["discover"]()
        self.assertEqual(len(select(known, names)), len(names))
        self.assertFalse({p.name for repo, p in known if repo == root} & runner["TOP_EXCLUDED"])
        # The LK rehearsal is a host-only fake, unlike a live boot or USB probe.
        rehearsal = (root / "tools/test-device-boot-once.py").read_text(encoding="utf-8")
        self.assertIn('"--no-usb-watch"', rehearsal)
        self.assertIn('"--fastboot", str(self.fake)', rehearsal)

    def test_darwin_only_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            native = base / "TrollStore/tests/test-ipa-file.sh"
            native.parent.mkdir(parents=True)
            native.touch()
            with patch.dict(runner["discover"].__globals__, ROOT=base, KERNEL=base / "k", USERLAND=base / "u"):
                for platform in ("darwin", "linux"):
                    with self.subTest(platform=platform), patch.object(sys, "platform", platform):
                        paths = [p for _, p in runner["discover"]()]
                        self.assertEqual(paths, [native] if platform == "darwin" else [])

    def test_wfs_uses_disposable_tool_and_requires_checker(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout="")) as launch:
            scratch = Path(tmp)
            repo = scratch / "userland"
            checker = repo / "xnu-deps/build/apfsprogs/apfsck/apfsck"
            path = repo / "tools/apfs/test_wfs_clone.py"
            env = {"APFS_TOOL": "outside"}
            with patch.dict(runner["run"].__globals__, USERLAND=repo):
                code, message, _ = runner["run"](repo, path, scratch, env)
                self.assertEqual(code, 77)
                self.assertIn("missing apfsck", message)
                launch.assert_not_called()
                checker.parent.mkdir(parents=True)
                checker.touch()
                self.assertEqual(runner["run"](repo, path, scratch, env)[0], 0)
            self.assertEqual(launch.call_args.kwargs["env"]["APFS_TOOL"], str(scratch / "apfs-tool"))
            self.assertEqual(env["APFS_TOOL"], "outside")
            command = launch.call_args.args[0]
            self.assertIn("tools/apfs/build-tool.sh", command[2])
            self.assertEqual(command[-2:], [sys.executable, str(path)])

    def test_ir3_requires_local_archive(self):
        repo = runner["USERLAND"]
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout="")) as launch:
            scratch = Path(tmp)
            for name in runner["IR3_TESTS"]:
                path = repo / "tools/mesa/tests" / name
                with self.subTest(name=name):
                    launch.reset_mock()
                    self.assertEqual(runner["run"](repo, path, scratch, {})[:2], (77, "missing IR3_MESA_ARCHIVE"))
                    launch.assert_not_called()
                    env = {"IR3_MESA_ARCHIVE": "mesa.tar.xz"}
                    self.assertEqual(runner["run"](repo, path, scratch, env)[0], 0)
                    self.assertEqual(launch.call_args.args[0][-4:],
                                     ["--archive", "mesa.tar.xz", "--work-dir", str(scratch / path.stem)])
                    self.assertEqual(launch.call_args.kwargs["timeout"], 3600)

    def test_native_partial_skip_is_not_a_pass(self):
        classify = runner["classify"]
        for summary in ("OK (skipped=1)", "OK (skipped=12, expected failures=1)",
                        "SKIP: optional Android APK build", "SKIP: local XNU database not present"):
            output = "Ran 13 tests in 0.10s\n\n" + summary + "\n"
            self.assertEqual(classify(0, output), ("SKIP", summary))
            for code in (1, "timeout", "device"):
                self.assertEqual(classify(code, output)[0], "FAIL")
        self.assertEqual(classify(77, "SKIP: no Darwin\n"), ("SKIP", "SKIP: no Darwin"))
        for line in ("No skips", "skipped 1 frame", "OK (skipped=0)", "fixture: OK (skipped=1)", "OK",
                     "SoC log packet, skipped: 13 bytes", "[PASS] banks in use are skipped"):
            self.assertEqual(classify(0, line)[0], "PASS")

    def test_empty_discovery_and_windows_summaries_are_incomplete(self):
        classify = runner["classify"]
        for summary in ("Ran 0 tests in 0.000s", "NO TESTS RAN", "no tests ran in 1.2s",
                        "OK (skipped=2)", "SKIP: no optional SDK"):
            with self.subTest(summary=summary):
                text = "start\r\n" + summary + "\r\n\r\nOK\r\n"
                self.assertEqual(classify(0, text), ("SKIP", summary))
                self.assertEqual(classify(1, text)[0], "FAIL")
        for line in ("Ran 10 tests in 0.000s", "fixture reports: no tests ran in 1.2s"):
            self.assertEqual(classify(0, line), ("PASS", ""))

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
