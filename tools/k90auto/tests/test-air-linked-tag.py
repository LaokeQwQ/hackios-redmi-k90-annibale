#!/usr/bin/env python3
"""The packaged AIR ID must live inside the linked ARM64 library."""
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[2]
sys.path[:0] = [str(TESTS), str(TESTS.parent)]
import air_inputs as inputs  # noqa: E402
from air_tag_fixture import tag_fixture  # noqa: E402


class LinkedTag(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.lib = self.folder / "fixture.dylib"
        self.identity = "ab" * 32

    def test_malformed_or_wrong_artifacts(self):
        tag = tag_fixture(self.identity)
        self.lib.write_bytes(tag)
        inputs.check_tag(self.lib, self.identity)
        broken = [tag[:12], tag[:-1], tag_fixture(self.identity, 2),
                  tag_fixture("0" * 64), tag.replace(b"__k90_air", b"__discard"),
                  tag.replace(b"__TEXT", b"__DATA"),
                  tag_fixture("0" * 64) + inputs.TAG + self.identity.encode() + b"\0"]
        for offset, field in ((4, 7), (12, 1), (16, 200), (20, 0), (36, 2), (80, 1),
                              (96, 2), (144, 0xffffffff), (152, 16), (168, 1)):
            blob = bytearray(tag)
            struct.pack_into("<I", blob, offset, field)
            broken.append(blob)
        for i, data in enumerate(broken):
            with self.subTest(case=i):
                self.lib.write_bytes(data)
                with self.assertRaises(ValueError):
                    inputs.check_tag(self.lib, self.identity)

    def test_real_air_inventory_and_link(self):
        src = ROOT / "hackios-xnu-userland/tools/mesa/air"
        patches = inputs.patches_digest(src.parent)
        sources = {kind + name: inputs.digest(src / name)
                   for name in inputs.FILES for kind in ("source_sha256:", "tree_sha256:")}
        inputs.check_sources(src, sources, patches)
        identity = inputs.input_id(sources, patches)
        for name in ("air_metal_texture.inc", "air_metal_resource_private.h", "air_metal.c"):
            changed = {**sources, "source_sha256:" + name: "0" * 64}
            self.assertNotEqual(inputs.input_id(changed, patches), identity)
        text = (src / "air_metal.c").read_text(encoding="utf-8")
        first = text.index('#if defined(__APPLE__)\n#if __has_include("k90_air_build_id.h")')
        tag_c = self.folder / "marker.c"
        tag_c.write_text(text[first:text.index("#include <errno.h>", first)], encoding="utf-8")
        header = self.folder / inputs.HEADER
        header.write_bytes(inputs.header(identity))
        if sys.platform == "darwin":
            compiler = ["xcrun", "-sdk", "iphoneos", "clang", "-arch", "arm64e", "-miphoneos-version-min=16.0"]
        elif os.environ.get("K90_AIR_CROSS_CLANG"):
            compiler = [os.environ["K90_AIR_CROSS_CLANG"], "-target", "arm64-apple-ios16.0", "-fuse-ld=lld",
                        "-nostdlib"]
        else:
            self.skipTest("real AIR inventory checked; ARM64 Mach-O linker not configured")
        for stale in (False, True):
            if stale:
                header.write_bytes(inputs.header(self.identity))
            subprocess.run([*compiler, "-Os", "-dynamiclib", "-Wl,-dead_strip",
                            str(tag_c), "-o", str(self.lib)], check=True)
            if stale:
                with self.assertRaises(ValueError):
                    inputs.check_tag(self.lib, identity)
            else:
                inputs.check_tag(self.lib, identity)


if __name__ == "__main__":
    unittest.main()
