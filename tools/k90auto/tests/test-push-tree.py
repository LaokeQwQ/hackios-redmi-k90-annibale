#!/usr/bin/env python3
"""Offline tests for push-tree.py, the shared transfer in devpush.py and push-weights.py's use of it.

No device is touched: every rsh.py and fastboot run goes to FakePhone, which keeps annsh's file
builtins (ls, mkdir -p, rm, pull PATH [OFFSET], mv) over a dictionary and the kernel inbox as bytes.
Its "untar" runs annsh's own unpacker (hackios-xnu-userland/userland/src/apps/annsh_untar.inc),
built for this machine, over a copy of the target directory, so the archives devpush.py writes are
read by the code the phone runs.
"""
import atexit
import contextlib
import importlib.util
import io
import json
import os
import posixpath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import zlib
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import devpush  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


push_tree = load("push_tree", "push-tree.py")
push_weights = load("push_weights", "push-weights.py")

DEVICE = "/private/var/annibale/baseband/Mav25"
UNTAR_SOURCE = HERE.parents[1] / "hackios-xnu-userland/userland/src/apps"
UNTAR_HARNESS = r"""
#include <stdarg.h>
#include <stdio.h>
#include <unistd.h>

static void out(const char *format, ...)
{
    va_list ap;
    va_start(ap, format);
    vprintf(format, ap);
    va_end(ap);
    putchar('\n');
}

/* annsh runs as root on the phone; here the owner is checked in the archive instead */
#define fchown(fd, uid, gid) ((void)(fd), (void)(uid), (void)(gid), 0)
#define lchown(path, uid, gid) ((void)(path), (void)(uid), (void)(gid), 0)
#include "annsh_untar.inc"

int main(int argc, char **argv)
{
    return argc == 3 ? do_untar(argv[1], argv[2]) : 2;
}
"""
_untar_build = {}
REAL_RUN = subprocess.run   # the tests replace subprocess.run with FakePhone.run


def untar_binary():
    """annsh's unpacker built once for this machine."""
    if os.name == "nt":
        raise unittest.SkipTest("annsh_untar.inc needs POSIX file APIs; run these integration cases in WSL")
    if "path" not in _untar_build:
        build = Path(tempfile.mkdtemp(prefix="push-tree-untar-"))
        atexit.register(shutil.rmtree, build, True)
        (build / "untar.c").write_text(UNTAR_HARNESS)
        REAL_RUN(["cc", "-O1", "-Wall", "-Wextra", "-Werror", "-I", str(UNTAR_SOURCE),
                        "-o", str(build / "untar"), str(build / "untar.c")], check=True)
        _untar_build["path"] = build / "untar"
    return _untar_build["path"]


class FakePhone:
    """The phone as devpush.py meets it through rsh.py and fastboot."""

    def __init__(self):
        self.dirs = {"/", "/private", "/private/var", "/private/var/tmp"}
        self.files = {}
        self.inbox = b""
        self.seq = 0
        self.events = []            # ("cmd", line), ("script", text), ("piece", length) in order
        self.fastboot_calls = []
        self.rsh_targets = []
        self.fail_mkdir = False
        self.pull_error = None      # annsh's own failure wording is appended to the pull line
        self.stage_fails = False
        self.short_after_mv = False
        self.no_untar = False       # a root image whose annsh predates the untar built-in
        self.corrupt_piece = False  # a piece whose last byte changed on the way
        self.archives = []          # every archive untar was given, as bytes

    def run(self, cmd, **_):
        if cmd[0] == "fastboot":
            return self.fastboot(cmd[3:])
        if not cmd[1].endswith("rsh.py"):
            raise AssertionError(f"unexpected command {cmd}")
        self.rsh_targets.append(cmd[2])
        text = " ".join(cmd[3:]).strip()
        if len(text.encode("utf-8")) > devpush.CMD_LIMIT or "\n" in text:
            self.deliver((text + "\n").encode("utf-8"), "script")   # rsh.py stages it in the inbox
        out, status = [], 0
        for line in text.split("\n"):
            status = self.annsh(line.split(), out)
            if status:
                break
        return subprocess.CompletedProcess(cmd, status, "".join(f"{line}\n" for line in out), "")

    def fastboot(self, args):
        self.fastboot_calls.append(args)
        if args == ["oem", "push"]:
            return subprocess.CompletedProcess(args, 0, "", "OKAY\n")
        if args[0] == "stage":
            if self.stage_fails:
                return subprocess.CompletedProcess(args, 1, "", "FAILED (remote: 'short transfer')\n")
            data = Path(args[1]).read_bytes()
            if self.corrupt_piece:
                data = data[:-1] + bytes([data[-1] ^ 1])
            self.deliver(data, "piece")
            return subprocess.CompletedProcess(args, 0, "", "OKAY\n")
        raise AssertionError(f"unexpected fastboot {args}")

    def deliver(self, data, kind):
        self.inbox = data
        self.seq += 1
        self.events.append((kind, len(data) if kind == "piece" else data.decode()))

    def annsh(self, words, out):
        self.events.append(("cmd", " ".join(words)))
        name = words[0]
        if name == "ls":
            path = words[1]
            if path not in self.dirs:
                out.append(f"ls {path}: No such file or directory")
                return 1
            out += [f"d {64:10d} .", f"d {64:10d} .."]
            out += [f"d {64:10d} {posixpath.basename(d)}" for d in sorted(self.dirs)
                    if d != path and posixpath.dirname(d) == path]
            out += [f"f {len(data):10d} {posixpath.basename(f)}" for f, data in sorted(self.files.items())
                    if posixpath.dirname(f) == path]
            return 0
        if name == "mkdir":
            path = words[-1]
            if self.fail_mkdir:
                out.append(f"mkdir {path}: Permission denied")
                return 1
            while path not in self.dirs:
                self.dirs.add(path)
                path = posixpath.dirname(path)
            return 0
        if name == "rm":
            if self.files.pop(words[1], None) is None:
                out.append(f"rm {words[1]}: No such file or directory")
                return 1
            return 0
        if name == "pull" and len(words) == 2:     # the whole file, replacing what was there
            if self.pull_error:
                out.append(f"pull: {words[1]}: {self.pull_error}")
                return 1
            self.files[words[1]] = bytearray(self.inbox)
            out.append(f"pull: push {self.seq}, {len(self.inbox)} bytes to {words[1]}")
            return 0
        if name == "pull":
            path, at = words[1], int(words[2])
            line = f"pull: push {self.seq}, {len(self.inbox)} bytes to {path} at {at}"
            if self.pull_error:
                out.append(f"{line}: {self.pull_error}")
                return 1
            data = self.files.setdefault(path, bytearray())
            data.extend(b"\0" * max(0, at + len(self.inbox) - len(data)))
            data[at:at + len(self.inbox)] = self.inbox
            out.append(line)
            return 0
        if name == "mv":
            source, target = words[1], words[2]
            if source not in self.files or posixpath.dirname(target) not in self.dirs:
                out.append(f"mv {source} {target}: No such file or directory")
                return 1
            self.files[target] = self.files.pop(source)
            if self.short_after_mv:
                del self.files[target][-1:]
            return 0
        if name == "untar" and self.no_untar:
            out.append("untar: No such file or directory")
            return 127
        if name == "untar":
            return self.untar(words[1], words[2], out)
        raise AssertionError(f"unexpected annsh command {words}")

    def untar(self, archive, target, out):
        """annsh's unpacker over a host copy of TARGET; the result replaces the phone's TARGET."""
        with tempfile.TemporaryDirectory() as tmp:
            host_archive, host_target = Path(tmp) / "tree.tar", Path(tmp) / "target"
            if archive in self.files:
                host_archive.write_bytes(self.files[archive])
                self.archives.append(bytes(self.files[archive]))
            inside = target + "/"
            for d in self.dirs:
                if d.startswith(inside):
                    (host_target / d[len(inside):]).mkdir(parents=True, exist_ok=True)
            for f, data in self.files.items():
                if f.startswith(inside):
                    (host_target / f[len(inside):]).parent.mkdir(parents=True, exist_ok=True)
                    (host_target / f[len(inside):]).write_bytes(data)
            result = REAL_RUN([str(untar_binary()), str(host_archive), str(host_target)],
                              capture_output=True, text=True, timeout=60)
            out += [line.replace(str(host_archive), archive).replace(str(host_target), target)
                    for line in result.stdout.splitlines()]
            self.files.pop(archive, None)
            self.dirs = {d for d in self.dirs if not d.startswith(inside)}
            self.files = {f: data for f, data in self.files.items() if not f.startswith(inside)}
            path = target
            while path not in self.dirs and host_target.is_dir():
                self.dirs.add(path)
                path = posixpath.dirname(path)
            for here, dirs, files in os.walk(host_target):
                rel = Path(here).relative_to(host_target).as_posix()
                base = target if rel == "." else f"{target}/{rel}"
                self.dirs.update(f"{base}/{d}" for d in dirs)
                self.files.update({f"{base}/{f}": bytearray((Path(here) / f).read_bytes()) for f in files})
            return result.returncode

    def pulls(self):
        return [line.split()[2] for kind, line in self.events if kind == "cmd" and line.startswith("pull ")]

    def pieces(self):
        return [length for kind, length in self.events if kind == "piece"]


class Base(unittest.TestCase):
    mode = ()       # ("--per-file",) for the file-by-file transfer

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.local = self.tmp / "local"
        self.local.mkdir()
        self.phone = FakePhone()
        self.addCleanup(shutil.rmtree, self.tmp)
        # A mocked subprocess alone does not isolate the optional USB socket client.
        offline = patch.object(devpush, "usbmux", None)
        offline.start()
        self.addCleanup(offline.stop)

    def write(self, rel, data):
        path = self.local / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return data

    def on_phone(self, rel):
        return bytes(self.phone.files[f"{DEVICE}/{rel}"])

    def invoke(self, *args, target="-", mode=None, device=DEVICE):
        output = io.StringIO()
        mode = self.mode if mode is None else mode
        argv = ["push-tree.py", str(target), str(self.local), device, *mode, *args]
        with patch.object(sys, "argv", argv), \
                patch.object(subprocess, "run", side_effect=self.phone.run) as run, \
                contextlib.redirect_stdout(output):
            status = push_tree.main()
        self.calls = run.call_count
        return status, output.getvalue()


class HostPathTests(Base):
    """Portable host checks: no C toolchain, device or external transport required."""

    def test_device_parents_and_nested_per_file_paths_are_posix(self):
        self.assertEqual(devpush.parent("a/b/file"), "a/b")
        self.assertEqual(devpush.parent("file"), "")
        rel = "资料/音乐/中文.txt"
        data = self.write(rel, b"nested")
        # A copied Windows file can have different creation, change and write times.
        os.utime(self.local / rel, (1_500_000_000, 1_500_000_000))
        with patch.object(devpush, "push", side_effect=lambda _, b: self.phone.deliver(b, "piece") or True):
            status, output = self.invoke("--per-file")
        self.assertEqual(status, 0, output)
        self.assertEqual(self.on_phone(rel), data)
        status, output = self.invoke("--verify-only")
        self.assertEqual(status, 0, output)
        self.assertTrue(all("\\" not in line for kind, line in self.phone.events if kind == "cmd"))

    def test_empty_file_cannot_move_a_stale_piece_in_the_shared_api(self):
        self.write("empty", b"")
        with patch.object(subprocess, "run", side_effect=self.phone.run) as run, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(devpush.push_tree("-", self.local, DEVICE, [("empty", 0)],
                                               True, push_tree.TEMP, "test"))
            run.assert_not_called()

    def test_tar_member_uses_utf8_bytes_and_split_prefix(self):
        folder = "中文 目录" + "甲" * 16
        rel = folder + "/" + "测试 文件" + "乙" * 16 + ".txt"
        self.write(rel, b"ok")
        archive = io.BytesIO()
        self.assertEqual(devpush.build_archive(self.local, [(folder, None), (rel, 2)],
                                               (0, 0), archive, "test"), (1, 1, 2))
        raw = archive.getvalue()
        self.assertEqual(raw[512 + 345:512 + 500].rstrip(b"\0"), folder.encode("utf-8"))
        with tarfile.open(fileobj=io.BytesIO(raw), encoding="utf-8", errors="strict") as tar:
            self.assertEqual(tar.getnames(), [folder, rel])
            self.assertEqual(tar.extractfile(rel).read(), b"ok")

    def test_ustar_limit_is_in_bytes(self):
        self.write("甲" * 34, b"x")
        status, output = self.invoke()
        self.assertEqual((status, self.calls), (1, 0), output)
        self.assertIn("cannot archive", output)

    def test_nonprintable_names_and_command_blanks_never_reach_the_phone(self):
        self.write("a", b"x")
        for bad in ("\t", "\n", "\x00", "\x1b", "\x7f", "\x85", "\u00a0", "\u3000", "\udc80"):
            for mode in ((), ("--per-file",), ("--verify-only",)):
                with self.subTest(bad=bad, mode=mode), \
                        patch.object(push_tree, "local_tree", return_value=([], [("a" + bad + "b", 1)])):
                    status, output = self.invoke(mode=mode)
                    self.assertEqual((status, self.calls), (2, 0), output)
        for bad in (" ", "\t", "\r", "\x00", "\x1b", "\x7f", "\u3000"):
            with self.subTest(device=bad):
                status, output = self.invoke(device=DEVICE + bad + "extra")
                self.assertEqual((status, self.calls), (2, 0), output)

    def test_unreadable_subtree_is_not_silently_omitted(self):
        self.write("a", b"x")
        self.write("blocked/b", b"y")
        scan = os.scandir

        def guarded(path):
            if Path(path) == self.local / "blocked":
                raise PermissionError("test: unreadable subtree")
            return scan(path)

        with patch.object(os, "scandir", guarded):
            for mode in ((), ("--per-file",), ("--verify-only",)):
                status, output = self.invoke(mode=mode)
                self.assertEqual((status, self.calls), (1, 0), output)
                self.assertIn("unreadable subtree", output)

    def test_unreadable_later_file_is_detected_before_earlier_files_ship(self):
        self.write("a", b"first")
        self.write("b", b"second")
        original_open = Path.open

        def guarded(path, *args, **kwargs):
            if path == self.local / "b":
                raise PermissionError("test: unreadable file")
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", guarded):
            for mode in ((), ("--per-file",)):
                status, output = self.invoke(mode=mode)
                self.assertEqual((status, self.calls), (1, 0), output)
                self.assertIn("unreadable file", output)

    def test_changed_since_enumeration_is_refused_before_any_command(self):
        self.write("a", b"x")
        scan = push_tree.local_tree

        def changed(*args, **kwargs):
            result = scan(*args, **kwargs)
            path = self.local / "a"
            stamp = path.stat().st_mtime + 20
            os.utime(path, (stamp, stamp))
            return result

        with patch.object(push_tree, "local_tree", changed):
            for mode in ((), ("--per-file",), ("--verify-only",)):
                status, output = self.invoke(mode=mode)
                self.assertEqual((status, self.calls), (1, 0), output)
                self.assertIn("source changed", output)

    def test_short_source_reads_never_stage_a_partial_piece(self):
        self.write("a", b"hello")
        original_open = Path.open

        class ShortReader(io.BufferedReader):
            def read(self, n=-1):
                return super().read(n)[:-1]

        def short_open(path, *args, **kwargs):
            if path == self.local / "a":
                return ShortReader(original_open(path, "rb", buffering=0))
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", short_open):
            status, output = self.invoke()
            self.assertEqual((status, self.calls), (1, 0), output)
            status, output = self.invoke("--per-file")
            self.assertEqual(status, 1, output)
            self.assertIn("short read", output)
            self.assertEqual(self.phone.pieces(), [])
            self.assertFalse(any(line.startswith("mv ") for kind, line in self.phone.events if kind == "cmd"))

    def test_short_archive_read_is_refused_before_first_piece(self):
        self.write("a", b"hello")

        class ShortArchive(io.BytesIO):
            def read(self, n=-1):
                return super().read(n)[:-1]

        with patch.object(tempfile, "TemporaryFile", ShortArchive):
            status, output = self.invoke()
        self.assertEqual((status, self.calls), (1, 0), output)
        self.assertIn("short read", output)

    def test_change_during_transfer_prevents_unpack_or_move(self):
        self.write("a", b"hello")

        def stage(_, data):
            self.phone.deliver(data, "piece")
            path = self.local / "a"
            stamp = path.stat().st_mtime + 20
            os.utime(path, (stamp, stamp))
            return True

        with patch.object(devpush, "push", side_effect=stage):
            for mode in ((), ("--per-file",)):
                status, output = self.invoke(mode=mode)
                self.assertEqual(status, 1, output)
                self.assertIn("source changed", output)
                self.assertNotIn(push_tree.ARCHIVE, self.phone.files)
                self.assertNotIn(f"{DEVICE}/a", self.phone.files)
                self.assertFalse(any(line.startswith(("untar ", "mv "))
                                     for kind, line in self.phone.events if kind == "cmd"))


class DirectTransferTests(Base):
    """In-memory direct channel. No traffic, native unpacker or real device discovery."""
    mode = ("--per-file",)

    def setUp(self):
        super().setUp()
        mux = Mock()
        mux.UsbmuxError = OSError
        mux.discover_with_retry.return_value = object()
        mux.select_direct_transport.return_value = ("usbmux", mux.discover_with_retry.return_value)
        mux.xnuloader_fastboot_present.return_value = False
        self.client = mux.K90SideChannelClient.return_value
        for stub in (patch.object(devpush, "usbmux", mux), patch.dict(os.environ, K90_TRANSPORT="usbmux")):
            stub.start()
            self.addCleanup(stub.stop)
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/a"] = bytearray(b"old")
        self.write("a", b"new")

    def transfer(self, scenario):
        destinations = []

        def send(stream, dest, **kwargs):
            destinations.append(dest)
            data = stream.read(1 if scenario == "short" else -1)
            self.phone.files[dest] = bytearray(data)
            if scenario == "failed":
                raise OSError("transfer interrupted")
            if scenario == "changed":
                source = self.local / "a"
                stamp = source.stat().st_mtime + 20
                os.utime(source, (stamp, stamp))
            return zlib.crc32(data)

        self.client.push_stream.side_effect = send
        status, output = self.invoke("--force")
        self.assertEqual(len(destinations), 1, output)
        self.assertNotEqual(destinations[0], f"{DEVICE}/a", output)
        self.assertNotIn(destinations[0], self.phone.files)
        self.assertFalse(self.phone.fastboot_calls)
        return status, output

    def test_complete_upload_renames_after_staging(self):
        status, output = self.transfer("complete")
        self.assertEqual(status, 0, output)
        self.assertEqual(self.on_phone("a"), b"new")

    def test_unfinished_upload_preserves_previous_file(self):
        for scenario in ("failed", "changed", "short"):
            with self.subTest(scenario=scenario):
                status, output = self.transfer(scenario)
                self.assertEqual(status, 1, output)
                self.assertEqual(self.on_phone("a"), b"old")
                self.assertFalse(any(line.startswith("mv ") for kind, line in self.phone.events if kind == "cmd"))

    def test_staging_cannot_be_an_existing_destination(self):
        for attribute, mode in (("TEMP", ("--per-file", "--force")), ("ARCHIVE", ())):
            for suffix in ("/a", "//./a"):
                with self.subTest(attribute=attribute, suffix=suffix), \
                        patch.object(push_tree, attribute, DEVICE + suffix), \
                        patch.object(self.phone, "untar", return_value=1):
                    status, output = self.invoke(mode=mode)
                    self.assertEqual((status, self.calls), (1, 0), output)
                    self.client.push_stream.assert_not_called()
                    self.assertEqual(self.on_phone("a"), b"old")

    def test_complete_archive_consumed_and_verified(self):
        def send(stream, dest, **kwargs):
            self.assertEqual(stream.tell(), 0)
            self.assertEqual(dest, push_tree.ARCHIVE)
            data = b"".join(iter(lambda: stream.read(512), b""))
            self.phone.files[dest] = data
            return zlib.crc32(data)

        def unpack(archive, target, output):
            self.assertEqual((archive, target), (push_tree.ARCHIVE, DEVICE))
            data = self.phone.files.pop(archive)
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
                self.assertEqual(tar.getnames(), ["a"])
                with tar.extractfile("a") as stream:
                    self.phone.files[f"{target}/a"] = stream.read()
            output.append(f"untar: 1 files, 0 directories, 3 bytes from a {len(data)}-byte "
                          f"archive, crc32 {zlib.crc32(data):08x}, into {target}")
            return 0

        self.client.push_stream.side_effect = send
        with patch.object(self.phone, "untar", side_effect=unpack) as unpacker:
            status, output = self.invoke(mode=())
        self.assertEqual(status, 0, output)
        self.client.push_stream.assert_called_once()
        unpacker.assert_called_once()
        self.assertNotIn(push_tree.ARCHIVE, self.phone.files)
        self.assertEqual(self.on_phone("a"), b"new")
        self.assertFalse(self.phone.fastboot_calls)

    def test_truncated_archive_never_reaches_unpack(self):
        def partial(stream, dest, **kwargs):
            data = stream.read(512)
            self.phone.files[dest] = bytearray(data)
            return zlib.crc32(data)

        self.client.push_stream.side_effect = partial
        with patch.object(self.phone, "untar", return_value=1) as unpack:
            status, output = self.invoke(mode=())
        self.client.push_stream.assert_called_once()
        self.assertEqual(status, 1, output)
        unpack.assert_not_called()
        self.assertNotIn(push_tree.ARCHIVE, self.phone.files)
        self.assertEqual(self.on_phone("a"), b"old")


class PieceTests(Base):
    mode = ("--per-file",)

    def test_piece_fits_the_inbox(self):
        self.assertLess(devpush.PIECE, 16 << 20)

    def test_files_at_and_past_the_piece_limit(self):
        exact = self.write("exact.mbn", bytes(range(256)) * (devpush.PIECE // 256))
        over = self.write("over.mbn", exact + b"!")
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertEqual(self.phone.pieces(), [devpush.PIECE, devpush.PIECE, 1])
        self.assertEqual(self.phone.pulls(), ["0", "0", str(devpush.PIECE)])
        self.assertEqual((self.on_phone("exact.mbn"), self.on_phone("over.mbn")), (exact, over))

    def test_small_piece_limit_splits_every_file_at_its_multiples(self):
        sizes = {"a": 7, "b": 8, "c": 9, "sub/d": 16, "sub/e": 17}
        data = {rel: self.write(rel, bytes((n + i) % 256 for i in range(n))) for rel, n in sizes.items()}
        with patch.object(devpush, "PIECE", 8):
            status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertEqual(self.phone.pulls(), ["0", "0", "0", "8", "0", "8", "0", "8", "16"])
        self.assertTrue(all(length <= 8 for length in self.phone.pieces()))
        self.assertEqual({rel: self.on_phone(rel) for rel in sizes}, data)

    def test_every_pull_line_fits_one_oem_sh_command(self):
        self.write("x" * 200, b"data")
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        pulls = [line for kind, line in self.phone.events if kind == "cmd" and line.startswith("pull ")]
        self.assertTrue(pulls and all(len(line.encode()) <= devpush.CMD_LIMIT for line in pulls))
        self.assertTrue(any(kind == "script" and text.startswith("mv ") for kind, text in self.phone.events))

    def test_pull_line_longer_than_one_command_is_refused_before_any_device_command(self):
        self.write("a", b"data")
        with patch.object(push_tree, "TEMP", "/private/var/tmp/" + "t" * 110):
            status, output = self.invoke()
        self.assertEqual((status, self.calls), (1, 0))
        self.assertIn("does not fit one 119-byte oem sh command", output)


class SkipAndResendTests(Base):
    mode = ("--per-file",)

    def test_failed_move_cannot_confirm_the_old_same_sized_file(self):
        self.write("a", b"new")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/a"] = bytearray(b"old")
        annsh = self.phone.annsh

        def fail_move(words, out):
            if words[0] == "mv":
                out.append("mv: input/output error")
                return 1
            return annsh(words, out)

        with patch.object(self.phone, "annsh", side_effect=fail_move):
            status, output = self.invoke("--force")
        self.assertEqual(status, 1, output)
        self.assertEqual(self.on_phone("a"), b"old")
        self.assertIn("input/output error", output)

    def test_files_at_their_size_are_skipped_and_force_resends_them(self):
        self.write("a", b"1234567")
        self.write("b", b"other")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/a"] = bytearray(b"xxxxxxx")
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertIn("1 files pushed, 1 already in place", output)
        self.assertEqual((self.on_phone("a"), self.on_phone("b")), (b"xxxxxxx", b"other"))
        status, output = self.invoke("--force")
        self.assertEqual(status, 0, output)
        self.assertIn("2 files pushed, 0 already in place", output)
        self.assertEqual(self.on_phone("a"), b"1234567")

    def test_wrong_sized_file_is_sent_again(self):
        self.write("a", b"1234567")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/a"] = bytearray(b"abc")
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertEqual(self.on_phone("a"), b"1234567")
        self.assertIn("1 files pushed, 0 already in place", output)

    def test_stale_piece_is_never_renamed_after_cleanup_fails(self):
        self.write("短文.txt", b"abc")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/短文.txt"] = bytearray(b"original")
        self.phone.files[push_tree.TEMP] = bytearray(b"stale-tail")
        annsh = self.phone.annsh

        def no_cleanup(words, out):
            if words[0] == "rm":
                out.append(f"rm {words[1]}: Permission denied")
                return 1
            return annsh(words, out)

        with patch.object(self.phone, "annsh", side_effect=no_cleanup):
            status, output = self.invoke("--force")
        self.assertEqual(status, 1, output)
        self.assertEqual(self.on_phone("短文.txt"), b"original")
        self.assertEqual(self.phone.pieces(), [])
        self.assertIn("Permission denied", output)
        status, output = self.invoke("--force")
        self.assertEqual(status, 0, output)
        self.assertEqual(self.on_phone("短文.txt"), b"abc")

    def test_incomplete_directory_cannot_verify_or_skip_a_same_sized_file(self):
        self.write("短文.txt", b"new")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/短文.txt"] = bytearray(b"old")
        original = self.phone.run
        for code, warning in [(3, ""), (0, "rsh: annsh 31 dropped 5 lines after the first 600\n")]:
            def partial(command, **kwargs):
                reply = original(command, **kwargs)
                if command[3:4] == ["ls"]:
                    reply.returncode = code
                    reply.stderr = warning
                return reply

            with patch.object(self.phone, "run", side_effect=partial):
                for mode in (("--verify-only",), ("--per-file",), ("--per-file", "--force")):
                    status, output = self.invoke(mode=mode)
                    self.assertEqual(status, 1, (code, warning, mode, output))
                    self.assertNotIn("verified: all", output)
                    self.assertEqual(self.phone.pieces(), [])
                    self.assertEqual(self.on_phone("短文.txt"), b"old")

    def test_longer_leftover_temporary_file_is_removed_first(self):
        self.write("a", b"short")
        self.phone.files[push_tree.TEMP] = bytearray(b"y" * 100)
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertEqual(self.on_phone("a"), b"short")

    def test_verify_only_sends_nothing(self):
        self.write("a", b"1234567")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/a"] = bytearray(b"1234567")
        status, output = self.invoke("--verify-only", mode=())
        self.assertEqual(status, 0, output)
        self.assertEqual((self.phone.pieces(), self.phone.pulls()), ([], []))
        self.assertIn("verified: all 1 files at their size", output)
        self.assertIn("sizes only: annsh has no hash command", output)


class MkdirTests(Base):
    mode = ("--per-file",)

    def test_target_and_subdirectories_are_made_before_the_first_piece(self):
        self.write("top.mbn", b"t")
        self.write("sub/deeper/f.mbn", b"f")
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertTrue({DEVICE, f"{DEVICE}/sub", f"{DEVICE}/sub/deeper"} <= self.phone.dirs)
        kinds = [(kind, str(value)) for kind, value in self.phone.events]
        first_mkdir = next(i for i, (kind, line) in enumerate(kinds) if kind == "cmd" and line.startswith("mkdir -p"))
        first_piece = next(i for i, (kind, _) in enumerate(kinds) if kind == "piece")
        self.assertLess(first_mkdir, first_piece)
        self.assertEqual((self.on_phone("top.mbn"), self.on_phone("sub/deeper/f.mbn")), (b"t", b"f"))


class FailureTests(Base):
    mode = ("--per-file",)

    def test_mkdir_failure_stops_before_any_piece(self):
        self.write("a", b"data")
        self.phone.fail_mkdir = True
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertEqual(self.phone.pieces(), [])
        self.assertIn("mkdir under", output)
        self.assertIn("Permission denied", output)

    def test_pull_failure_exits_non_zero(self):
        self.write("a", b"data")
        self.phone.pull_error = "No space left on device"
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn("did not write the piece at 0 of a", output)

    def test_piece_that_does_not_reach_the_phone_exits_non_zero(self):
        self.write("a", b"data")
        self.phone.stage_fails = True
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn("did not reach the phone", output)

    def test_wrong_size_after_the_move_exits_non_zero(self):
        self.write("a", b"data")
        self.phone.short_after_mv = True
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn("a is 3 after the move, not 4", output)

    def test_verify_only_reports_missing_and_wrong_sized_files(self):
        self.write("a", b"data")
        self.write("b", b"data")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/a"] = bytearray(b"dat")
        status, output = self.invoke("--verify-only", mode=())
        self.assertEqual(status, 1)
        self.assertIn("2 of 2 files missing or wrong-sized", output)
        self.assertIn("a: 3 vs 4", output)
        self.assertIn("b: absent vs 4", output)

    def test_ended_round_is_refused_without_a_device_command(self):
        self.write("a", b"data")
        round_dir = self.tmp / "round"
        (round_dir / "run").mkdir(parents=True)
        (round_dir / "run/reboot.json").write_text(json.dumps({"left": "idle"}))
        status, output = self.invoke(target=round_dir)
        self.assertEqual((status, self.calls), (2, 0))
        self.assertIn("is not a running round", output)

    def test_blank_names_and_empty_files_are_refused_without_a_device_command(self):
        self.write("has blank.mbn", b"data")
        self.write("empty.mbn", b"")
        status, output = self.invoke()
        self.assertEqual((status, self.calls), (2, 0))
        self.assertIn("cannot send has blank.mbn: blank in the path", output)
        self.assertIn("cannot send empty.mbn: empty file", output)
        status, output = self.invoke("--verify-only", mode=())
        self.assertEqual((status, self.calls), (2, 0))
        self.assertIn("cannot send has blank.mbn: blank in the path", output)
        self.assertNotIn("empty.mbn", output)

    def test_relative_device_dir_is_refused(self):
        self.write("a", b"data")
        with patch.object(sys, "argv", ["push-tree.py", "-", str(self.local), "var/x"]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(push_tree.main(), 2)


class ChannelTests(Base):
    mode = ("--per-file",)

    def round_dir(self, reboot=None):
        round_dir = self.tmp / "round"
        (round_dir / "run").mkdir(parents=True)
        if reboot is not None:
            (round_dir / "run/reboot.json").write_text(json.dumps(reboot))
        return round_dir

    def test_held_round_sends_pieces_with_fastboot(self):
        self.write("a", b"data")
        round_dir = self.round_dir({"left": "running-held"})
        status, output = self.invoke(target=round_dir)
        self.assertEqual(status, 0, output)
        self.assertIn(["oem", "push"], self.phone.fastboot_calls)
        self.assertEqual(set(self.phone.rsh_targets), {str(round_dir)})
        self.assertEqual(list((round_dir / "run").glob("push-request-*")), [])

    def test_running_round_relays_pieces_through_run_auto(self):
        data = self.write("a", b"x" * 20)
        round_dir = self.round_dir()
        run, served, stop = round_dir / "run", [], threading.Event()

        def serve_pushes():   # what run-auto.py's serve_pushes does with each request
            while not stop.is_set():
                for request in sorted(run.glob("push-request-*.txt")):
                    piece = Path(request.read_text(encoding="utf-8").strip())
                    request.unlink()
                    self.phone.deliver(piece.read_bytes(), "piece")
                    served.append(piece.stat().st_size)
                    reply = run / request.name.replace("push-request-", "push-reply-").replace(".txt", ".json")
                    reply.with_suffix(".tmp").write_text(json.dumps({"ok": True}))
                    reply.with_suffix(".tmp").rename(reply)
                time.sleep(0.02)

        temp = self.tmp / "分块 🎵"
        temp.mkdir()
        server = threading.Thread(target=serve_pushes)
        server.start()
        try:
            with patch.object(devpush, "PIECE", 8), patch.object(tempfile, "tempdir", str(temp)):
                status, output = self.invoke(target=round_dir)
        finally:
            stop.set()
            server.join()
        self.assertEqual(status, 0, output)
        self.assertEqual((served, self.phone.fastboot_calls), ([8, 8, 4], []))
        self.assertEqual(self.on_phone("a"), data)


class ArchiveTests(Base):
    """The default transfer: one archive, unpacked by annsh's untar."""

    def commands(self):
        return [line for kind, line in self.phone.events if kind == "cmd"]

    def members(self):
        with tarfile.open(fileobj=io.BytesIO(self.phone.archives[-1]), encoding="utf-8", errors="strict") as tar:
            return {info.name.rstrip("/"): info for info in tar.getmembers()}

    def test_utf8_and_spaces_reach_the_unpacker_but_not_annsh_commands(self):
        self.local = self.tmp / "本机 文件夹"
        rel = "中文 资料/" + "甲" * 16 + " 目录/" + "文件 " + "乙" * 16 + ".txt"
        payload = self.write(rel, "正文".encode("utf-8"))
        (self.local / "空 目录").mkdir()
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertEqual(self.commands(), [f"pull {push_tree.ARCHIVE}", f"untar {push_tree.ARCHIVE} {DEVICE}"])
        self.assertEqual(self.on_phone(rel), payload)
        self.assertIn(f"{DEVICE}/空 目录", self.phone.dirs)

    def test_archive_can_consist_of_directories_alone(self):
        (self.local / "资料 1/空目录").mkdir(parents=True)
        self.write(".DS_Store", b"finder")
        for flag in ("--per-file", "--verify-only"):
            status, output = self.invoke(flag)
            self.assertEqual((status, self.calls), (2, 0), output)
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertIn("0 files and 2 directories", output)
        self.assertIn(f"{DEVICE}/资料 1/空目录", self.phone.dirs)
        self.assertNotIn(push_tree.ARCHIVE, self.phone.files)

    def test_tree_with_empty_file_and_directory_goes_in_three_round_trips(self):
        data = {rel: self.write(rel, payload) for rel, payload in
                (("a.mbn", b"a" * 3000), ("empty.txt", b""), ("sub/deeper/b.json", b"{}"))}
        (self.local / "sub/empty-dir").mkdir()
        (self.local / ".DS_Store").write_bytes(b"finder")
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertEqual({rel: self.on_phone(rel) for rel in data}, data)
        self.assertIn(f"{DEVICE}/sub/empty-dir", self.phone.dirs)
        self.assertNotIn(f"{DEVICE}/.DS_Store", self.phone.files)
        self.assertNotIn(push_tree.ARCHIVE, self.phone.files)
        self.assertEqual(self.commands(), [f"pull {push_tree.ARCHIVE}", f"untar {push_tree.ARCHIVE} {DEVICE}"])
        self.assertEqual(len(self.phone.pieces()), 1)
        self.assertIn("3 files and 3 directories", output)
        self.assertRegex(output, r"crc32 [0-9a-f]{8} of the archive matched")

    def test_owner_modes_and_mtimes_in_the_archive(self):
        self.write("tool", b"#!/bin/sh\n")
        (self.local / "tool").chmod(0o700)
        self.write("sub/private.txt", b"x")
        (self.local / "sub/private.txt").chmod(0o600)
        os.utime(self.local / "sub/private.txt", (1_500_000_000, 1_500_000_000))
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        members = self.members()
        self.assertEqual({name: (m.uid, m.gid) for name, m in members.items()},
                         {"tool": (0, 0), "sub": (0, 0), "sub/private.txt": (0, 0)})
        self.assertEqual((members["tool"].mode, members["sub"].mode, members["sub/private.txt"].mode),
                         (0o755, 0o755, 0o644))
        self.assertEqual(members["sub/private.txt"].mtime, 1_500_000_000)
        self.assertEqual(self.phone.archives[-1][257:263], b"ustar\0")
        status, output = self.invoke("--owner", "25:25")
        self.assertEqual(status, 0, output)
        self.assertEqual({(m.uid, m.gid) for m in self.members().values()}, {(25, 25)})

    def test_pieces_go_at_their_offsets_and_a_longer_leftover_is_replaced(self):
        data = self.write("big.bin", bytes(range(256)) * 64)
        self.phone.files[push_tree.ARCHIVE] = bytearray(b"y" * 100_000)
        with patch.object(devpush, "PIECE", 4096):
            status, output = self.invoke()
        self.assertEqual(status, 0, output)
        pulls = [line for line in self.commands() if line.startswith("pull ")]
        self.assertEqual(pulls[0], f"pull {push_tree.ARCHIVE}")
        self.assertEqual(pulls[1:], [f"pull {push_tree.ARCHIVE} {at}" for at in range(4096, 4096 * len(pulls), 4096)])
        self.assertTrue(all(length <= 4096 for length in self.phone.pieces()))
        self.assertEqual(self.on_phone("big.bin"), data)

    def test_files_already_on_the_phone_are_replaced(self):
        self.write("a", b"new")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/a"] = bytearray(b"old!")
        self.phone.files[f"{DEVICE}/kept"] = bytearray(b"other")
        status, output = self.invoke()
        self.assertEqual(status, 0, output)
        self.assertEqual((self.on_phone("a"), self.on_phone("kept")), (b"new", b"other"))

    def test_held_round_and_running_round_channels(self):
        self.write("a", b"data")
        round_dir = self.tmp / "round"
        (round_dir / "run").mkdir(parents=True)
        (round_dir / "run/reboot.json").write_text(json.dumps({"left": "running-held"}))
        status, output = self.invoke(target=round_dir)
        self.assertEqual(status, 0, output)
        self.assertIn(["oem", "push"], self.phone.fastboot_calls)
        self.assertEqual(set(self.phone.rsh_targets), {str(round_dir)})

    def test_a_piece_that_does_not_arrive_removes_the_archive(self):
        self.write("a", b"data")
        self.phone.stage_fails = True
        self.phone.files[push_tree.ARCHIVE] = bytearray(b"stale")
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn("the piece at 0 of the archive did not reach the phone", output)
        self.assertNotIn(push_tree.ARCHIVE, self.phone.files)

    def test_a_failed_pull_stops_before_untar(self):
        self.write("a", b"data")
        self.phone.pull_error = "No space left on device"
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn("did not write the piece at 0 of the archive", output)
        self.assertFalse([line for line in self.commands() if line.startswith("untar")])

    def test_a_changed_byte_fails_the_crc_comparison(self):
        self.write("a", b"data")
        self.phone.corrupt_piece = True   # the archive's last byte is record padding, so untar itself succeeds
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn("unpacking on the phone failed (rsh exit 0); expected the line", output)

    def test_an_unpacking_error_is_reported_and_the_archive_removed(self):
        self.write("a/b", b"data")
        self.phone.dirs.add(DEVICE)
        self.phone.files[f"{DEVICE}/a"] = bytearray(b"a file where a directory goes")
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn("untar: a: exists and is not a directory", output)
        self.assertNotIn(push_tree.ARCHIVE, self.phone.files)

    def test_an_annsh_without_untar_asks_for_per_file(self):
        self.write("a", b"data")
        self.phone.no_untar = True
        status, output = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn("has no untar built-in", output)
        self.assertIn("--per-file", output)
        self.assertNotIn(push_tree.ARCHIVE, self.phone.files)

    def test_names_past_ustar_and_long_pull_lines_are_refused_before_any_device_command(self):
        self.write("d" * 160 + "/" + "f" * 120, b"x")
        status, output = self.invoke()
        self.assertEqual((status, self.calls), (1, 0))
        self.assertIn("cannot archive", output)
        shutil.rmtree(self.local / ("d" * 160))
        self.write("a", b"x")
        with patch.object(push_tree, "ARCHIVE", "/private/var/tmp/" + "t" * 110):
            status, output = self.invoke()
        self.assertEqual((status, self.calls), (1, 0))
        self.assertIn("does not fit one 119-byte oem sh command", output)

    def test_owner_needs_the_archive_transfer(self):
        self.write("a", b"x")
        for args in (("--per-file", "--owner", "0:0"), ("--verify-only", "--owner", "0:0"), ("--owner", "x"),
                     ("--owner",), ("--per-file", "--verify-only")):
            with self.subTest(args=args):
                status, _ = self.invoke(*args)
                self.assertEqual((status, self.calls), (2, 0))


class PushWeightsTests(Base):
    def invoke_weights(self, *args):
        staging = self.local
        output = io.StringIO()
        with patch.object(push_weights, "assemble", return_value=True), \
                patch.object(push_weights, "STAGING", staging), \
                patch.object(sys, "argv", ["push-weights.py", "--round", "-", *args]), \
                patch.object(subprocess, "run", side_effect=self.phone.run), \
                contextlib.redirect_stdout(output):
            status = push_weights.main()
        return status, output.getvalue()

    def test_staging_tree_goes_to_the_weights_root_through_devpush(self):
        weight = self.write("MRC5heads.espresso.weights", b"w" * 9)
        bundle = self.write("mubb/md7/universal.bundle/universal.e5", b"e5")
        status, output = self.invoke_weights()
        self.assertEqual(status, 0, output)
        files = self.phone.files
        self.assertEqual(bytes(files[f"{push_weights.REMOTE_ROOT}/MRC5heads.espresso.weights"]), weight)
        self.assertEqual(bytes(files[f"{push_weights.REMOTE_ROOT}/mubb/md7/universal.bundle/universal.e5"]), bundle)
        self.assertIn("push-weights: 2 files pushed, 0 already in place", output)
        self.assertIn(f"push-weights: verified: all 2 files at their size in {push_weights.REMOTE_ROOT}", output)
        pulled = {line.split()[1] for kind, line in self.phone.events if kind == "cmd" and line.startswith("pull ")}
        self.assertEqual(pulled, {push_weights.TEMP})

    def test_verify_only_reports_a_missing_weight(self):
        self.write("a.weights", b"w")
        status, output = self.invoke_weights("--verify-only")
        self.assertEqual(status, 1)
        self.assertIn("push-weights: 1 of 1 files missing or wrong-sized", output)


if __name__ == "__main__":
    unittest.main()
