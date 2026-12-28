#!/usr/bin/env python3
"""Offline checks of B image selection, stale artifacts and source identity."""
import gzip
import os
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

MOD = runpy.run_path(str(Path(__file__).with_name("verify-b-candidate.py")))
kp = MOD["kp"]
parse = MOD["entries"]
verify = MOD["compare"]
unpack = MOD["unpack"]
sha = MOD["sha"]


def fields():
    return {"kernel": b"new kernel", "loader.efi": b"current loader", "rdimage": b"boot volume",
            "ramdisk": b"service volume", "identity": b"v57\0", "memsize": b"340000000\0",
            "cmdline": b"rootdev=md0 root_apfs=ufs_darwin ufs=2 ufs_native=1\0"}


def encode(parts, extra=()):
    body = bytearray()
    for name, value in [*parts.items(), *extra]:
        body += struct.pack("<16sII", name.encode("ascii"), len(value), 0) + value + bytes(-len(value) % 16)
    body += bytes(24)
    return struct.pack("<4sI", b"XNUP", len(body)) + body


def image(payload, tail=b""):
    blob = gzip.compress(b"test prefix" + payload + bytes(-len(payload) % 16) + tail) + b"dtb"
    header = bytearray(2048)
    struct.pack_into("<8sI", header, 0, b"ANDROID!", len(blob))
    struct.pack_into("<II", header, 36, 2048, 1)
    return bytes(header + blob).ljust(8192, b"\0")


class CandidateTest(unittest.TestCase):
    def setUp(self):
        self.f = fields()
        self.p = encode(self.f)
        self.expected = {n: sha(self.f[n]) for n in ("loader.efi", "kernel", "ramdisk", "rdimage")}
        self.old = {"kernel": sha(b"older kernel"), "ramdisk": sha(b"older services")}

    def test_roundtrip(self):
        with patch.dict(unpack.__globals__, BOOT_SIZE=8192):
            p, outer = unpack(image(self.p))
        self.assertEqual(outer, (sha(b"test prefix"), sha(b"dtb"), sha(b"")))
        self.assertEqual(verify(p, self.p, self.expected, self.old), "kernel")

    def test_streamed_full_file_and_split_dtb(self):
        raw = image(self.p)
        for chunk in (1, 7, 16, 31, 2048):
            with self.subTest(chunk=chunk), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "sample.img"
                path.write_bytes(raw)
                with patch.dict(unpack.__globals__, BOOT_SIZE=len(raw), CHUNK=chunk):
                    data, outer = MOD["unpack_file"](path)
                self.assertEqual(outer, (sha(b"test prefix"), sha(b"dtb"), sha(b"")))
                standalone = Path(tmp) / "standalone"
                standalone.write_bytes(self.p)
                with standalone.open("rb") as f, MOD["mmap"].mmap(
                        f.fileno(), 0, access=MOD["mmap"].ACCESS_READ) as container:
                    self.assertEqual(verify(data, container, self.expected, self.old), "kernel")
                self.assertEqual(data, self.p)

    def test_truncated_stream_and_wrong_padding(self):
        raw = bytearray(image(self.p))
        size = struct.unpack_from("<I", raw, 8)[0]
        with patch.dict(unpack.__globals__, BOOT_SIZE=len(raw), CHUNK=19):
            for cut in (4, 7, size - 1):
                struct.pack_into("<I", raw, 8, size - cut)
                with self.assertRaisesRegex(ValueError, "truncated"):
                    unpack(raw)
            with self.assertRaisesRegex(ValueError, "following XNUP"):
                unpack(image(self.p, bytes(16)))

    def test_abi(self):
        self.f["kernel4k"] = self.f.pop("kernel")
        with self.assertRaises(ValueError):
            parse(encode(self.f))
        self.f["kernel4k"] += b"annibale.bootargs.v3:4096"
        with self.assertRaises(ValueError):
            parse(encode(self.f))
        self.f["cmdline"] = self.f["cmdline"][:-1] + b" " + b"x" * 1100 + b"\0"
        self.expected["kernel"] = sha(self.f["kernel4k"])
        p = encode(self.f)
        self.assertEqual(verify(p, p, self.expected, self.old), "kernel4k")
        # The tag begins after "new kernel" and straddles each chunk boundary.
        with patch.dict(parse.__globals__, CHUNK=12):
            self.assertEqual(verify(p, p, self.expected, self.old), "kernel4k")
            self.f["kernel4k"] = self.f["kernel4k"][:-1]
            with self.assertRaisesRegex(ValueError, "lacks extended boot ABI"):
                parse(encode(self.f))

    def test_command_line_boundary(self):
        short, long = MOD["command_limits"]()
        self.assertEqual(long - short, 3072)
        base = self.f["cmdline"][:-1] + b" "
        for length in (short, short + 1, long, long + 1):
            cmd = base.ljust(length - 1, b"x") + b"\0"
            for extended in (False, True):
                present = {**self.f, "cmdline": cmd}
                if extended:
                    present["kernel4k"] = present.pop("kernel") + b"annibale.bootargs.v3:4096"
                with self.subTest(length=length, extended=extended):
                    if length <= long and (length > short) == extended:
                        parse(encode(present))
                    else:
                        with self.assertRaises(ValueError):
                            parse(encode(present))
        for token in (b"rd=md0", b"ufs=2", b"ufs_native=0", b"modem_enroll=0"):
            with self.assertRaises(ValueError):
                parse(encode({**self.f, "cmdline": base + token + b"\0"}))

    def test_every_component_bound(self):
        for name in self.expected:
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify(self.p, self.p, {**self.expected, name: sha(b"stale")}, self.old)

    def test_old_kernel_or_volume(self):
        for name in ("kernel", "ramdisk"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "unchanged"):
                verify(self.p, self.p, self.expected, {**self.old, name: self.expected[name]})

    def test_wrong_or_ambiguous(self):
        for extra in [[("kernel4k", b"second")], [("cmdline", b"other")], [("rdfile", b"path")],
                      [("rdres", b"extra")], [("kernel\0extra", b"alias")]]:
            with self.assertRaises(ValueError):
                parse(encode(self.f, extra))
        for key in self.f:
            with self.assertRaises(ValueError):
                parse(encode({k: v for k, v in self.f.items() if k != key}))
        for value in (b"rootdev=md0\0", b"default\0", b"rootdev=md0 rootdev=md0 root_apfs=ufs_darwin\0",
                      self.f["cmdline"] + b"hidden\0", self.f["cmdline"][:-1]):
            with self.assertRaises(ValueError):
                parse(encode({**self.f, "cmdline": value}))

    def test_padding_and_terminator(self):
        for index in (1, 5, 29, 44, -1):
            damaged = bytearray(self.p)
            damaged[index] ^= 1
            with self.assertRaises(ValueError):
                parse(bytes(damaged))
        with self.assertRaises(ValueError):
            verify(self.p, self.p + bytes(16), self.expected, self.old)
        with patch.dict(unpack.__globals__, BOOT_SIZE=8192):
            with self.assertRaises(ValueError):
                unpack(image(self.p, b"hidden"))
            for at in (0, 10, 37, 40, 2050):
                raw = bytearray(image(self.p))
                raw[at] ^= 1
                with self.assertRaises((ValueError, MOD["zlib"].error)):
                    unpack(raw)

    def test_trial_selection(self):
        trials = dict.fromkeys(MOD["TRIALS"], True)
        record = dict(audio_enabled=True, bluetooth_enabled=True, service_trials=trials)
        for key in trials:
            for v in (0, 1, False, None, "true"):
                with self.assertRaises(ValueError):
                    MOD["check_trials"]({**record, "service_trials": {**trials, key: v}}, {})
        for name in ("audio_enabled", "bluetooth_enabled"):
            with self.assertRaises(ValueError):
                MOD["check_trials"]({**record, name: False}, {})


class KernelTest(unittest.TestCase):
    def test_station_record_reads_object_and_final_image(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = Path(__file__).resolve().parents[2] / "hackios-xnu-kernel"
            tool = src / "tools/ath_build_id.py"
            self.assertTrue(tool.is_file(), "checkout the matching kernel submodule")
            subprocess.run(["git", "init", "-q", root], check=True)
            helper = runpy.run_path(str(tool))
            files = (*helper["INPUTS"][1:], "wifi/lx/src/lx_join.c", "wifi/lx/src/lx_open.h",
                     "wifi/lx/src/lx_80211.c", "wifi/lx/src/lx_80211.h")
            for name in files:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if name == "tools/ath_build_id.py":
                    shutil.copyfile(tool, path)
                else:
                    path.write_bytes(b"/* host fixture */\n")
            subprocess.run(["git", "-C", root, "-c", "core.autocrlf=false", "add", "-f",
                            "tools", "xnu", "wifi"], check=True)
            identity = helper["source_id"](root)

            def artifact(kind, source):
                # Only a section-shaped test record; this cannot boot.
                data = helper["PREFIX"] + source.encode() + b"\0"
                length = len(data)
                return (struct.pack("<8I", 0xfeedfacf, 0x0100000c, 0, kind, 1, 152, 0, 0) +
                        struct.pack("<II16s4Q4I", 0x19, 152, b"__TEXT", 0, length, 184, length, 7, 5, 1, 0) +
                        struct.pack("<16s16s2Q8I", b"__const", b"__TEXT", 0, length, 184, 0, 0, 0, 0, 0, 0, 0) + data)

            obj, linked = root / kp.WIFI, root / "test-kernel"
            obj.parent.mkdir(parents=True)
            for offset in (0, 1, 2):
                with self.subTest(stale=offset):
                    obj.write_bytes(artifact(1, "a" * 64 if offset == 1 else identity))
                    linked.write_bytes(artifact(2, "a" * 64 if offset == 2 else identity))
                    if offset:
                        with self.assertRaisesRegex(ValueError, "do not agree"):
                            kp.check_station(root, linked)
                    else:
                        self.assertEqual(kp.check_station(root, linked), identity)
            linked.write_bytes(artifact(2, identity))
            changed = root / "wifi/lx/src/lx_join.c"
            stamp = changed.stat()
            changed.write_bytes(b"/* newer source */\n")
            os.utime(changed, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            with self.assertRaisesRegex(ValueError, "do not agree"):
                kp.check_station(root, linked)


    def test_old_overlay_cannot_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            kernel, src = Path(tmp) / "port", Path(tmp) / "apple"
            for repo in [kernel, src]:
                subprocess.run(["git", "init", "-q", str(repo)], check=True)
            overlay = kernel / "xnu/files/bsd/driver.c"
            overlay.parent.mkdir(parents=True)
            overlay.write_bytes(b"driver\n")
            kp.git(kernel, "add", "xnu")
            (src / "bsd").mkdir()
            target = src / "bsd/driver.c"
            target.write_bytes(overlay.read_bytes())
            added = src / "bsd/new.h"
            added.write_bytes(b"patch\n")
            tracked = {Path("bsd/new.h")}
            self.assertEqual(kp.verify_overlays(kernel, src, tracked), 1)
            (src / "bsd/retired.h").write_bytes(b"old\n")
            with self.assertRaisesRegex(ValueError, "extra XNU overlay"):
                kp.verify_overlays(kernel, src, tracked)
            target.write_bytes(b"stale\n")
            with self.assertRaisesRegex(ValueError, "stale XNU overlay"):
                kp.verify_overlays(kernel, src, tracked)

    def test_real_index_untouched_and_stale_tree_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src, kernel = base / "apple", base / "kernel"
            patches = kernel / "xnu26/patches"
            patches.mkdir(parents=True)
            subprocess.run(["git", "init", "-q", str(src)], check=True)
            kp.git(src, "config", "core.autocrlf", "false")
            f = src / "file.c"
            f.write_bytes(b"base\n")
            extra = src / "unrelated.h"
            extra.write_bytes(b"tracked\n")
            kp.git(src, "add", "file.c", "unrelated.h")
            kp.git(src, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                   "-c", "commit.gpgSign=false", "commit", "-qm", "base")
            rev = kp.git(src, "rev-parse", "HEAD").decode().strip()
            f.write_bytes(b"current\n")
            (patches / "one.patch").write_bytes(kp.git(src, "diff"))
            (patches / "series").write_bytes(b"one.patch\n")
            before = (src / ".git/index").read_bytes()
            self.assertEqual(kp.validate_patches(kernel, src, rev), (1, 1))
            self.assertEqual(before, (src / ".git/index").read_bytes())
            # A stale earlier patch outside the current patch targets must
            # fail, even if that extra change is staged in the source repo.
            extra.write_bytes(b"old change\n")
            kp.git(src, "add", "unrelated.h")
            staged = (src / ".git/index").read_bytes()
            with self.assertRaisesRegex(ValueError, "unexpected XNU source"):
                kp.validate_patches(kernel, src, rev)
            self.assertEqual(staged, (src / ".git/index").read_bytes())
            self.assertEqual(kp.validate_patches(kernel, src, rev, overlay_paths={Path("unrelated.h")}), (1, 1))
            extra.write_bytes(b"tracked\n")
            self.assertEqual(kp.validate_patches(kernel, src, rev), (1, 1))
            before = staged
            old_stat = f.stat()
            f.write_bytes(b"stale!!\n")
            os.utime(f, ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns))
            with self.assertRaisesRegex(ValueError, "stale XNU"):
                kp.validate_patches(kernel, src, rev)
            self.assertEqual(before, (src / ".git/index").read_bytes())
            with self.assertRaisesRegex(ValueError, "wrong base revision"):
                kp.validate_patches(kernel, src, "0" * 40)


if __name__ == "__main__":
    unittest.main()
