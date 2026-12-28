#!/usr/bin/env python3
"""Exercise the real APFS writer and reader with private host permissions, without a phone."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import assemble
from assemble import localfiles, package_root as boot


@unittest.skipUnless(os.name == "posix", "APFS packaging requires POSIX modes")
class BootVolume(unittest.TestCase):
    def setUp(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.root = self.work / "root"
        self.root.mkdir()
        for path in boot.PUBLIC_DIRS[1:]:
            d = self.root / path[1:]
            d.mkdir()
            d.chmod(0o755)
        self.air = self.root / boot.AIR[1:]
        self.air.write_bytes(b"air" * 8192)
        self.air.chmod(0o755)
        self.extra = self.root / "lib/ordinary.dylib"
        self.extra.write_bytes(b"untouched")
        self.extra.chmod(0o644)
        (self.root / "bin/alias").symlink_to("../lib/ordinary.dylib")
        self.image = self.work / "root.apfs"

    def pack(self):
        assemble.run([sys.executable, assemble.U / "tools/apfs/mkapfs.py", "-z", "--plain", "fw",
                      "-o", self.image, f"annibale={self.root}"], capture_output=True)

    def test_private_root_is_invisible_to_legacy_hash_but_fails_readback(self):
        old = localfiles.tree_digest(self.root)
        private = localfiles.tree_digest(self.root, include_root=True)
        self.pack()
        entries = localfiles.tree(self.root)
        # mkapfs now also repairs the volume root, independent of the staging tree.
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)
        boot.verify_image(self.image, "annibale", self.root, entries)
        with self.assertRaisesRegex(ValueError, "0755 boot directory"):
            boot.check_tree(self.root)
        # Even if a legacy writer returns 0700 for inode 2, reject it at readback.
        meta, _ = boot.records(self.image, "annibale", keep_bodies=False)
        self.assertEqual(meta["/"]["mode"], 0o40755)
        meta["/"]["mode"] = 0o40700
        with patch.object(boot, "records", return_value=(meta, {})):
            with self.assertRaisesRegex(ValueError, "0755 boot directory"):
                boot.verify_image(self.image, "annibale", self.root, entries)
        boot.stage_root(self.root)
        self.assertEqual(localfiles.tree_digest(self.root), old)
        self.assertNotEqual(localfiles.tree_digest(self.root, include_root=True), private)
        self.pack()
        boot.verify_image(self.image, "annibale", self.root, entries)
        self.extra.write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError, "contents mismatch"):
            boot.verify_image(self.image, "annibale", self.root, entries)
        with self.assertRaisesRegex(ValueError, "path set"):
            boot.verify_image(self.image, "annibale", self.root, entries[:-1])

    def test_reassembly_from_declared_and_legacy_manifests(self):
        boot.stage_root(self.root)
        for name in assemble.DMGS:
            (self.work / f"{name}.dmg").write_bytes(b"x")
        args = SimpleNamespace(ipsw=self.work, modem=self.air, bluetooth=self.air, zap=self.air,
                               iris=None, output=self.work / "out", header_version=1, wifi_mac_file=None)
        for legacy in (True, False):
            with self.subTest(legacy=legacy):
                self.air.chmod(0o644 if legacy else 0o755)
                self.pack()
                entries = localfiles.tree(self.root)
                expected = dict(tree_sha256=localfiles.tree_digest(self.root, include_root=not legacy),
                                root_sha256=assemble.digest(self.image), boot_sha256=localfiles.sha256(b"ok"),
                                firmware_sha256={})
                section = {"entries": entries}
                if not legacy:
                    section["mode"] = 0o755
                manifest = {"root": section, "volume": "annibale", "expected": expected,
                            "files": {"payload/loader-shell.img": "fixture"},
                            "ios": {"dmg_bytes": dict.fromkeys(assemble.DMGS, 1)}}

                def seal(root, payload, image, address=None, **options):
                    self.assertEqual(options["header_version"], args.header_version)
                    self.assertEqual(assemble.digest(root), expected["root_sha256"])
                    image.write_bytes(b"ok")

                with (patch.object(assemble, "RELEASE", self.work),
                      patch.object(assemble, "load_release", return_value=(manifest, [])),
                      patch.object(assemble, "seven_zip", return_value="7zz"), patch.object(assemble, "extract_ios"),
                      patch.object(assemble, "var_skeleton"), patch.object(assemble, "firmware", return_value={}),
                      patch.object(assemble, "seal_boot", side_effect=seal) as sealer,
                      contextlib.redirect_stdout(io.StringIO())):
                    assemble.build(args)
                    self.assertEqual(sealer.call_count, 1)
                    saved = assemble.digest(args.output / "root.apfs")
                    self.assertEqual(saved, expected["root_sha256"])
                    expected["boot_sha256"] = "bad"
                    with self.assertRaisesRegex(SystemExit, "generic boot image"):
                        assemble.build(args)
                    self.assertEqual(assemble.digest(args.output / "root.apfs"), saved)
                    section["mode"] = 0o700
                    with self.assertRaisesRegex(SystemExit, "invalid boot"):
                        assemble.build(args)
                    self.assertEqual(sealer.call_count, 2)

    def test_copytree_and_access(self):
        dest = self.work / "copy"
        shutil.copytree(self.root, dest, symlinks=True)
        with self.assertRaises(ValueError):
            boot.check_tree(dest)
        boot.stage_root(dest)
        boot.check_tree(dest)
        (dest / "bin").chmod(0o700)
        with self.assertRaisesRegex(ValueError, "/bin"):
            boot.check_tree(dest)
        self.assertEqual(self.root.stat().st_mode & 0o7777, 0o700)
        self.assertEqual(self.work.stat().st_mode & 0o7777, 0o700)

    def test_new_firmware_directory_counts_only_direct_root_children(self):
        self.pack()
        before, _ = boot.records(self.image, "annibale")
        boot.stage_root(self.root)
        fw = self.root / "fw"
        fw.mkdir()
        fw.chmod(0o755)
        (fw / "sample").write_bytes(b"fixture")
        self.pack()
        after, _ = boot.records(self.image, "annibale")
        added = {"/fw", "/fw/sample"}
        self.assertEqual(set(after) - set(before), added)
        counts = [before["/"]["nlink"], after["/"]["nlink"]]
        self.assertEqual(counts[1], counts[0] + 1)
        changes = {path: {"sha256": [None, after[path]["sha256"]]} for path in added}
        changes["/"] = {"nlink": counts}
        boot.check_changes(changes, added, before=before, after=after)

        # A legacy root may need the permitted mode repair at the same time.
        legacy = {**before, "/": {**before["/"], "mode": 0o40700}}
        repaired = {**changes, "/": {"nlink": counts, "mode": [0o40700, 0o40755]}}
        boot.check_changes(repaired, added, before=legacy, after=after)
        with self.assertRaises(ValueError):
            boot.check_changes(changes, added)  # no inode evidence
        with self.assertRaises(ValueError):
            boot.check_changes(changes, {"/fw/sample"}, before=before, after=after)
        with self.assertRaises(ValueError):
            boot.check_changes({"/": {"nlink": counts[::-1]}}, added, before=after, after=before)
        with self.assertRaises(ValueError):
            boot.check_changes({**changes, "/": {"nlink": [counts[0], counts[1] + 1]}},
                               added, before=before, after=after)
        with self.assertRaises(ValueError):
            # Even a matching +1 delta is insufficient if both counts are wrong.
            shifted = [n + 1 for n in counts]
            boot.check_changes({**changes, "/": {"nlink": shifted}}, added,
                               before={**before, "/": {**before["/"], "nlink": shifted[0]}},
                               after={**after, "/": {**after["/"], "nlink": shifted[1]}})

    def test_metadata_changes_are_scoped(self):
        air = {"mode": [0o100644, 0o100755]}
        root = {"mode": [0o40700, 0o40755]}
        boot.check_changes({"/": root, boot.AIR: air}, {boot.AIR})
        for name, change in [("/bin", root), ("/", air), ("/", {**root, "owner": [0, 1]}),
                             ("/", {"mode": [0o40700, 0o40777]}), (boot.AIR, {"mode": [0o120644, 0o100755]}),
                             (boot.AIR, {**air, "group": [0, 1]}), ("/lib/a", air)]:
            with self.subTest(path=name, change=change), self.assertRaises(ValueError):
                boot.check_changes({name: change}, {name})


if __name__ == "__main__":
    unittest.main()
