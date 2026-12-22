"""Check the APFS volume actually loaded by launchd, including its root inode."""
import hashlib
import os
import stat

AIR = "/lib/libannibaleair.dylib"
PUBLIC_DIRS = ("/", "/bin", "/lib", "/etc", "/xpc", "/LaunchDaemons")
ROOT_MODE = 0o755
INPUT_SOURCES = (
    "userland/src/annibale_boot_args.h",
    "userland/src/services/annibale_input.h",
    "userland/src/services/input26_service.c",
    "userland/src/services/input26_service.entitlements",
    "userland/src/services/input26_pollers.inc",
    "userland/src/services/input26_mag.c",
    "userland/src/services/input26_motion_fusion.c",
    "userland/src/services/input26_motion_fusion.h",
)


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


def check_changes(changes, expected):
    """Permit only the two mode corrections made by this packer, never a type or owner change."""
    allowed = {"sha256", "xattrs", "internal_flags", "nlink"}
    for path, diff in changes.items():
        if path == "/":
            if diff != {"mode": [stat.S_IFDIR | 0o700, stat.S_IFDIR | ROOT_MODE]}:
                raise ValueError(f"unexpected root metadata change: {sorted(diff)}")
            continue
        if path not in expected:
            raise ValueError(f"unexpected boot file change: {path}")
        fields = set(diff)
        if path == AIR and "mode" in fields:
            before, after = diff["mode"]
            if before not in (0o100600, 0o100644, 0o100700) or after != 0o100755:
                raise ValueError(f"unexpected AIR mode transition {before:o} -> {after:o}")
            fields.remove("mode")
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
