"""Check the APFS volume actually loaded by launchd, including its root inode."""
import hashlib
import os
import posixpath
import re
import stat

AIR = "/lib/libannibaleair.dylib"
PUBLIC_DIRS = ("/", "/bin", "/lib", "/etc", "/xpc", "/LaunchDaemons")
ROOT_MODE = 0o755
METAL_SOURCES = ("tools/userland-driver/annibalemetal.m", "tools/userland-driver/annibaledrawable.m")
AUDIO_INPUTS = (
    "userland/src/services/audio_plugin.c",
    "userland/src/services/audio_plugin_output.inc",
    "userland/src/services/audio_plugin_actuator.inc",
    "userland/src/services/audio_plugin_codec.inc",
    "userland/src/services/audio_plugin_controls.inc",
    "userland/src/services/annibale_audio.h",
)
BLUETOOL_INPUT = "userland/src/services/bluetool.c"
RUNTIME_FILES = {
    "air_sha256": AIR,
    "driver_sha256": "/lib/libannibalemetal.dylib",
    "driver_bundle_sha256": "/lib/AnnibaleMetal.bundle/AnnibaleMetal",
    "audio_sha256": "/lib/AnnibaleAudio.driver/AnnibaleAudio",
    "bluetool_sha256": "/bin/bluetool",
    "input26_sha256": "/bin/input26-service",
    "annsh_sha256": "/bin/annsh",
    "orientd_sha256": "/bin/orientd",
    "remoted_sha256": "/bin/annibale-remoted",
}
# Match the pack producer's always-present services, including their job
# descriptions. A matching binary alone does not establish source freshness.
SERVICE_SOURCES = (
    "userland/src/apps/orientd.c",
    "userland/com.annibale.orientd.plist",
    "userland/src/apps/annibale_remoted.c",
    "userland/src/apps/annibale_remoted_proto.h",
    "userland/com.annibale.remoted.plist",
)
INPUT_SOURCES = (
    "userland/src/annibale_boot_args.h",
    "userland/src/services/annibale_input.h",
    "userland/src/services/input26_service.c",
    "userland/src/services/input26_service.entitlements",
    "userland/src/services/input26_touch.inc",
    "userland/src/services/input26_ext_hid.c",
    "userland/src/services/input26_ext_hid.h",
    "userland/src/services/annibale_ext_hid.h",
    "userland/src/services/annibale_ext_hid_ios.h",
    "userland/src/services/input26_pedometer.inc",
    "userland/src/services/input26_environment.inc",
    "userland/src/services/input26_thermal.inc",
    "userland/src/services/input26_als_color.h",
    "userland/src/services/input26_pollers.inc",
    "userland/src/services/input26_sensor_reader.inc",
    "userland/src/services/input26_mag.c",
    "userland/src/services/input26_motion_fusion.c",
    "userland/src/services/input26_motion_fusion.h",
)


def metal_inputs(root):
    """Recompute transitive quoted includes from the checkout, not from the pack record."""
    quoted = re.compile(r'^\s*#\s*include\s+"([^"]+)"')
    pending = list(METAL_SOURCES)
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        path = root / name
        if not path.is_file():
            raise ValueError(f"driver input {name} is missing")
        seen.add(name)
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = quoted.match(line)
            if not match:
                continue
            child = posixpath.normpath(posixpath.join(posixpath.dirname(name), match[1]))
            if not child.startswith("tools/userland-driver/") or "\\" in child or ":" in child:
                raise ValueError(f"{name}: include outside the driver source tree")
            pending.append(child)
    return sorted(seen)


def runtime_files(record):
    """An explicit opt-out is different from an old, incomplete manifest."""
    paths = RUNTIME_FILES.copy()
    for flag, key in (("audio_enabled", "audio_sha256"), ("bluetooth_enabled", "bluetool_sha256")):
        if type(record.get(flag)) is not bool:
            raise ValueError(f"missing or invalid runtime selection: {flag}")
        if not record[flag]:
            if record.get(key) is not None:
                raise ValueError(f"{flag} conflicts with {key}")
            del paths[key]
    return paths


def records(path, volume_name=None, *, keep_bodies=True):
    """Capture inode metadata and optionally retain file data for the packer's job checks."""
    from apfs import Container, pick_volume, walk, ROOT_DIR_INO_NUM

    container = Container(str(path))
    try:
        volume = pick_volume(container, volume_name)
        meta, bodies = {}, {}
        for name, _, fid, kind in [("/", "", ROOT_DIR_INO_NUM, 4), *walk(volume, ROOT_DIR_INO_NUM)]:
            if name in meta:
                raise ValueError(f"duplicate path on boot volume: {name}")
            inode = volume.inode(fid)
            data = inode.contents() if kind == 8 else inode.symlink_target_bytes() if kind == 10 else b""
            if keep_bodies:
                bodies[name] = data
            meta[name] = {"kind": kind, "sha256": hashlib.sha256(data).hexdigest(),
                          **{k: getattr(inode, k) for k in
                             ["mode", "owner", "group", "create_time", "mod_time", "change_time",
                              "access_time", "protection_class", "bsd_flags", "internal_flags", "nlink"]},
                          "xattrs": {n: hashlib.sha256(volume.xattr_bytes(fid, n, inode.xattrs)).hexdigest()
                                     for n in inode.xattrs}}
        return meta, bodies
    finally:
        container.close()


def stage_root(root):
    # mkdir(mode=...) still respects umask, and copytree copies a private source's mode.
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("staging root must be a directory, not a link")
    root.chmod(ROOT_MODE)


def check_access(modes, *, legacy=False):
    """Require real searchable service directories. Never dereference a staged link."""
    for path in PUBLIC_DIRS:
        mode = modes.get(path, 0)
        if not stat.S_ISDIR(mode) or stat.S_IMODE(mode) != ROOT_MODE:
            raise ValueError(f"{path}: expected a 0755 boot directory, got {mode:o}")
    mode = modes.get(AIR, 0)
    allowed = (0o644, 0o755) if legacy else (0o755,)
    if not stat.S_ISREG(mode) or stat.S_IMODE(mode) not in allowed:
        raise ValueError(f"{AIR}: invalid boot library mode {mode:o}")


def check_tree(root, *, legacy=False):
    modes = {}
    for path in (*PUBLIC_DIRS, AIR):
        entry = root / path.lstrip("/")
        modes[path] = entry.lstat().st_mode
        if path != AIR and not stat.S_ISDIR(modes[path]):
            raise ValueError(f"{path}: expected a real directory")
    check_access(modes, legacy=legacy)


def _check_root_changes(changes, expected, before, after):
    diff = changes.get("/", {})
    allowed = {}
    if "mode" in diff:
        allowed["mode"] = [stat.S_IFDIR | 0o700, stat.S_IFDIR | ROOT_MODE]
    if before is not None and after is not None and "/" in before and "/" in after:
        # APFS directories store the immediate child count in the nlink field.
        # Creating /fw adds one to inode 2; files under /fw do not add more.
        old, new = ({name for name in tree if name != "/" and posixpath.dirname(name) == "/"}
                    for tree in (before, after))
        added = new - old
        if old - new or not added.issubset(expected) or not added.issubset(changes):
            raise ValueError("unexpected boot volume root children")
        counts = [len(old), len(new)]
        if [before["/"].get("nlink"), after["/"].get("nlink")] != counts:
            raise ValueError("boot volume root count does not match direct children")
        if added:
            allowed["nlink"] = counts
    if diff != allowed:
        raise ValueError(f"unexpected root metadata change: {sorted(diff)}")


def check_changes(changes, expected, *, before=None, after=None, check_change=None):
    """Permit only the two mode corrections made by this packer, never a type or owner change."""
    _check_root_changes(changes, expected, before, after)
    allowed = {"sha256", "xattrs", "internal_flags", "nlink"}
    for path, diff in changes.items():
        if path == "/":
            continue
        if path not in expected:
            raise ValueError(f"unexpected boot file change: {path}")
        fields = set(diff)
        if path == AIR and "mode" in fields:
            old_mode, new_mode = diff["mode"]
            if old_mode not in (0o100600, 0o100644, 0o100700) or new_mode != 0o100755:
                raise ValueError(f"unexpected AIR mode transition {old_mode:o} -> {new_mode:o}")
            fields.remove("mode")
        if "bsd_flags" in fields and check_change is not None:
            # A new payload may cross the compression threshold in the same
            # transaction as the AIR mode repair. Verify all remaining metadata.
            if before is None or after is None or path not in before or path not in after:
                raise ValueError(f"{path}: missing metadata for compression change")
            check_change(path, {k: diff[k] for k in fields}, before[path], after[path])
            fields.remove("bsd_flags")
        if not fields <= allowed:
            raise ValueError(f"{path}: unexpected metadata change: {sorted(fields - allowed)}")


def verify_image(path, volume, root, entries, *, legacy=False):
    """Read back all files, types, targets and modes, independently of compression and firmware."""
    meta, _ = records(path, volume, keep_bodies=False)
    check_access({name: item["mode"] for name, item in meta.items()}, legacy=legacy)
    expected = {"/" + rel for rel, *_ in entries}
    if len(expected) != len(entries) or set(meta) != expected | {"/"}:
        raise ValueError("boot volume path set differs from staged tree")
    for name, item in meta.items():
        if item["owner"] != 0 or item["group"] != 0:
            raise ValueError(f"{name}: unexpected owner on boot volume")
    for rel, kind, mode, target in entries:
        item = meta["/" + rel]
        want_kind, want_type = {"dir": (4, stat.S_IFDIR), "link": (10, stat.S_IFLNK),
                                "file": (8, stat.S_IFREG)}[kind]
        if item["kind"] != want_kind or stat.S_IFMT(item["mode"]) != want_type:
            raise ValueError(f"{rel}: boot volume type mismatch")
        # macOS and Linux store different symlink permission bits, not used for traversal.
        if kind != "link" and stat.S_IMODE(item["mode"]) != mode:
            raise ValueError(f"{rel}: boot volume mode mismatch")
        if kind == "file":
            with (root / rel).open("rb") as f:
                digest = hashlib.sha256()
                for block in iter(lambda: f.read(1 << 20), b""):
                    digest.update(block)
            if digest.hexdigest() != item["sha256"]:
                raise ValueError(f"{rel}: boot volume contents mismatch")
        elif kind == "link" and hashlib.sha256(os.fsencode(target)).hexdigest() != item["sha256"]:
            raise ValueError(f"{rel}: boot volume symlink target mismatch")
