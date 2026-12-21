#!/usr/bin/env python3
"""Exercise rsh's host files with an in-process transport, never a device."""
import ast
import contextlib
import importlib.util
import io
import itertools
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "rsh.py"
spec = importlib.util.spec_from_file_location("rsh", SOURCE)
rsh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rsh)


def reply(status=0, text=""):
    return subprocess.CompletedProcess([], status, "", text)


SENT = reply(text="(bootloader) 42\nOKAY\n")
DONE = "annsh 42| 预览 ✓\r\nannsh 42 exit 0 7 ms\r\n".encode("utf-8")


class HostFiles(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="rsh 测试 "))).resolve()
        stack.enter_context(patch.object(tempfile, "tempdir", str(self.root)))
        stack.enter_context(patch.object(subprocess, "Popen", side_effect=AssertionError("not offline")))
        self.run = stack.enter_context(patch.object(subprocess, "run"))
        self.clock = stack.enter_context(patch.object(rsh, "time"))
        self.clock.monotonic.side_effect = itertools.count().__next__
        stack.enter_context(patch.object(rsh, "OUTPUT_TIMEOUT", 3))  # two polls, no wall time
        self.out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.err = stack.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def transport(self, *steps):
        replies = iter(steps)

        def run(argv, **kwargs):
            self.assertEqual(argv[:3], ["fastboot", "-s", "xnuloader"])
            expected, result = next(replies)
            self.assertEqual(argv[3:3 + len(expected)], expected)
            if callable(result):
                path = Path(argv[-1])
                self.assertEqual(path.parent.parent, self.root)
                result = result(path)
            self.assertEqual(kwargs.get("encoding"), "utf-8")
            self.assertEqual(kwargs.get("errors"), "replace")
            return result
        self.run.side_effect = run

    def snapshot(self, path):
        self.assertFalse(path.exists())
        path.write_bytes(DONE)
        return reply()

    def test_exact_limit_uses_direct_log_and_utf8(self):
        text = "é" * 59 + "x"
        self.transport((["oem", "sh " + text], SENT), (["oem", "log"], reply()),
                       (["get_staged"], self.snapshot))
        observe = Mock()
        self.assertEqual(rsh.execute("-", text, observe), 0)
        self.assertEqual(self.out.getvalue(), "预览 ✓\n")
        seen = DONE.decode("utf-8").replace("\r\n", "\n")
        observe.assert_called_once_with(42, seen, seen.index("annsh 42 exit"))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_inbox_reopens_closed_file_and_cleans_both_directories(self):
        for text in ("é" * 60, "one\ntwo"):
            with self.subTest(text=text):
                self.clock.monotonic.side_effect = itertools.count().__next__

                def stage(path):
                    self.assertEqual(path.read_bytes(), text.encode("utf-8") + b"\n")
                    # An open NamedTemporaryFile cannot be renamed this way on Windows.
                    path.rename(path.with_suffix(".check")).rename(path)
                    return reply()

                self.transport((["oem", "push"], reply()), (["stage"], stage),
                               (["oem", "sh inbox"], SENT), (["oem", "log"], reply()),
                               (["get_staged"], self.snapshot))
                self.assertEqual(rsh.execute("-", text), 0)
                self.assertEqual(list(self.root.iterdir()), [])

    def test_stage_rejection_does_not_send_command(self):
        for error in (reply(1), reply(text="FAILED")):
            with self.subTest(error=error):
                self.transport((["oem", "push"], reply()), (["stage"], error))
                self.assertEqual(rsh.execute("-", "one\ntwo"), 2)
                self.assertEqual(list(self.root.iterdir()), [])

    def test_failure_during_stage_cleans_files(self):
        def broken(path):
            self.assertTrue(path.is_file())
            raise OSError("mock stage interrupted")

        self.transport((["oem", "push"], reply()), (["stage"], broken))
        with self.assertRaisesRegex(OSError, "mock stage interrupted"):
            rsh.execute("-", "one\ntwo")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_failed_log_request_is_not_pulled(self):
        self.transport((["oem", "sh test"], SENT), (["oem", "log"], reply(1)),
                       (["oem", "log"], reply()), (["get_staged"], self.snapshot))
        self.assertEqual(rsh.execute("-", "test"), 0)
        self.assertEqual(self.run.call_count, 4)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_failed_partial_download_cannot_complete_later_poll(self):
        for error in (reply(1), reply(text="FAILED")):
            with self.subTest(error=error):
                self.clock.monotonic.side_effect = itertools.count().__next__

                def partial(path):
                    path.write_bytes(DONE)
                    return error

                self.transport((["oem", "sh test"], SENT), (["oem", "log"], reply()),
                               (["get_staged"], partial), (["oem", "log"], reply()),
                               (["get_staged"], reply()))  # no new file
                observe = Mock()
                self.assertEqual(rsh.execute("-", "test", observe), 3)
                observe.assert_not_called()
                self.assertEqual(self.out.getvalue(), "")
                self.assertEqual(list(self.root.iterdir()), [])

    def test_relay_consumes_unicode_and_publishes_only_complete_replies(self):
        # Do not import run-auto: it has top-level code that starts a real round.
        tree = ast.parse(SOURCE.with_name("run-auto.py").read_text(encoding="utf-8"))
        methods = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                   and n.name in ("serve_commands", "serve_pushes")]
        run = self.root / "run"
        run.mkdir()
        command = "ls /tmp/数字"
        filename = str(self.root / "音频 🎵.piece")
        for kind, text in (("cmd", command), ("push", filename)):
            (run / (kind + "-request-1.txt")).write_text(text + "\n", encoding="utf-8")
        calls = Mock(return_value={"rc": 0, "output": "OK"})
        ns = dict(run=run, call=calls, json=json, command_reads=[], re=rsh.re)
        exec(compile(ast.Module(body=methods, type_ignores=[]), "run-auto.py", "exec"), ns)
        published = []
        replace = Path.replace

        def publish(path, target):
            self.assertFalse(target.exists())
            published.append(json.loads(path.read_text(encoding="utf-8")))
            return replace(path, target)

        with patch.object(Path, "replace", publish):
            ns["serve_commands"]()
            ns["serve_pushes"]()
        self.assertEqual(published[0]["text"], command)
        self.assertEqual(published[1]["path"], filename)
        self.assertTrue(published[1]["ok"])
        self.assertEqual([c.args[0] for c in calls.call_args_list],
                         [["oem", "sh", command], ["oem", "push"], ["stage", filename]])
        self.run.assert_not_called()

    def test_relay_uses_utf8_without_starting_a_transport(self):
        run = self.root / "run"
        run.mkdir()
        text = "预览 ✓"
        self.clock.time_ns.return_value = 10
        tag = f"10-{os.getpid()}"

        def answer(_):
            request = run / f"cmd-request-{tag}.txt"
            self.assertEqual(request.read_text(encoding="utf-8"), text + "\n")
            (run / f"cmd-reply-{tag}.json").write_text(json.dumps({"seq": 42}), encoding="utf-8")
            (run / "cmd-42.log").write_bytes(DONE)

        self.clock.sleep.side_effect = answer
        self.assertEqual(rsh.execute(self.root, text), 0)
        self.run.assert_not_called()
        self.assertEqual(self.out.getvalue(), text + "\n")


if __name__ == "__main__":
    unittest.main()
