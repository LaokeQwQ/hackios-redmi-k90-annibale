#!/usr/bin/env python3
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "hackios-xnu-userland/ios26/rootfs/usr/sbin/bluetoothd"
sys.path.insert(0, str(ROOT / "tools/k90auto"))
import package_bluetooth  # noqa: E402


class BluetoothPatchTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin" and SOURCE.is_file(),
                         "requires the private 23G90 bluetoothd fixture and macOS codesign")
    def test_23g90_startup_patch_and_entitlements(self):
        source = SOURCE
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), package_bluetooth.SOURCE_SHA256)
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "bluetoothd"
            package_bluetooth.patch_bluetoothd(source, dest)
            patched = dest.read_bytes()
            original = source.read_bytes()
            for offset, expected in package_bluetooth.PATCHES:
                self.assertEqual(original[offset:offset + 4], expected)
                self.assertEqual(patched[offset:offset + 4], package_bluetooth.NOP_ARM64)
            signature = subprocess.run(
                ["/usr/bin/codesign", "-dv", str(dest)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Signature=adhoc", signature.stderr)
            entitlements = subprocess.run(
                ["/usr/bin/codesign", "-d", "--entitlements", ":-", str(dest)],
                capture_output=True,
                check=True,
            ).stdout
            self.assertIn(b"com.apple.keystore.device", entitlements)


if __name__ == "__main__":
    unittest.main()
