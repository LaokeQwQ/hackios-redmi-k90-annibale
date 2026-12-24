#!/usr/bin/env python3
"""Check the patched Apple source, then bind a fresh kernel output to its checkout.

This does not build, sign, ship or flash an image. The temporary Git index
never replaces the XNU checkout's real index or working files.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

BASE = "ac9718fb1af618d5ce8678d0dc6e8a58f252216f"
K = Path(__file__).resolve().parents[2] / "hackios-xnu-kernel"
KERNEL_OUT = Path("out/xnu12377-local.bin")
OBJECT = Path("BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837")
WIFI = Path("xnu-deps/build/ath12k/out/ath12k.o")
RECEIPT = Path("out/kernel-provenance.json")
INPUTS = ("xnu/files", "xnu26", "wifi/lx", "tools/mk-ath12k.sh", "tools/ath_build_id.py")


def git(repo, *args, env=None):
    return subprocess.check_output(["git", "-C", os.fspath(repo), *map(os.fspath, args)], env=env)


def digest(path):
    if not path.is_file() or path.is_symlink() or not path.stat().st_size:
        raise ValueError(f"missing, empty or linked input: {path.name}")
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def validate_patches(kernel, src, base=BASE, *, targets=None, overlay_paths=()):
    """Materialize the patch result as Git objects and compare it with the real tree."""
    if git(src, "rev-parse", "HEAD").decode().strip() != base:
        raise ValueError("applied XNU tree is at the wrong base revision")
    patches = kernel / "xnu26/patches"
    names = (patches / "series").read_text(encoding="utf-8").splitlines()
    if (not names or len(names) != len(set(names)) or
            any(not re.fullmatch(r"[A-Za-z0-9_.%+-]+\.patch", name) for name in names)):
        raise ValueError("invalid or duplicate patch names")
    with TemporaryDirectory() as tmp:
        objects = Path(tmp) / "objects"
        objects.mkdir()
        old = git(src, "rev-parse", "--git-path", "objects").decode().strip()
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"), GIT_OBJECT_DIRECTORY=str(objects),
                   GIT_ALTERNATE_OBJECT_DIRECTORIES=str((src / old).resolve()))
        git(src, "read-tree", base, env=env)
        git(src, "apply", "--cached", "--whitespace=nowarn", *(patches / n for n in names), env=env)
        changed = git(src, "diff", "--cached", "--name-only", "-z", base, env=env).decode().split("\0")
        files = [s for s in changed if s]
        if not files:
            raise ValueError("empty XNU patch result")
        # Compare bytes, not index timestamps (an old build tree may have fresh mtimes).
        index = git(src, "ls-files", "-s", "-z", "--", *files, env=env).decode().split("\0")
        expected = {row.split("\t", 1)[1]: row.split()[1] for row in index if row}
        actual = git(src, "hash-object", "--no-filters", "--", *expected, env=env).decode().splitlines()
        if len(actual) != len(expected):
            raise ValueError("incomplete XNU input scan")
        for (rel, value), got in zip(expected.items(), actual):
            if got != value or (src / rel).is_symlink():
                raise ValueError(f"stale XNU patch target: {rel}; use a fresh xnu26/apply.sh tree")
        if any((src / rel).exists() or (src / rel).is_symlink() for rel in set(files) - expected.keys()):
            raise ValueError("XNU still contains a file removed by the patch series")
        # Also reject edits to *other* tracked inputs, including remnants of
        # patches no longer listed in the current series. Use the temporary
        # index, not the developer's real (possibly staged) index.
        modified = git(src, "diff", "--no-ext-diff", "--no-renames", "--name-only",
                       "-z", "--", ".", ":(exclude)BUILD", env=env).decode().split("\0")
        # A small number of overlays replace existing Apple files. The
        # build copies those after preflight; record() checks their bytes.
        for rel in modified:
            if rel and Path(rel) not in overlay_paths:
                raise ValueError(f"unexpected XNU source modification: {rel}")
        if targets is not None:
            targets.update(Path(p) for p in expected)
        return len(names), len(files)


def overlay_sources(kernel):
    wanted = {}
    for folder in ("xnu/files", "xnu26/files"):
        for rel in git(kernel, "ls-files", "-z", "--", folder).decode().split("\0"):
            if rel:
                wanted[Path(rel).relative_to(folder)] = kernel / rel
    if not wanted:
        raise ValueError("no XNU overlay inputs")
    return wanted


def verify_overlays(kernel, src, patched):
    wanted = overlay_sources(kernel)
    for rel, path in wanted.items():
        target = src / rel
        if path.is_symlink() or target.is_symlink() or not target.is_file() or path.read_bytes() != target.read_bytes():
            raise ValueError(f"stale XNU overlay: {rel}")
    # A removed overlay can survive an incremental sync, particularly headers.
    # Only inspect tracked source directory roots, never the build tree.
    roots = sorted({rel.parts[0] for rel in wanted if len(rel.parts) > 1})
    if roots:
        others = git(src, "ls-files", "--others", "--exclude-standard", "-z", "--", *roots)
        for rel in others.decode().split("\0"):
            if rel and Path(rel) not in wanted and Path(rel) not in patched:
                raise ValueError(f"unexpected extra XNU overlay: {rel}")
    return len(wanted)


def check_station(kernel, linked):
    """Do not accept a new object paired with an older kernel, or the reverse."""
    tool = kernel / "tools/ath_build_id.py"
    if not tool.is_file() or tool.is_symlink():
        raise ValueError("missing station provenance tool")
    try:
        value = subprocess.check_output([sys.executable, "-B", str(tool),
                                         "--object", str(kernel / WIFI), "--kernel", str(linked)],
                                        text=True, stderr=subprocess.STDOUT, timeout=90).strip()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError("station source, object and linked kernel do not agree; rebuild Wi-Fi and XNU") from exc
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("invalid linked station build ID")
    return value


def record(kernel, src):
    if git(kernel, "status", "--porcelain", "--untracked-files=all", "--", *INPUTS):
        raise ValueError("uncommitted kernel build inputs")
    patched = set()
    count, targets = validate_patches(kernel, src, targets=patched, overlay_paths=overlay_sources(kernel))
    overlays = verify_overlays(kernel, src, patched)
    built = digest(src / OBJECT)
    if digest(kernel / KERNEL_OUT) != built:
        raise ValueError("kernel output differs from the linked build object")
    station = check_station(kernel, src / OBJECT)
    return {"format": 2, "station_input_id": station, "kernel_commit": git(kernel, "rev-parse", "HEAD").decode().strip(),
            "xnu_base": BASE, "patches": count, "patch_targets": targets, "overlays": overlays,
            "ath12k_sha256": digest(kernel / WIFI), "kernel_sha256": built}


def check_record(kernel, src):
    expected = json.loads((kernel / RECEIPT).read_text(encoding="utf-8"))
    actual = record(kernel, src)
    if actual != expected:
        raise ValueError("kernel build record is stale; rerun the kernel phase")
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["preflight", "record", "check"])
    parser.add_argument("--src", type=Path)
    args = parser.parse_args()
    src = (args.src or Path(os.environ.get("XNU26_SRC") or K / "xnu-src/xnu-12377.121.6")).resolve()
    if args.mode == "preflight":
        print("XNU: %d patches, %d patched paths match" % validate_patches(K, src, overlay_paths=overlay_sources(K)))
    elif args.mode == "record":
        evidence = record(K, src)
        path = K / RECEIPT
        with TemporaryDirectory(dir=path.parent) as tmp:
            new = Path(tmp) / path.name
            new.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
            if json.loads(new.read_text(encoding="utf-8")) != evidence:
                raise ValueError("kernel evidence write failed")
            os.replace(new, path)
        print("kernel recorded:", evidence["kernel_sha256"])
    else:
        print("kernel checked:", check_record(K, src)["kernel_sha256"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"kernel provenance: {exc}")
