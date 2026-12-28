#!/usr/bin/env python3
"""Offline tests for file-transfer validation and frame-counter reports."""
import base64
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Import without the optional host transport: even direct-mode tests must stay offline.
with patch.dict(sys.modules, {"usbmux": None}):
    fetch = load("fetch")
    health = load("health")


def reply(body, status=0, error=""):
    return subprocess.CompletedProcess(["rsh.py"], status, body, error)


class FetchTests(unittest.TestCase):
    def invoke(self, replies, previous=None):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "received.bin"
            partial = target.with_name(target.name + ".partial")
            if previous is not None:
                target.write_bytes(previous)
            output, errors = io.StringIO(), io.StringIO()
            with patch.object(fetch.sys, "argv", ["fetch.py", "test-round", "/test", str(target)]), \
                    patch.object(fetch.subprocess, "run", side_effect=replies) as run, \
                    contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                status = fetch.main()
            return status, target.read_bytes() if target.exists() else None, \
                partial.read_bytes() if partial.exists() else None, \
                output.getvalue() + errors.getvalue(), run.call_args_list

    def assert_rejected(self, response, diagnostic, retry=False):
        for previous in (None, b"existing artifact"):
            with self.subTest(previous=previous):
                attempts = 4 if retry else 1
                status, data, partial, output, calls = self.invoke([response] * attempts, previous)
                self.assertEqual(status, 1)
                self.assertEqual(data, previous)
                self.assertEqual(partial, b"")
                self.assertIn(diagnostic, output)
                self.assertIn("incomplete", output)
                self.assertEqual([c.args[0][-1] for c in calls], ["0"] * attempts)

    def test_command_failure_preserves_diagnostics_and_target(self):
        for status in (1, 2, 3):
            with self.subTest(status=status):
                response = reply("cat 0 YWJj\ncat end 3 next 3\n", status,
                                 "rsh: command did not complete\n")
                self.assert_rejected(response, "rsh: command did not complete", retry=True)

    def test_bytes_beyond_advertised_size_are_rejected(self):
        self.assert_rejected(reply("cat 0 YWJj\ncat end 2 next 3\n"), "size 2")

    def test_no_progress_stops_before_another_request(self):
        self.assert_rejected(reply("cat end 1 next 0\n"), "no progress")

    def test_invalid_base64_is_reported(self):
        for encoded in ("YWJj!", "YQ", "!!!!", "YWJj\ufffd"):
            with self.subTest(encoded=encoded):
                self.assert_rejected(reply(f"cat 0 {encoded}\ncat end 3 next 3\n"), "base64")

    def test_missing_footer_is_rejected(self):
        self.assert_rejected(reply("cat 0 YWJj\n"), "no end line", retry=True)

    def test_missing_chunk_is_rejected(self):
        self.assert_rejected(reply("cat 3 YWJj\ncat end 6 next 6\n"), "expected offset 0", retry=True)

    def test_missing_chunk_preserves_contiguous_prefix(self):
        for previous in (None, b"existing artifact"):
            with self.subTest(previous=previous):
                dropped = reply("cat 3 ZGVm\ncat 9 amts\ncat end 12 next 12\n")
                status, data, partial, output, calls = self.invoke(
                    [reply("cat 0 YWJj\ncat end 12 next 3\n")] + [dropped] * 4, previous)
                self.assertEqual(status, 1)
                self.assertEqual(data, previous)
                self.assertEqual(partial, b"abcdef")
                self.assertIn("expected offset 6, got 9", output)
                self.assertIn("incomplete: saved 6 verified bytes", output)
                self.assertIn("received.bin.partial", output)
                self.assertEqual([c.args[0][-1] for c in calls], ["0", "3", "3", "3", "3"])

    def test_invalid_base64_preserves_contiguous_prefix(self):
        for previous in (None, b"existing artifact"):
            with self.subTest(previous=previous):
                status, data, partial, output, calls = self.invoke([
                    reply("cat 0 YWJj\ncat end 9 next 3\n"),
                    reply("cat 3 ZGVm\ncat 6 !!!!\ncat end 9 next 9\n")], previous)
                self.assertEqual(status, 1)
                self.assertEqual(data, previous)
                self.assertEqual(partial, b"abcdef")
                self.assertIn("invalid base64 at offset 6", output)
                self.assertIn("incomplete: saved 6 verified bytes", output)
                self.assertEqual([c.args[0][-1] for c in calls], ["0", "3"])

    def test_failure_after_progress_keeps_existing_target(self):
        for previous in (None, b"existing artifact"):
            with self.subTest(previous=previous):
                failed = reply("cat 3 ZGVm\ncat end 6 next 6\n", 2, "rsh: loader refused command\n")
                status, data, partial, output, calls = self.invoke(
                    [reply("cat 0 YWJj\ncat end 6 next 3\n")] + [failed] * 4, previous)
                self.assertEqual(status, 1)
                self.assertEqual(data, previous)
                self.assertEqual(partial, b"abc")
                self.assertIn("rsh: loader refused command", output)
                self.assertIn("incomplete: saved 3 verified bytes", output)
                self.assertEqual([c.args[0][-1] for c in calls], ["0", "3", "3", "3", "3"])

    def test_invalid_footer_preserves_only_completed_responses(self):
        responses = (
            ("cat 3 ZGVm\n", "no end line"),
            ("cat 3 ZGVm\ncat end 9 next 7\n", "no end line"),
            ("cat 3 ZGVm\ncat end 5 next 6\n", "size 5"),
            ("cat end 9 next 3\n", "no progress"),
        )
        for body, diagnostic in responses:
            for previous in (None, b"existing artifact"):
                with self.subTest(body=body, previous=previous):
                    attempts = 4 if diagnostic == "no end line" else 1
                    status, data, partial, output, calls = self.invoke(
                        [reply("cat 0 YWJj\ncat end 9 next 3\n")] + [reply(body)] * attempts, previous)
                    self.assertEqual(status, 1)
                    self.assertEqual(data, previous)
                    self.assertEqual(partial, b"abc")
                    self.assertIn(diagnostic, output)
                    self.assertIn("incomplete: saved 3 verified bytes", output)
                    self.assertEqual([c.args[0][-1] for c in calls], ["0"] + ["3"] * attempts)

    def test_partial_write_failure_keeps_original_diagnostic_and_status(self):
        with patch.object(fetch.Path, "replace", side_effect=OSError("write denied")):
            status, data, partial, output, calls = self.invoke([reply("cat 3 YWJj\n")] * 4)
        self.assertEqual(status, 1)
        self.assertIsNone(data)
        self.assertIsNone(partial)
        self.assertIn("expected offset 0", output)
        self.assertIn("incomplete: could not write", output)
        self.assertIn("write denied", output)
        self.assertEqual(len(calls), 4)

    def test_retry_replaces_an_unfinished_response(self):
        status, data, partial, _, calls = self.invoke([
            reply("cat 0 eHl6\n"),
            reply("cat 0 YWJj\ncat end 3 next 3\n"),
        ])
        self.assertEqual((status, data, partial), (0, b"abc", None))
        self.assertEqual([c.args[0][-1] for c in calls], ["0", "0"])

    def test_successful_file_uses_contiguous_chunk_offsets(self):
        payload = bytes(range(100))
        replies = []
        for offset in (0, 48, 96):
            chunk = payload[offset:offset + 48]
            encoded = base64.b64encode(chunk).decode("ascii")
            replies.append(reply(f"cat {offset} {encoded}\ncat end 100 next {offset + len(chunk)}\n"))
        status, data, partial, output, calls = self.invoke(replies, b"older file")
        self.assertEqual(status, 0)
        self.assertEqual(data, payload)
        self.assertIsNone(partial)
        self.assertNotIn("incomplete", output)
        self.assertEqual([c.args[0][-1] for c in calls], ["0", "48", "96"])

    def test_utf8_round_and_transfer_with_legacy_windows_pipes(self):
        # Exercise the real child process boundary, but only with this offline stand-in.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "fetch.py").write_bytes((HERE / "fetch.py").read_bytes())
            # Child imports are independent of the in-process transport mock.
            (root / "usbmux.py").write_text(
                "def select_direct_transport(): return 'fastboot', None\n", encoding="utf-8")
            (root / "rsh.py").write_text(
                "import sys\n"
                "if sys.argv[2] == 'outbox':\n"
                "    print('unavailable:', sys.argv[3])\n"
                "    sys.exit(1)\n"
                "assert sys.argv[2] == 'cat' and sys.argv[4] == '0'\n"
                "print('cat 0 AP8=')\n"
                "print('cat end 2 next 2')\n", encoding="utf-8")
            (root / "run").mkdir()
            (root / "run/reboot.json").write_text(
                '{"left":"running-held","note":"\u4e2d\u6587"}', encoding="utf-8")
            device = "/tmp/\u58f0\u97f3\U0001f3b5.raw"
            target = root / "\u5bfc\u51fa \U0001f3b5.raw"
            env = dict(os.environ, PYTHONIOENCODING="cp936", PYTHONUTF8="0", PATH="",
                       PYTHONPATH="", PYTHONNOUSERSITE="1")
            result = subprocess.run([sys.executable, "-S", "fetch.py", ".", device, str(target)],
                                    cwd=root, env=env, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"unavailable: {device}", result.stderr.decode("utf-8"))
            self.assertIn(f"{device}: 2 bytes to {target}", result.stdout.decode("utf-8"))
            self.assertEqual(target.read_bytes(), b"\x00\xff")

    def test_source_must_keep_declared_size(self):
        for size in (3, 5, 10):
            status, data, partial, output, _ = self.invoke([
                reply("cat 0 YWJj\ncat end 6 next 3\n"),
                reply(f"cat end {size} next 3\n")], b"old")
            self.assertEqual((status, data, partial), (1, b"old", b"abc"))
            self.assertIn("size changed", output)

    def test_ambiguous_footer_is_not_a_complete_file(self):
        self.assert_rejected(reply("cat end 0 next 0\ncat end 0 next 0\n"), "duplicate footer")
        self.assert_rejected(reply("cat end 3 next 3\ncat 0 YWJj\n"), "after footer")

    def test_local_commit_failure_preserves_destination(self):
        with patch.object(fetch.Path, "replace", side_effect=OSError("target busy")):
            status, data, partial, output, _ = self.invoke([reply("cat end 0 next 0\n")], b"old")
        self.assertEqual((status, data, partial), (1, b"old", None))
        self.assertIn("target busy", output)

    def test_bad_path_never_sends_a_different_name(self):
        for path in ("/tmp/a b", "/tmp/a\nb", "/tmp/a\tb"):
            with patch.object(fetch.sys, "argv", ["fetch.py", "-", path, "unused"]), \
                    patch.object(fetch.subprocess, "run") as run, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fetch.main(), 1)
                run.assert_not_called()

    def test_fast_path_is_private_and_never_uses_stale_or_short_files(self):
        for mode in ("ok", "stale", "failed", "short", "missing", "no-log", "wrong-path"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / "音频 01.raw"
                target.write_bytes(b"old")
                for suffix in (".log", ".staged"):
                    (root / (target.name + suffix)).write_bytes(b"mine")
                commands = []

                def transfer(*args):
                    commands.append(args[0])
                    if args[0] == "get_staged":
                        dest = Path(args[1])
                        self.assertEqual(dest.parent.parent.resolve(), root.resolve())
                        self.assertFalse(dest.exists())
                        if dest.name == "snapshot.log":
                            log = "outbox: 3 bytes for the host at 0x10\n"
                            if mode == "stale":
                                log += "outbox: 5 bytes for the host at 0x20\n"
                            dest.write_text(log, encoding="utf-8")
                            if mode == "no-log":
                                return reply("", 1)
                        elif mode != "missing":
                            dest.write_bytes(b"ab" if mode == "short" else b"abc")
                            if mode == "failed":
                                return reply("", error="FAILED")
                    return reply("")

                remote = "/wrong" if mode == "wrong-path" else "/test"
                with patch.object(fetch.sys, "argv", ["fetch.py", "-", "/test", str(target)]), \
                        patch.object(fetch, "fastboot", side_effect=transfer), \
                        patch.object(fetch, "rsh", side_effect=[
                            reply(f"outbox {remote}: 3 of 3 bytes\n"), reply("cat 0 eHl6\ncat end 3 next 3\n")]), \
                        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(fetch.main(), 0)
                self.assertEqual(target.read_bytes(), b"abc" if mode == "ok" else b"xyz")
                self.assertEqual(commands.count("get_staged"), 0 if mode == "wrong-path" else
                                 1 if mode in ("no-log", "stale") else 2)
                for suffix in (".log", ".staged"):
                    self.assertEqual((root / (target.name + suffix)).read_bytes(), b"mine")
                self.assertEqual(len(list(root.iterdir())), 3)

    def test_direct_pull_publishes_only_complete_files(self):
        for mode in ("complete", "empty", "short", "missing", "failed", "busy"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / "received 01.bin"
                target.write_bytes(b"old")
                sibling = root / ".received 01.bin.part"
                sibling.write_bytes(b"keep")
                mux = Mock()
                mux.UsbmuxError = OSError
                mux.select_direct_transport.return_value = ("usbmux", object())

                occupied = []
                payload = {"empty": b"", "short": b"ab"}.get(mode, b"abc")

                def pull(path, dest):
                    occupied.append(Path(dest).exists())
                    if mode != "missing":
                        Path(dest).write_bytes(payload)
                    if mode == "failed":
                        raise OSError("interrupted")
                    return 0 if mode == "empty" else 3

                client = mux.K90SideChannelClient.return_value
                client.pull_file.side_effect = pull
                busy = patch.object(Path, "replace", side_effect=OSError("busy"))
                output = io.StringIO()
                with patch.object(fetch, "usbmux", mux), patch.object(
                        sys, "argv", ["fetch.py", "-", "/test", str(target)]), patch.object(
                        subprocess, "run", side_effect=AssertionError("unexpected transport")), \
                        (busy if mode == "busy" else contextlib.nullcontext()), \
                        contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                    result = fetch.main()
                client.pull_file.assert_called_once()
                remote, staged = client.pull_file.call_args.args
                self.assertEqual(remote, "/test")
                self.assertEqual(Path(staged).parent.parent.resolve(), root.resolve())
                self.assertEqual(occupied, [False])
                complete = mode in ("complete", "empty")
                self.assertEqual(result, 0 if complete else 1)
                self.assertEqual(target.read_bytes(), payload if complete else b"old")
                self.assertEqual(sibling.read_bytes(), b"keep")
                self.assertEqual(set(root.iterdir()), {target, sibling})
                if complete:
                    self.assertIn(f"bytes to {target}", output.getvalue())
                else:
                    self.assertNotIn("bytes to ", output.getvalue())

    def test_nonobject_round_record_cannot_select_a_direct_transport(self):
        for record in ("[]", "null"):
            for enabled in (False, True):
                with self.subTest(record=record, enabled=enabled), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    (root / "run").mkdir()
                    (root / "run/reboot.json").write_text(record, encoding="utf-8")
                    target = root / "received.bin"
                    target.write_bytes(b"old")
                    mux = Mock()
                    with patch.object(fetch, "usbmux", mux if enabled else None), patch.object(
                            sys, "argv", ["fetch.py", tmp, "/test", str(target)]), patch.object(
                            fetch, "rsh", return_value=reply("", status=1)) as relay, patch.object(
                            subprocess, "run", side_effect=AssertionError("unexpected transport")), \
                            contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(fetch.main(), 1)
                    mux.select_direct_transport.assert_not_called()
                    self.assertTrue(all(call.args[1] == "cat" for call in relay.call_args_list))
                    self.assertEqual(target.read_bytes(), b"old")

    def test_empty_file_is_valid(self):
        status, data, partial, output, calls = self.invoke([reply("cat end 0 next 0\n")])
        self.assertEqual(status, 0)
        self.assertEqual(data, b"")
        self.assertIsNone(partial)
        self.assertNotIn("incomplete", output)
        self.assertEqual(len(calls), 1)


class CounterResetTests(unittest.TestCase):
    def resets(self, numbers):
        text = "\n".join(f"tl: s {number} backboardd at {second * 1000000}"
                         for second, number in enumerate(numbers, 1))
        return health.restarts(text)

    def test_counter_is_compared_with_immediately_previous_value(self):
        self.assertEqual(self.resets([1, 100, 2]), [3.0])

    def test_each_reset_is_reported_after_the_counter_grows_again(self):
        self.assertEqual(self.resets([1, 100, 2, 50, 3]), [3.0, 5.0])

    def test_growth_duplicates_and_empty_input_have_no_resets(self):
        for numbers in ([], [1], [1, 2, 100], [1, 100, 100, 101]):
            with self.subTest(numbers=numbers):
                self.assertEqual(self.resets(numbers), [])


if __name__ == "__main__":
    unittest.main()
