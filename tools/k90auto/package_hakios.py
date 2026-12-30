# SPDX-License-Identifier: MIT
"""Full-stack Apple ID / App Store / iCloud / APNs / 2FA, FPFS/MTP, and Landscape CC/NC packager helpers."""
from pathlib import Path
import os
import plistlib
import shutil
import subprocess
import sys

ENABLED = os.environ.get("HAKIOS_STORE26", "1") == "1"
MTP_ENABLED = os.environ.get("HAKIOS_MTP", "1") == "1"
CHRONO_ENABLED = os.environ.get("HAKIOS_CHRONO26", "1") == "1"

STORE26_DYLIB = "libannibale-store26.dylib"
FP26_DYLIB = "libannibale-fp26.dylib"
CHRONO26_DYLIB = "libannibale-chrono26.dylib"
MTP_BIN = "annibale_mtpd"
ACCOUNTCTL_BIN = "annibale_accountctl"
FPDEC_BIN = "annibale_fpdec"
ANISETTE_BIN = "annibale_anisetted"
NACD_BIN = "annibale_nacd"
NFCD_BIN = "annibale_nfcd"

MTP_JOB = "com.annibale.mtpd.plist"
ANISETTE_JOB = "com.annibale.anisetted.plist"
NACD_JOB = "com.annibale.nacd.plist"
NFCD_JOB = "com.annibale.nfcd.plist"

STORE26_PROCESSES = (
    "Weather WeatherWidget weatherd AppStore appstored amsaccountsd amsengagementd "
    "storekitd itunesstored jetpackassetd accountsd appleaccountd akd mobileactivationd "
    "Maps Preferences passd itunescloudd amsondevicestoraged adprivacyd promotedcontentd "
    "absd installd installcoordinationd cdpd cloudd bird cloudphotod dataaccessd "
    "calaccessd com.apple.sbd ProtectedCloudKeySyncing apsd ind familycircled "
    "syncdefaultsd gamed icloudmailagent mstreamd"
)

FP26_PROCESSES = (
    "fileproviderd LocalStorageFileProvider runningboardd SharingUIService "
    "SharingViewService QuickLookUIExtension Preview VoiceMemos "
    "com.apple.MobileInstallationHelperService installd installcoordinationd "
    "com.apple.DocumentManager.Service"
)

CHRONO26_PROCESSES = "chronod"

# Landscape Control Center / Notification Center blur filter fix (ported from ref-nx789j).
LANDSCAPE_CC_JOBS = (
    "com.apple.backboardd.plist",
    "com.apple.SpringBoard.plist",
    "com.apple.SharingUIService.plist",
)

COMPILE_TARGETS = (
    *((STORE26_DYLIB, FP26_DYLIB, ACCOUNTCTL_BIN, FPDEC_BIN) if ENABLED else ()),
    *((CHRONO26_DYLIB,) if CHRONO_ENABLED else ()),
    *((MTP_BIN,) if MTP_ENABLED else ()),
    NFCD_BIN,
)


def inject_lines() -> str:
    lines = []
    if ENABLED:
        lines.append(f"/annibale/lib/{STORE26_DYLIB} {STORE26_PROCESSES}\n")
        lines.append(f"/annibale/lib/{FP26_DYLIB} {FP26_PROCESSES}\n")
    if CHRONO_ENABLED:
        lines.append(f"/annibale/lib/{CHRONO26_DYLIB} {CHRONO26_PROCESSES}\n")
    return "".join(lines)


def source_files(src_root: Path) -> list[str]:
    out = []
    pb_gal = src_root / "userland/src/inject/inject_posterboard_gallery.inc"
    if pb_gal.is_file():
        out.append("userland/src/inject/inject_posterboard_gallery.inc")
    if CHRONO_ENABLED and (src_root / "userland/src/inject/inject_chrono26.c").is_file():
        out.append("userland/src/inject/inject_chrono26.c")
    if ENABLED:
        for rel_dir, pat in (
            ("userland/src/inject", "inject_store26*"),
            ("userland/src/inject", "inject_fp26*"),
            ("userland/src/services", "annibale_accountctl.c"),
            ("userland/src/services", "annibale_anisette_util.h"),
            ("userland/src/services", "annibale_fpdec*"),
        ):
            for p in sorted((src_root / rel_dir).glob(pat)):
                if p.is_file():
                    out.append(str(p.relative_to(src_root)).replace("\\", "/"))
    if MTP_ENABLED:
        for p in sorted((src_root / "userland/src/services").glob("annibale_mtpd*")):
            if p.is_file():
                out.append(str(p.relative_to(src_root)).replace("\\", "/"))
        if (src_root / "userland/src/services" / MTP_JOB).is_file():
            out.append(f"userland/src/services/{MTP_JOB}")
    for p in sorted((src_root / "userland/src/services").glob("annibale_nfcd*")):
        if p.is_file():
            out.append(str(p.relative_to(src_root)).replace("\\", "/"))
    if (src_root / "userland/src/services" / NFCD_JOB).is_file():
        out.append(f"userland/src/services/{NFCD_JOB}")
    return out


def _sign_adhoc(path: Path, entitlements: Path | None = None) -> None:
    if sys.platform == "darwin":
        cmd = ["/usr/bin/codesign", "--force", "--sign", "-"]
        if entitlements and entitlements.is_file():
            cmd += ["--entitlements", str(entitlements)]
        cmd.append(str(path))
        subprocess.run(cmd, check=True)
    else:
        ldid = os.environ.get("LDID", "ldid")
        if entitlements and entitlements.is_file():
            subprocess.run([ldid, f"-S{entitlements}", str(path)], check=True)
        else:
            subprocess.run([ldid, "-S", str(path)], check=True)


def _cxx_base(arch: str, src_root: Path) -> list[str]:
    if sys.platform == "darwin":
        return ["/usr/bin/xcrun", "-sdk", "iphoneos", "clang++", "-arch", arch, "-miphoneos-version-min=26.0"]
    sdk = os.environ.get("IOS_SDK", str(src_root / "xnu-deps/26/sdk/iPhoneOS.sdk"))
    return ["xnu-clang++", "-arch", arch, "-isysroot", sdk, "-miphoneos-version-min=26.0"]


def _maybe_build_optional_daemons(
    src_root: Path, obj_dir: Path, out_dir: Path,
    products: dict[str, Path], commands: dict[str, list[str]],
) -> None:
    if not ENABLED:
        return
    services = src_root / "userland/src/services"
    daemon_dir = out_dir / "hakios-daemons"
    daemon_dir.mkdir(parents=True, exist_ok=True)
    # 1. annibale_anisetted (arm64e, apple-auth + MbedTLS static libs OR prebuilt override)
    prebuilt_ani = os.environ.get("HAKIOS_ANISETTED_BIN", "")
    ani_deps = Path(os.environ.get("ANI_DEPS", "/opt/k90/deps"))
    if prebuilt_ani and Path(prebuilt_ani).is_file():
        products[ANISETTE_BIN] = Path(prebuilt_ani)
    elif (ani_deps / "arm64e/libapple_auth_adi_arm64e.a").is_file() and (
        ani_deps / "arm64e/libmbedcrypto_arm64e.a"
    ).is_file():
        out_bin = daemon_dir / ANISETTE_BIN
        cmd = [
            *_cxx_base("arm64e", src_root),
            "-std=c++20", "-Os", "-fobjc-arc", "-Wall", "-Wextra", "-Werror",
            f"-ffile-prefix-map={src_root}=.",
            f"-ffile-prefix-map={ani_deps}=.",
            f"-I{services}",
            f"-I{ani_deps / 'apple-auth/include'}",
            f"-I{ani_deps / 'arm64e/aa_inc'}",
            f"-I{ani_deps / 'mbedtls/include'}",
            str(services / "annibale_anisetted.mm"),
            str(services / "annibale_fp_enroll.cpp"),
            str(ani_deps / "arm64e/libapple_auth_adi_arm64e.a"),
            str(ani_deps / "arm64e/libmbedcrypto_arm64e.a"),
            "-framework", "Foundation", "-framework", "Security",
            "-o", str(out_bin),
        ]
        with (out_dir / f"{ANISETTE_BIN}.build.log").open("w") as log:
            subprocess.run(cmd, stdout=log, stderr=log, check=True, cwd=src_root)
        _sign_adhoc(out_bin)
        out_bin.chmod(0o755)
        products[ANISETTE_BIN] = out_bin
        commands[ANISETTE_BIN] = cmd

    # 2. annibale_nacd (pure arm64 non-PAC Unicorn W^X static libs OR prebuilt override)
    prebuilt_nac = os.environ.get("HAKIOS_NACD_BIN", "")
    nac_deps = Path(os.environ.get("NAC_DEPS", str(ani_deps / "arm64")))
    iosstore_cpp = Path(os.environ.get("NAC_IOSSTORE_CPP", str(nac_deps / "iOSStore/app/src/main/cpp")))
    if prebuilt_nac and Path(prebuilt_nac).is_file():
        products[NACD_BIN] = Path(prebuilt_nac)
    elif (nac_deps / "lib/libipa_nac_ios.a").is_file() and (
        nac_deps / "lib/libunicorn_arm64.a"
    ).is_file() and iosstore_cpp.is_dir():
        out_bin = daemon_dir / NACD_BIN
        cmd = [
            *_cxx_base("arm64", src_root),
            "-std=c++20", "-O2", "-fobjc-arc", "-Wall", "-Wextra", "-Werror", "-Wno-deprecated-declarations",
            f"-ffile-prefix-map={src_root}=.",
            f"-ffile-prefix-map={nac_deps}=.",
            f"-I{services}",
            f"-I{iosstore_cpp}",
            "-isystem", str(nac_deps / "include"),
            str(services / "annibale_nacd.mm"),
            str(nac_deps / "lib/libipa_nac_ios.a"),
            str(nac_deps / "lib/libunicorn_arm64.a"),
            "-framework", "Foundation", "-framework", "Security", "-lz", "-lpthread",
            "-o", str(out_bin),
        ]
        with (out_dir / f"{NACD_BIN}.build.log").open("w") as log:
            subprocess.run(cmd, stdout=log, stderr=log, check=True, cwd=src_root)
        nacd_ent = services / "annibale_nacd.entitlements"
        _sign_adhoc(out_bin, nacd_ent if nacd_ent.is_file() else None)
        out_bin.chmod(0o755)
        products[NACD_BIN] = out_bin
        commands[NACD_BIN] = cmd


def build_all(src_root: Path, obj_dir: Path, out_dir: Path) -> tuple[dict[str, Path], dict[str, list[str]]]:
    products: dict[str, Path] = {}
    commands: dict[str, list[str]] = {}
    for target in COMPILE_TARGETS:
        cmd = [
            sys.executable,
            str(src_root / "userland/compile_targets.py"),
            "--obj-dir", str(obj_dir),
            "--target", target,
        ]
        with (out_dir / f"{target}.build.log").open("w") as log:
            subprocess.run(cmd, stdout=log, stderr=log, check=True, cwd=src_root)
        product = obj_dir / target
        product.chmod(0o755)
        products[target] = product
        commands[target] = cmd
    _maybe_build_optional_daemons(src_root, obj_dir, out_dir, products, commands)
    return products, commands


def stage_all(src_root: Path, dest: Path, products: dict[str, Path], cache: dict, cache_key_fn) -> dict:
    staged_files: list[str] = []
    staged_jobs: list[str] = []
    for name, src_path in products.items():
        if name.endswith(".dylib"):
            rel = "/lib/" + name
        else:
            rel = "/bin/" + name
        target = dest / rel.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, target)
        target.chmod(0o755)
        staged_files.append(rel)

    # Stage LaunchDaemon plists only when their /annibale/bin binary exists in dest.
    service_dir = src_root / "userland/src/services"
    candidates = [(NFCD_JOB, NFCD_BIN)]
    if MTP_ENABLED:
        candidates.append((MTP_JOB, MTP_BIN))
    if ENABLED:
        candidates.extend(((ANISETTE_JOB, ANISETTE_BIN), (NACD_JOB, NACD_BIN)))
    for job_name, bin_name in candidates:
        if not (dest / "bin" / bin_name).is_file():
            continue
        plist_src = service_dir / job_name
        if not plist_src.is_file():
            continue
        job = plistlib.loads(plist_src.read_bytes())
        blob = plistlib.dumps(job, fmt=plistlib.FMT_BINARY)
        (dest / "LaunchDaemons" / job_name).write_bytes(blob)
        cache["LaunchDaemons"][cache_key_fn(job_name)] = job
        staged_jobs.append(job_name)
    return {"files": staged_files, "jobs": staged_jobs}


def apply_landscape_cc_env(root: Path, cache: dict, cache_key_fn) -> list[str]:
    """Set CA_DISABLE_FILTER_MERGING=1 on compositor/CC jobs to fix landscape CC/NC blur."""
    touched: list[str] = []
    for name in LANDSCAPE_CC_JOBS:
        job_path = root / "LaunchDaemons" / name
        if not job_path.is_file():
            continue
        job = plistlib.loads(job_path.read_bytes())
        env = job.setdefault("EnvironmentVariables", {})
        if env.get("CA_DISABLE_FILTER_MERGING") != "1":
            env["CA_DISABLE_FILTER_MERGING"] = "1"
            job_path.write_bytes(plistlib.dumps(job, fmt=plistlib.FMT_BINARY))
            cache["LaunchDaemons"][cache_key_fn(name)] = job
            touched.append(name)
    return touched
