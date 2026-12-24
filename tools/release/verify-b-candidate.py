#!/usr/bin/env python3
"""Read-only, local K90 B-candidate checks. Never talks to a phone.

Compare the actual boot image, the standalone file, the kernel build record
and every file on its APFS boot volume. This is not an AVB signature verifier,
a flasher or evidence that any given device has booted these bytes.
"""
import argparse
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import struct
import tempfile
import subprocess
import sys
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
K = ROOT / "hackios-xnu-kernel"
U = ROOT / "hackios-xnu-userland"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/k90auto"))
import kernel_provenance as kp  # noqa: E402
import package_diagnostics  # noqa: E402

LIMIT = 128 << 20
BOOT_SIZE = 96 << 20
TRIALS = ("screen_time_events", "powerlog_trial", "usb_device_events")
ENTRIES = {"loader.efi", "kernel", "kernel4k", "ramdisk", "rdimage", "cmdline", "identity", "memsize"}
MANDATORY = ENTRIES - {"kernel", "kernel4k"}


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(image):
    require(len(image) == BOOT_SIZE and image.startswith(b"ANDROID!"), "unexpected K90 boot format or size")
    ksize, rsize, page, version = (struct.unpack_from("<I", image, offset)[0] for offset in (8, 16, 36, 40))
    require(page == 2048 and version == 1, "wrong Android boot header or page size")
    roff = page + (ksize + page - 1) // page * page
    require(ksize > 0 and roff + rsize <= len(image), "boot sections outside image")
    stream = zlib.decompressobj(31)
    blob = stream.decompress(memoryview(image)[page:page + ksize], LIMIT + (32 << 20))
    require(stream.eof and not stream.unconsumed_tail, "truncated or oversized kernel gzip stream")
    at = blob.find(b"XNUP")
    require(0 < at <= len(blob) - 8, "missing standalone payload")
    size = struct.unpack_from("<I", blob, at + 4)[0] + 8
    require(32 <= size <= LIMIT and at + size <= len(blob), "invalid XNUP bounds")
    require(blob[at + size:] == bytes(-size % 16), "unexpected bytes following XNUP")
    return blob[at:at + size], (sha(blob[:at]), sha(stream.unused_data), sha(image[roff:roff + rsize]))


def command_limits():
    # Keep mkpayload's reserved byte count without importing its argument parser.
    path = K / "xnuloader/mkpayload.py"
    for item in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "LOADER_WORDS"
                                                for t in item.targets):
            reserved = len(ast.literal_eval(item.value).encode("ascii"))
            return 1024 - reserved, 4096 - reserved
    raise ValueError("missing loader command-line limits")


def entries(container):
    require(len(container) <= LIMIT, "standalone file too large")
    load(K / "tools/reseal-loader-img.py").validate_container(container)
    parts = {}
    pos = 8
    while pos < len(container) - 24:
        header, amount, _ = struct.unpack_from("<16sII", container, pos)
        name = header.split(b"\0", 1)[0].decode("ascii")
        require(name in ENTRIES and name not in parts and amount > 0 and
                header == name.encode().ljust(16, b"\0"), "unexpected, duplicate or empty XNUP entry")
        pos += 24
        parts[name] = memoryview(container)[pos:pos + amount]
        pos += (amount + 15) & ~15
    variants = set(parts) & {"kernel", "kernel4k"}
    require(len(variants) == 1 and set(parts) - variants == MANDATORY, "missing or ambiguous boot components")
    kernel = variants.pop()
    cmd = bytes(parts["cmdline"])
    require(cmd.endswith(b"\0") and cmd.count(b"\0") == 1 and len(cmd) <= 4096, "invalid command line")
    words = cmd[:-1].split()
    require(not any(word.split(b"=", 1)[0] in (b"rd", b"modem_enroll") for word in words),
            "unsupported device command line")
    short, long = command_limits()
    require(len(cmd) <= long and (len(cmd) > short) == (kernel == "kernel4k"),
            "kernel ABI selection does not match command line")
    require(len(parts["rdimage"]) <= 64 << 20, "resident boot volume exceeds limit")
    for key, value in ((b"rootdev", b"md0"), (b"root_apfs", b"ufs_darwin"),
                       (b"ufs", b"2"), (b"ufs_native", b"1")):
        require([v for v in words if v.split(b"=", 1)[0] == key] == [key + b"=" + value],
                "wrong or repeated root selection")
    require(parts["identity"] == b"v57\0", "unexpected target identity")
    require(re.fullmatch(rb"[0-9a-f]{1,16}\0", parts["memsize"]), "invalid memory window")
    if kernel == "kernel4k":
        require(b"annibale.bootargs.v3:4096" in bytes(parts[kernel]), "kernel lacks extended boot ABI")
    return kernel, parts


def compare(container, standalone, expected, baseline):
    key, parts = entries(container)
    require(set(expected) == {"kernel", "ramdisk", "rdimage", "loader.efi"}, "incomplete build evidence")
    for name in ("kernel", "ramdisk", "rdimage", "loader.efi"):
        value = sha(parts[key if name == "kernel" else name])
        if name in ("kernel", "ramdisk"):
            require(value != baseline[name], f"{name} unchanged from previous device image")
        require(value == expected[name], f"{name} does not match the current build")
    require(container == standalone, "standalone payload differs from the embedded container")
    return key


def check_trials(record, bodies):
    trials = record.get("service_trials")
    require(isinstance(trials, dict) and all(trials.get(k) is True for k in TRIALS),
            "required service trials not enabled")
    require(record.get("audio_enabled") is True and record.get("bluetooth_enabled") is True,
            "audio or Bluetooth missing from device profile")
    cache = plistlib.loads(bodies["/xpc/launchd.plist"])
    package_diagnostics.verify_service_trials(trials, cache, bodies.__getitem__)


def verify(image, baseline_image, loader, src, standalone):
    for f in (image, baseline_image):
        require(f.stat().st_size == BOOT_SIZE, "unexpected image length")
    raw = image.read_bytes()
    payload, external = unpack(raw)
    previous, old_external = unpack(baseline_image.read_bytes())
    require(external == old_external, "unexpected shim, firmware, DTB or outer ramdisk change")
    old_key, old = entries(previous)
    baseline = {"kernel": sha(old[old_key]), "ramdisk": sha(old["ramdisk"])}
    key, current = entries(payload)
    for name in baseline:
        require(sha(current[key if name == "kernel" else name]) != baseline[name],
                f"{name} unchanged from previous device image")
    del old, previous, current
    linked = kp.check_record(K, src)
    release = load(HERE / "build-release.py")
    packed = release.PACKED
    release.verify_app_pack(packed, ROOT)
    release.verify_release_root(packed / "root", complete=True)
    record = json.loads((packed / "manifest.json").read_text(encoding="utf-8"))
    require(standalone.stat().st_size <= LIMIT, "standalone file too large")
    expected = {"kernel": linked["kernel_sha256"], "ramdisk": record["root_sha256"],
                "rdimage": kp.digest(U / "userland/flashboot.apfs"), "loader.efi": kp.digest(loader)}
    key = compare(payload, standalone.read_bytes(), expected, baseline)
    version = release.loader_version(loader)
    require(version and version.startswith("M3E-"), "not an M3E loader")
    build = kp.git(K, "log", "-1", "--format=%H", "--", "xnuloader").strip()
    require(re.fullmatch(rb"[0-9a-f]{40}", build) and build + b"\0" in loader.read_bytes(),
            "loader is missing its current source build ID")
    volume = release.volume_name()
    listing = release.localfiles.tree(packed / "root")
    release.package_root.verify_image(packed / "root.apfs", volume, packed / "root", listing)
    _, bodies = release.package_root.records(packed / "root.apfs", volume)
    check_trials(record, bodies)
    for field, path in release.package_root.runtime_files(record).items():
        require(sha(bodies[path]) == record[field], f"APFS runtime mismatch: {path}")
    require(kp.digest(packed / "root.apfs") == expected["ramdisk"], "root changed during checks")
    # This checks the existing image's AVB metadata; no signing keys, no modification.
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / "boot.img"
        copy.write_bytes(raw)
        subprocess.run([sys.executable, "-I", str(K / "prebuilt/avb/avbtool.py"), "verify_image",
                        "--image", str(copy)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(kp.digest(image) == sha(raw), "image changed during verification")
    return {"candidate_only": True, "image_sha256": sha(raw), "kernel_type": key,
            "inputs": expected, "apfs_entries": len(listing) + 1, "trials": list(TRIALS),
            "kernel_commit": linked["kernel_commit"], "station_input_id": linked["station_input_id"],
            "air_input_id": record["air_input_id"], "air_sha256": record["air_sha256"],
            "loader_version": version}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--baseline", type=Path, required=True, help="previous known bootable local image")
    parser.add_argument("--loader", type=Path, required=True, help="current M3E loader EFI")
    parser.add_argument("--standalone", type=Path, default=K / "out/standalone-payload.bin")
    parser.add_argument("--src", type=Path, default=Path(os.environ.get("XNU26_SRC", K / "xnu-src/xnu-12377.121.6")))
    args = parser.parse_args()
    result = verify(args.image, args.baseline, args.loader, args.src.resolve(), args.standalone)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, zlib.error, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"candidate rejected: {exc}")
