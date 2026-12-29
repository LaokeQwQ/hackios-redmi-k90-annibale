"""Stage and verify Apple target jetsamproperties plists alongside /annibale/LaunchDaemons.

On HackiOS, stage0.c (RAM boot) and init_mount.inc (flash boot) bind-mount /annibale/LaunchDaemons
over /System/Library/LaunchDaemons. Both launchd (via hw.jetsam_properties_product_type -> hw.mempath)
and RunningBoard (RBJetsamPropertyManager) read /System/Library/LaunchDaemons/com.apple.jetsamproperties.<target>.plist
directly from the filesystem, while expecting it NOT to appear inside /System/Library/xpc/launchd.plist's
LaunchDaemons job dictionary.
"""
import os
import plistlib
import shutil
from pathlib import Path

JETSAM_PREFIX = "com.apple.jetsamproperties."
REQUIRED_SECTIONS = ("System", "Daemon", "Extension")

# On K90, iconservicesagent loads libAnnibaleMetal + Mesa/freedreno whose idle dirty footprint
# exceeds stock V57's 15 MB InactiveHardMemoryLimit, causing memorystatus to kill it while idle
# and forcing a ~0.5 s cold respawn when SpringBoard re-renders dynamic Calendar/Clock icons.
K90_INACTIVE_HARD_MIN_MB = {
    "com.apple.iconservices.iconservicesagent": 256,
}

# On K90 with opt-in apple_jpeg=1, annibale-jpegd maps 12 MP+ (18+ MB) camera/CMPhoto IOSurfaces.
# 23G90 launchd (0x10000df54..0x10000dfd4) resolves Version4.Daemon.Override[label] ahead of
# Override.Global (ActiveSoft/InactiveHard = 6 MB), which in turn precedes the job's own plist.
# Also protect K90 zero-VM Apple ID / App Store / iCloud / APNs / MTP daemons and high-frequency
# stock Apple ID/Store/iCloud daemons (ported from GIT-LINCC/nx789j-hakios-ios26 Wave-61/68).
K90_DAEMON_JETSAM_OVERRIDES = {
    "com.annibale.jpegd": {
        "ActiveSoftMemoryLimit": 256,
        "InactiveHardMemoryLimit": 256,
        "JetsamPriority": 140,
    },
    "com.annibale.anisetted": {
        "ActiveSoftMemoryLimit": 48,
        "InactiveHardMemoryLimit": 32,
        "JetsamPriority": 100,
        "EnablePressuredExit": False,
    },
    "com.annibale.nacd": {
        "ActiveSoftMemoryLimit": 192,
        "InactiveHardMemoryLimit": 128,
        "JetsamPriority": 100,
        "ThreadLimit": 32,
        "EnablePressuredExit": False,
    },
    "com.annibale.mtpd": {
        "ActiveSoftMemoryLimit": 64,
        "InactiveHardMemoryLimit": 48,
        "JetsamPriority": 100,
        "EnablePressuredExit": False,
    },
    "com.apple.apsd": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.akd": {"ActiveSoftMemoryLimit": 64, "InactiveHardMemoryLimit": 48},
    "com.apple.accountsd": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.appleaccountd": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.appstored": {"ActiveSoftMemoryLimit": 96, "InactiveHardMemoryLimit": 64},
    "com.apple.amsaccountsd": {"ActiveSoftMemoryLimit": 64, "InactiveHardMemoryLimit": 48},
    "com.apple.amsengagementd": {"ActiveSoftMemoryLimit": 128, "InactiveHardMemoryLimit": 96},
    "com.apple.storekitd": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.jetpackassetd": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.cloudd": {"ActiveSoftMemoryLimit": 64, "InactiveHardMemoryLimit": 48},
    "com.apple.bird": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.cloudphotod": {"ActiveSoftMemoryLimit": 64, "InactiveHardMemoryLimit": 48},
    "com.apple.FileProvider": {"ActiveSoftMemoryLimit": 64, "InactiveHardMemoryLimit": 48},
    "com.apple.SecureBackupDaemon": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.protectedcloudstorage.protectedcloudkeysyncing": {
        "ActiveSoftMemoryLimit": 48,
        "InactiveHardMemoryLimit": 32,
    },
    "com.apple.ckdiscretionaryd": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.gamed": {"ActiveSoftMemoryLimit": 64, "InactiveHardMemoryLimit": 48},
    "com.apple.gamepolicyd": {"ActiveSoftMemoryLimit": 48, "InactiveHardMemoryLimit": 32},
    "com.apple.audiomxd": {"InactiveHardMemoryLimit": 160},
    "com.apple.mediaplaybackd": {"InactiveHardMemoryLimit": 160},
}

# Applied only when Version4.App.Override.Global is present (real V57 target plists).
K90_APP_GLOBAL_OVERRIDES = {
    "ActiveSoftMemoryLimit": 5120,
    "ActiveHardMemoryLimit": 5632,
    "InactiveSoftMemoryLimit": 384,
}

K90_EXTENSION_OVERRIDES = {
    "com.apple.fileprovider-nonui": {
        "ActiveHardMemoryLimit": 64,
        "InactiveHardMemoryLimit": 48,
    },
    "com.apple.widgetkit-extension": {
        "ActiveHardMemoryLimit": 160,
        "InactiveHardMemoryLimit": 128,
    },
}


def _merge_limit_floor(entry, spec):
    """Raise positive numeric limits to at least spec (preserving -1 unlimited) and set bool/missing keys."""
    changed = False
    for key, want in spec.items():
        cur = entry.get(key)
        if isinstance(want, bool):
            if cur is not want:
                entry[key] = want
                changed = True
        elif cur is None or (isinstance(cur, int) and not isinstance(cur, bool) and 0 < cur < want):
            entry[key] = want
            changed = True
    return changed


def apply_k90_jetsam_overrides(doc):
    """Apply K90-specific daemon, app, and extension memory overrides in Version4."""
    v4 = doc.get("Version4", {})
    overrides = v4.get("Daemon", {}).get("Override")
    if not isinstance(overrides, dict):
        return []
    patched = []
    for label, min_mb in K90_INACTIVE_HARD_MIN_MB.items():
        entry = overrides.get(label)
        if not isinstance(entry, dict):
            continue
        cur = entry.get("InactiveHardMemoryLimit")
        if isinstance(cur, int) and not isinstance(cur, bool) and 0 < cur < min_mb:
            entry["InactiveHardMemoryLimit"] = min_mb
            patched.append(label)
    for label, spec in K90_DAEMON_JETSAM_OVERRIDES.items():
        entry = overrides.get(label)
        if not isinstance(entry, dict):
            if label == "com.annibale.jpegd" or len(overrides) > 10:
                overrides[label] = dict(spec)
                patched.append(label)
            continue
        if _merge_limit_floor(entry, spec):
            patched.append(label)
    app_global = v4.get("App", {}).get("Override", {}).get("Global")
    if isinstance(app_global, dict) and _merge_limit_floor(app_global, K90_APP_GLOBAL_OVERRIDES):
        patched.append("App.Override.Global")
    ext_overrides = v4.get("Extension", {}).get("Override")
    if isinstance(ext_overrides, dict):
        for label, spec in K90_EXTENSION_OVERRIDES.items():
            entry = ext_overrides.get(label)
            if isinstance(entry, dict) and _merge_limit_floor(entry, spec):
                patched.append("Extension." + label)
    return patched


def is_jetsam_properties_plist(name):
    """Return True for target jetsamproperties configuration plists (not launchd jobs)."""
    return name.startswith(JETSAM_PREFIX) and name.endswith(".plist")


def validate_jetsam_properties(data, source_name):
    """Verify the plist carries a well-formed Version4 jetsam database."""
    doc = plistlib.loads(data)
    if not isinstance(doc, dict):
        raise ValueError(f"{source_name}: jetsamproperties root is not a dict")
    v4 = doc.get("Version4")
    if not isinstance(v4, dict):
        raise ValueError(f"{source_name}: missing Version4 dictionary")
    missing = [sec for sec in REQUIRED_SECTIONS if not isinstance(v4.get(sec), dict)]
    if missing:
        raise ValueError(f"{source_name}: Version4 missing sections {missing}")
    return doc


def stage_jetsam_properties(rootfs, dest_launchdaemons):
    """Copy target com.apple.jetsamproperties.*.plist from rootfs into dest_launchdaemons.

    Enforces mode 0644 so launchd's stat check (st_uid == 0 and (st_mode & 0o022) == 0) succeeds
    once mkapfs.py packs the directory with root ownership. Returns sorted staged filenames.
    """
    src_dir = Path(rootfs) / "System/Library/LaunchDaemons"
    dest_dir = Path(dest_launchdaemons)
    if not src_dir.is_dir():
        return []
    dest_dir.mkdir(parents=True, exist_ok=True)
    staged = []
    for src in sorted(src_dir.glob(JETSAM_PREFIX + "*.plist")):
        if not src.is_file():
            continue
        raw = src.read_bytes()
        doc = validate_jetsam_properties(raw, src.name)
        dst = dest_dir / src.name
        if apply_k90_jetsam_overrides(doc):
            dst.write_bytes(plistlib.dumps(doc, fmt=plistlib.FMT_BINARY))
        else:
            shutil.copyfile(src, dst)
        os.chmod(dst, 0o644)
        staged.append(src.name)
    return staged


def verify_jetsam_properties_staged(after_records, cache, staged):
    """Assert staged jetsamproperties files are packed in /LaunchDaemons and omitted from the job cache."""
    jobs = cache.get("LaunchDaemons", {})
    for name in staged:
        packed_path = "/LaunchDaemons/" + name
        if packed_path not in after_records:
            raise AssertionError(f"{packed_path} missing from packed root.apfs")
        cache_key = "/System/Library/LaunchDaemons/" + name
        if cache_key in jobs:
            raise AssertionError(f"{cache_key} must not be registered as a launchd job in xpc/launchd.plist")
