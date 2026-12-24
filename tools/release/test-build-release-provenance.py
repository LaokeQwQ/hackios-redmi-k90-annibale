#!/usr/bin/env python3
"""Verify ENG-19 third-party license, provenance and submodule commit checks in build-release.py."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("build_release", HERE / "build-release.py")
BR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BR)
sys.path.insert(0, str(HERE.parent / "k90auto/tests"))
from air_tag_fixture import tag_fixture  # noqa: E402


class BuildReleaseProvenanceTest(unittest.TestCase):
    def test_licenses_exist_and_include_trollstore(self):
        self.assertIn("TrollStore.LICENSE", BR.LICENSES)
        self.assertIn("qualcomm-gpu-firmware.NOTICE.txt", BR.LICENSES)
        for name, path in BR.LICENSES.items():
            self.assertTrue(path.is_file(), f"missing license file for {name}: {path}")

    def test_sources_includes_trollstore(self):
        commits = BR.sources(allow_dirty=True)
        for repo in ("workspace", "hackios-xnu-kernel", "hackios-xnu-userland", "TrollStore"):
            self.assertIn(repo, commits)
            self.assertTrue(len(commits[repo]) >= 40, f"bad commit hash for {repo}: {commits[repo]}")

    def test_third_party_provenance_and_firmware_disjoint(self):
        self.assertTrue(set(BR.VENDOR_FIRMWARE).isdisjoint(BR.RELEASE_FIRMWARE))
        prov = BR.THIRD_PARTY_PROVENANCE
        for key in (
            "hackios-xnu-kernel/prebuilt/uefi/mkbootimg.py",
            "hackios-xnu-kernel/prebuilt/avb/avbtool.py",
            "TrollStore",
            "qualcomm-gpu-firmware",
            "apfs-tool",
            "vendor-firmware-local-extract",
        ):
            self.assertIn(key, prov)
        self.assertEqual(set(prov["apfs-tool"]["files"]), set(BR.APFS_TOOLS))
        self.assertEqual(set(prov["vendor-firmware-local-extract"]["files"]), set(BR.VENDOR_FIRMWARE))
        for item in prov.values():
            for field in ("license_file", "notice_file"):
                if field in item:
                    fname = Path(item[field]).name
                    self.assertIn(fname, BR.LICENSES)

    def test_loader_version_reads_the_menu_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            efi = Path(tmp) / "loader-phone.efi"
            efi.write_bytes(b"MZ\0\0" + b"x" * 64 + b"XNULOADER-VERSION:v0.2.6\0" + b"\0" * 16)
            self.assertEqual(BR.loader_version(efi), "v0.2.6")
            efi.write_bytes(b"MZ" + b"XNULOADER-VERSION:af7b884730f8-dirty\0")
            self.assertEqual(BR.loader_version(efi), "af7b884730f8-dirty")
            efi.write_bytes(b"MZ" + b"build-id af7b884730f8dddd257ab4473203778f8537d3da\0")
            self.assertIsNone(BR.loader_version(efi))

    def test_app_pack_rejects_previous_source_and_mixed_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkout = Path(tmp)
            packed = checkout / "packed"

            def fixture(path, body):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
                return path

            app = fixture(packed / "root/lib/libannibale-app.dylib", b"previous dylib")
            config = fixture(packed / "root/etc/inject.conf",
                             b"/annibale/lib/libannibale-app.dylib systemstatusd\n")
            image = fixture(packed / "root.apfs", b"previous packed image fixture")
            input26 = fixture(packed / "root/bin/input26-service", b"previous input service")
            annsh = fixture(packed / "root/bin/annsh", b"command mailbox")
            package = fixture(checkout / "tools/k90auto/package.py", b"package source")
            video = fixture(checkout / "tools/k90auto/package_video.py", b"video plugin build")
            checks = fixture(checkout / "tools/k90auto/package_root.py", b"APFS checks")
            sources = {f"userland/src/inject/{name}": fixture(
                checkout / "hackios-xnu-userland/userland/src/inject" / name, name.encode())
                for name in ("inject_app.c", "inject_app_network.inc")}
            runtime = {key: fixture(packed / "root" / rel.lstrip("/"), key.encode())
                       for key, rel in BR.package_root.RUNTIME_FILES.items()
                       if key not in ("input26_sha256", "annsh_sha256")}
            driver = checkout / "hackios-xnu-kernel"
            for rel in BR.package_root.METAL_SOURCES:
                sources[rel] = fixture(driver / rel, b'#include "common.inc"\n')
            for name, body in (("common.inc", b'#include "row.inc"\n'), ("row.inc", b"row alignment")):
                rel = f"tools/userland-driver/{name}"
                sources[rel] = fixture(driver / rel, body)
            for rel in (*BR.package_root.INPUT_SOURCES, *BR.package_root.AUDIO_INPUTS,
                        BR.package_root.BLUETOOL_INPUT, "userland/src/apps/orientd.c"):
                sources[rel] = fixture(checkout / "hackios-xnu-userland" / rel, rel.encode())
            annsh_src = "userland/src/apps/annsh.c"
            sources[annsh_src] = fixture(checkout / "hackios-xnu-userland" / annsh_src, b"command mailbox source")
            builder = "userland/compile_targets.py"
            sources[builder] = fixture(checkout / "hackios-xnu-userland" / builder, b"input service target")
            air_dir = checkout / "hackios-xnu-userland/tools/mesa/air"
            air_sources = {}
            for name in BR.air_inputs.FILES:
                path = fixture(air_dir / name, name.encode())
                for kind in ("source", "tree"):
                    air_sources[f"{kind}_sha256:{name}"] = BR.digest(path)
            fixture(air_dir.parent / "rebase-26/test.patch", b"patch")
            fixture(air_dir.parent / "frontend.patch", b"frontend")
            fixture(driver / "tools/userland-driver/air_metal_reflection.h", b"air_metal_reflection.h")
            air_id = BR.air_inputs.input_id(air_sources, BR.air_inputs.patches_digest(air_dir.parent))
            runtime["air_sha256"].write_bytes(tag_fixture(air_id))
            air_builder = fixture(checkout / "tools/k90auto/build-air.py", b"AIR builder")
            air_checks = fixture(checkout / "tools/k90auto/air_inputs.py", b"AIR source list")
            manifest = packed / "manifest.json"

            def record():
                manifest.write_text(json.dumps({
                    "root_sha256": BR.digest(image),
                    "audio_enabled": True,
                    "bluetooth_enabled": True,
                    **{key: BR.digest(path) for key, path in runtime.items()},
                    "app_dylib_sha256": BR.digest(app),
                    "input26_sha256": BR.digest(input26),
                    "annsh_sha256": BR.digest(annsh),
                    "inject_conf_sha256": BR.digest(config),
                    "package_script_sha256": BR.digest(package),
                    "package_video_sha256": BR.digest(video),
                    "package_root_sha256": BR.digest(checks),
                    "build_air_sha256": BR.digest(air_builder),
                    "air_inputs_sha256": BR.digest(air_checks),
                    "air_source_sha256": air_sources["source_sha256:air_metal.c"],
                    "air_sources": air_sources,
                    "air_input_id": air_id,
                    "air_patches_sha256": BR.air_inputs.patches_digest(air_dir.parent),
                    "sources": {name: BR.digest(path) for name, path in sources.items()},
                }))

            record()
            BR.verify_app_pack(packed, checkout)
            for stale_path in (air_dir / "air_metal_texture.inc", air_dir / "air_metal_resource_private.h",
                               air_dir.parent / "rebase-26/test.patch", air_builder, air_checks):
                with self.subTest(changed=stale_path.name):
                    old = stale_path.read_bytes()
                    stale_path.write_bytes(b"new source with previous library")
                    with self.assertRaisesRegex(SystemExit, "AIR|Mesa"):
                        BR.verify_app_pack(packed, checkout)
                    stale_path.write_bytes(old)
            BR.verify_app_pack(packed, checkout)
            app_net = sources["userland/src/inject/inject_app_network.inc"]
            app_net.write_bytes(b"current network hook source")
            # Old root and root image still agree; the previous release root check accepts it.
            BR.verify_release_root(packed / "root")
            with self.assertRaisesRegex(SystemExit, "inject_app_network.inc"):
                BR.verify_app_pack(packed, checkout)

            app.write_bytes(b"current dylib")
            image.write_bytes(b"current packed image fixture")
            record()
            BR.verify_app_pack(packed, checkout)
            for path in (app, config, image, package, video, checks, input26, annsh, *runtime.values(), *sources.values()):
                with self.subTest(path=path.name):
                    original = path.read_bytes()
                    path.write_bytes(b"stale input")
                    with self.assertRaisesRegex(SystemExit, "differs from the app pack record"):
                        BR.verify_app_pack(packed, checkout)
                    path.write_bytes(original)
            valid = json.loads(manifest.read_text())
            for broken, message in (
                ("{", "unreadable pack manifest"),
                ("null", "invalid app pack manifest"),
                (json.dumps({**valid, "openh264_archive_sha256": "a" * 64}), "experimental OpenH264 pack"),
                (json.dumps({**valid, "sources": []}), "invalid app pack manifest"),
                (json.dumps({**valid, "audio_enabled": None}), "runtime selection"),
                (json.dumps({**valid, "bluetooth_enabled": False}), "conflicts with bluetool_sha256"),
                (json.dumps({**valid, "driver_bundle_sha256": None}), "invalid SHA-256 for driver_bundle_sha256"),
                (json.dumps({**valid, "root_sha256": 123}), "invalid SHA-256 for root_sha256"),
                (json.dumps({**valid, "sources": {}}), "invalid SHA-256 for userland/src/inject/inject_app.c"),
            ):
                with self.subTest(broken=message):
                    manifest.write_text(broken)
                    with self.assertRaisesRegex(SystemExit, message):
                        BR.verify_app_pack(packed, checkout)
            disabled = {**valid, "audio_enabled": False, "audio_sha256": None,
                        "bluetooth_enabled": False, "bluetool_sha256": None}
            manifest.write_text(json.dumps(disabled))
            BR.verify_app_pack(packed, checkout)
            manifest.unlink()
            with self.assertRaisesRegex(SystemExit, "unreadable pack manifest"):
                BR.verify_app_pack(packed, checkout)

    def test_verify_release_root_strips_ax_and_keeps_statusbar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "lib").mkdir()
            (root / "etc").mkdir()
            (root / "lib/libannibale-statusbar.dylib").write_bytes(b"sb")
            (root / "etc/inject.conf").write_text("/annibale/lib/libannibale-statusbar.dylib SpringBoard\n")
            BR.verify_release_root(root)

            (root / "lib/libannibale-ax.dylib").write_bytes(b"ax")
            with self.assertRaises(SystemExit):
                BR.verify_release_root(root)
            (root / "lib/libannibale-ax.dylib").unlink()

            (root / "etc/inject.conf").write_text("/annibale/lib/libannibale-ax.dylib SpringBoard\n")
            with self.assertRaises(SystemExit):
                BR.verify_release_root(root)

            (root / "etc/inject.conf").write_text("/annibale/lib/libannibale-statusbar.dylib " + ("A" * 4096) + "\n")
            with self.assertRaises(SystemExit):
                BR.verify_release_root(root)

    def test_boot_defaults_header_bundled_for_mkstandalone(self):
        # assemble.py runs mkstandalone.py from the release tree, which reads this header there
        spec = importlib.util.spec_from_file_location("mkstandalone", BR.K / "xnuloader/mkstandalone.py")
        mk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mk)
        header = mk.BOOT_DEFAULTS_HEADER.relative_to(BR.REPO.resolve()).as_posix()
        self.assertIn(header, BR.BUNDLED_TOOLS)
        for rel in BR.BUNDLED_TOOLS:
            self.assertTrue((BR.REPO / rel).exists(), f"bundled file missing: {rel}")

    def test_commcenter_bundled_tool_and_refused_in_bundle_root(self):
        self.assertIn("hackios-xnu-userland/userland/mkcommcenter.py", BR.BUNDLED_TOOLS)
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            (bundle / "root/lib").mkdir(parents=True)
            (bundle / "root/lib/CommCenter").write_bytes(b"apple-binary")
            with self.assertRaisesRegex(SystemExit, "commcenter recipe"):
                BR.private(bundle)


if __name__ == "__main__":
    unittest.main()
