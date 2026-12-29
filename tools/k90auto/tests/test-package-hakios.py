#!/usr/bin/env python3
"""Host unit tests for package_hakios.py (Store26/FP26 inject size, MTP/Anisette/NACD staging, Landscape CC/NC)."""
import importlib.util
import os
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
K90AUTO = ROOT / "tools/k90auto"
sys.path.insert(0, str(K90AUTO))
import package_hakios  # noqa: E402
import package_jetsam  # noqa: E402


class PackageHakiosTest(unittest.TestCase):
    def test_inject_conf_fits_kernel_4094_limit(self):
        with patch.dict(sys.modules, {"apfs": Mock(), "mkapfs": Mock()}), patch.dict(os.environ, {}, clear=True):
            spec = importlib.util.spec_from_file_location("k90_pkg_check", K90AUTO / "package.py")
            pkg = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pkg)
            raw = pkg.INJECT.rstrip("\n ").encode("utf-8")
            self.assertLess(len(raw), 4095, f"etc/inject.conf too large: {len(raw)} bytes")
            self.assertIn("/annibale/lib/libannibale-store26.dylib", pkg.INJECT)
            self.assertIn("/annibale/lib/libannibale-fp26.dylib", pkg.INJECT)
            self.assertIn("/annibale/lib/libannibale-chrono26.dylib chronod", pkg.INJECT)

    def test_source_files_and_build_sh_parity(self):
        ul = ROOT / "hackios-xnu-userland"
        srcs = set(package_hakios.source_files(ul))
        self.assertIn("userland/src/inject/inject_chrono26.c", srcs)
        self.assertIn("userland/src/inject/inject_posterboard_gallery.inc", srcs)
        build_sh = (ul / "userland/build.sh").read_text(encoding="utf-8")
        for needle in (
            "libannibale-store26.dylib",
            "libannibale-fp26.dylib",
            "libannibale-chrono26.dylib",
            "CA_DISABLE_FILTER_MERGING",
        ):
            self.assertIn(needle, build_sh)
        init_mount = (ul / "userland/src/boot/init_mount.inc").read_text(encoding="utf-8")
        self.assertIn("/bin/annibale_anisetted", init_mount)
        self.assertIn("/private/var/hakios/anisette_url.txt", init_mount)
        self.assertIn("/private/var/hakios/.anisette_disabled", init_mount)

    def test_landscape_cc_env_and_staging_gating(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "dest"
            ld = dest / "LaunchDaemons"
            ld.mkdir(parents=True)
            cache = {"LaunchDaemons": {}}
            for name in package_hakios.LANDSCAPE_CC_JOBS:
                job = {"Label": name.removesuffix(".plist"), "ProgramArguments": ["/bin/true"]}
                (ld / name).write_bytes(plistlib.dumps(job, fmt=plistlib.FMT_BINARY))
                cache["LaunchDaemons"]["/System/Library/LaunchDaemons/" + name] = dict(job)

            touched = package_hakios.apply_landscape_cc_env(
                dest, cache, lambda n: "/System/Library/LaunchDaemons/" + n
            )
            self.assertEqual(touched, list(package_hakios.LANDSCAPE_CC_JOBS))
            for name in package_hakios.LANDSCAPE_CC_JOBS:
                on_disk = plistlib.loads((ld / name).read_bytes())
                self.assertEqual(on_disk["EnvironmentVariables"]["CA_DISABLE_FILTER_MERGING"], "1")
                self.assertEqual(cache["LaunchDaemons"]["/System/Library/LaunchDaemons/" + name], on_disk)

            # Stage annibale_mtpd + dylibs (including chrono26); anisetted/nacd plists stay omitted when absent.
            fake_obj = Path(td) / "obj"
            fake_obj.mkdir()
            products = {}
            for name in (
                package_hakios.MTP_BIN,
                package_hakios.STORE26_DYLIB,
                package_hakios.FP26_DYLIB,
                package_hakios.CHRONO26_DYLIB,
            ):
                p = fake_obj / name
                p.write_bytes(b"fake")
                products[name] = p
            staged = package_hakios.stage_all(
                ROOT / "hackios-xnu-userland", dest, products, cache,
                lambda n: "/System/Library/LaunchDaemons/" + n,
            )
            self.assertIn("/bin/annibale_mtpd", staged["files"])
            self.assertIn("/lib/libannibale-store26.dylib", staged["files"])
            self.assertIn("/lib/libannibale-chrono26.dylib", staged["files"])
            self.assertEqual(staged["jobs"], [package_hakios.MTP_JOB])
            self.assertFalse((ld / package_hakios.ANISETTE_JOB).exists())
            self.assertFalse((ld / package_hakios.NACD_JOB).exists())

            # When anisetted + nacd binaries ARE staged, both LaunchDaemon plists are emitted.
            for name in (package_hakios.ANISETTE_BIN, package_hakios.NACD_BIN):
                p = fake_obj / name
                p.write_bytes(b"fake")
                products[name] = p
            staged2 = package_hakios.stage_all(
                ROOT / "hackios-xnu-userland", dest, products, cache,
                lambda n: "/System/Library/LaunchDaemons/" + n,
            )
            self.assertIn(package_hakios.ANISETTE_JOB, staged2["jobs"])
            self.assertIn(package_hakios.NACD_JOB, staged2["jobs"])
            self.assertTrue((ld / package_hakios.ANISETTE_JOB).is_file())
            self.assertTrue((ld / package_hakios.NACD_JOB).is_file())

    def test_jetsam_v57_full_table_overrides(self):
        # Full table (>10 daemons) triggers V57 App.Override.Global and daemon overrides.
        daemons = {f"com.example.d{i}": {"InactiveHardMemoryLimit": 10} for i in range(12)}
        daemons["com.apple.apsd"] = {"ActiveSoftMemoryLimit": 24, "InactiveHardMemoryLimit": 24}
        daemons["com.apple.gamepolicyd"] = {"ActiveSoftMemoryLimit": 6, "InactiveHardMemoryLimit": 6}
        doc = {
            "Version4": {
                "System": {"Default": {"Global": {}}, "Override": {"Global": {}}},
                "App": {"Default": {"Global": {}}, "Override": {"Global": {
                    "ActiveSoftMemoryLimit": 2048, "ActiveHardMemoryLimit": 3072, "InactiveSoftMemoryLimit": 256,
                }}},
                "Daemon": {"Default": {"Global": {}}, "Override": daemons},
                "Extension": {"Default": {"Global": {}}, "Override": {
                    "com.apple.fileprovider-nonui": {"ActiveHardMemoryLimit": 20, "InactiveHardMemoryLimit": 20},
                }},
            }
        }
        patched = package_jetsam.apply_k90_jetsam_overrides(doc)
        self.assertIn("App.Override.Global", patched)
        self.assertIn("com.annibale.anisetted", patched)
        self.assertIn("com.annibale.nacd", patched)
        self.assertIn("com.annibale.mtpd", patched)
        self.assertEqual(doc["Version4"]["App"]["Override"]["Global"]["ActiveSoftMemoryLimit"], 5120)
        self.assertEqual(doc["Version4"]["App"]["Override"]["Global"]["ActiveHardMemoryLimit"], 5632)
        self.assertEqual(doc["Version4"]["App"]["Override"]["Global"]["InactiveSoftMemoryLimit"], 384)
        self.assertEqual(doc["Version4"]["Daemon"]["Override"]["com.apple.apsd"]["ActiveSoftMemoryLimit"], 48)
        self.assertEqual(doc["Version4"]["Daemon"]["Override"]["com.apple.gamepolicyd"]["ActiveSoftMemoryLimit"], 48)
        self.assertEqual(doc["Version4"]["Extension"]["Override"]["com.apple.fileprovider-nonui"]["ActiveHardMemoryLimit"], 64)
        self.assertEqual(package_jetsam.apply_k90_jetsam_overrides(doc), [])


if __name__ == "__main__":
    unittest.main()
