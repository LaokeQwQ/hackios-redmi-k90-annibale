#!/usr/bin/env python3
"""Run the on-demand job packer in isolation. No mounts, daemons or device required."""
import argparse
from copy import deepcopy
import importlib.util
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "tools/k90auto"
sys.path.insert(0, str(SRC))
import package_diagnostics as diag  # noqa: E402

DAEMONS = Path("System/Library/LaunchDaemons")
SETTINGS_AGENT = "com.apple.ScreenTimeSettingsAgent"
CONFIG = "com.apple.configd"
LOCAL = "com.apple.mobile.lockdown"
LABELS = [*diag.POWER_PROVIDERS, SETTINGS_AGENT, *diag.SCREEN_EVENTS, CONFIG, *diag.DETAIL_PROVIDERS,
          diag.MOBILEASSET_JOB, diag.SPACEATTRIBUTION_JOB]


def fixture(label):
    job = dict(Label=label, ProgramArguments=["/usr/libexec/" + label], KeepAlive=True,
               RunAtLoad=True, MachServices={label: True})
    if label == LOCAL:
        job.pop("KeepAlive")
        job.pop("MachServices")
        job["Sockets"] = dict(MyUnixSocket=dict(SockFamily="Unix", SockPathName="/var/run/lockdown.sock"),
                              MyIPv4Socket=dict(SockFamily="IPv4", SockServiceName="62078"),
                              MyIPv6Socket=dict(SockFamily="IPv6", SockServiceName="62078"))
        match = dict(IOMatchAll=True, IOMatchLaunchStream=True, IOProviderClass="IOResources",
                     IOPropertyMatch=dict(AppleUSBCableType="USBHost"))
        job["LaunchEvents"] = {"com.apple.iokit.matching": {"com.apple.lockdown.USBHost": match}}
    if label == diag.MOBILEASSET_JOB:
        # Independent stock 23G90 values, not the verifier's constants.
        job["ProgramArguments"] = ["/usr/libexec/mobileassetd"]
        job["MachServices"] = {"com.apple.mobileassetd": True, "com.apple.mobileassetd.v2": True}
    if label == diag.SPACEATTRIBUTION_JOB:
        job["MachServices"] = {diag.SPACEATTRIBUTION_ENDPOINT: True}
        job["_LimitLoadToDeviceTree"] = {"filesystems": "e-apfs"}
    if label == CONFIG:
        job["MachServices"]["com.apple.SystemConfiguration.USBDeviceConfig"] = True
    if label == "com.apple.PerfPowerServices":
        job["UserName"] = "mobile"
        job["ProgramArguments"] = ["/usr/libexec/PerfPowerServices"]
        job["MachServices"] = dict.fromkeys(("com.apple.powerlog-GRRRR-Lite",
                                             "com.apple.powerlog.plxpclogger.xpc",
                                             "com.apple.powerlog_mover"), True)
    if label == "com.apple.PerfPowerServicesExtended":
        job["KeepAlive"] = {"PathState": {"/var/mobile/Library/Caches/powerlogd.launchd": True}}
        job["ProgramArguments"] = ["/usr/libexec/PerfPowerServicesExtended"]
        job["MachServices"] = dict.fromkeys(("com.apple.powerlog-GRRRR-FULL",
                                             "com.apple.powerlogd.XPCService.xpc"), True)
    if label == "com.apple.powerlogHelperd":
        job["ProgramArguments"] = ["/usr/bin/powerlogHelperd"]
        job["MachServices"] = {"com.apple.powerlogHelperd.XPCService.xpc": True}
    if label in ("com.apple.PowerUIAgent", "com.apple.batteryintelligenced"):
        job.pop("ProgramArguments")
        names = ["com.apple.system.powersources.source", "unrelated"]
        if label == "com.apple.PowerUIAgent":
            job.update(Program="/usr/libexec/PowerUIAgent", UserName="mobile",
                       MachServices={"com.apple.powerui.bdcdata": True})
            names += ["com.apple.powerlog.batteryServiceNotification",
                      "com.apple.system.powermanagement.poweradapter"]
        else:
            services = ("batteryanalysis", "batteryanalysismanager", "batteryalgorithmscontrol")
            job.update(Program="/usr/libexec/batteryintelligenced", UserName="root",
                       MachServices={label + "." + name: True for name in services})
            names += ["com.apple.system.powersources.chargingiconography"]
        job["LaunchEvents"] = {"com.apple.notifyd.matching": {n: {"Notification": n} for n in names},
                               "com.apple.xpc.activity": {"existing": {"Interval": 3600}},
                               "unrelated": {"ignored": {}}}
    if label in diag.SCREEN_ENDPOINTS:
        job["MachServices"][diag.SCREEN_ENDPOINTS[label]] = True
    if label in diag.SCREEN_EVENTS:
        topic, names = diag.SCREEN_EVENTS[label]
        group = "screenTime" if label == "com.apple.dmd" else "deviceActivity"
        criteria = (dict(PostInstall=True, RequiresBuddyComplete=True, Priority="Maintenance")
                    if topic == diag.MIGRATION else dict(SettingsGroups=[group]))
        job["LaunchEvents"] = {topic: {name: criteria for name in names},
                               "com.apple.notifyd.matching": {"other": {}}}
    if label in diag.SCREEN_NOTIFY:
        job["LaunchEvents"][diag.NOTIFY].update({name: {"Notification": name} for name in diag.SCREEN_NOTIFY[label]})
    if label in diag.SCREEN_DIST:
        job["LaunchEvents"][diag.DISTRIBUTED] = deepcopy(diag.SCREEN_DIST[label])
    if label in diag.DETAIL_PROVIDERS:
        program, user, names = diag.DETAIL_PROVIDERS[label]
        job["ProgramArguments"] = [program]
        job["MachServices"] = dict.fromkeys(names, True)
        if user:
            job["UserName"] = user
    return job


def rejected(f, reason):
    try:
        f()
    except ValueError as e:
        assert reason in str(e), e
        return
    raise AssertionError(f"missing validation: {reason}")


def exercise(root, source):
    src = root / "tools/k90auto"
    src.mkdir(parents=True)
    for name in ("air_inputs.py", "package.py", "package_apfs.py", "package_bluetooth.py", "package_control.py",
                 "package_diagnostics.py", "package_hakios.py", "package_jetsam.py", "package_root.py", "package_touchid.py", "package_video.py"):
        shutil.copyfile(SRC / name, src / name)
    kernel = root / "hackios-xnu-kernel"
    for name in ("userland", "ios26", "tools/apfs", "tools/mesa"):
        (kernel / name).mkdir(parents=True)
    driver = ROOT / "hackios-xnu-kernel/tools/userland-driver"
    (kernel / "tools/userland-driver").symlink_to(driver, target_is_directory=True)
    shutil.copyfile(ROOT / "hackios-xnu-userland/userland/mkjobs.py", kernel / "userland/mkjobs.py")
    ios = kernel / "ios26/rootfs"
    (ios / DAEMONS).mkdir(parents=True)
    originals = {}
    for label in [*LABELS, LOCAL]:
        path = DAEMONS / (label + ".plist")
        data = (source / path).read_bytes() if source else plistlib.dumps(fixture(label))
        (ios / path).write_bytes(data)
        job = originals[label] = plistlib.loads(data)
        program = Path(job.get("Program") or job["ProgramArguments"][0]).relative_to("/")
        if ".." in program.parts:
            raise ValueError("unexpected program path")
        (ios / program).parent.mkdir(parents=True, exist_ok=True)
        (ios / program).touch()

    def build(name, env, seed=None):
        dest = root / name
        (dest / "LaunchDaemons").mkdir(parents=True)
        (dest / "xpc").mkdir()
        for cache_key, seeded_job in (seed or {}).items():
            prefix = "/System/Library/LaunchDaemons/"
            if cache_key.startswith(prefix):
                seeded_path = dest / "LaunchDaemons" / cache_key[len(prefix):]
                seeded_path.write_bytes(plistlib.dumps(seeded_job))
        with patch.dict(sys.modules, {"apfs": Mock(), "mkapfs": Mock()}), patch.dict(os.environ, env, clear=True):
            spec = importlib.util.spec_from_file_location("package", src / "package.py")
            package = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(package)
            local = LOCAL + ".plist"
            subprocess.run([sys.executable, str(kernel / "userland/mkjobs.py"), str(ios),
                            str(dest / "LaunchDaemons"), LOCAL], check=True, stdout=subprocess.DEVNULL)
            staged = plistlib.loads((dest / "LaunchDaemons" / local).read_bytes())
            key = "/System/Library/LaunchDaemons/" + local
            cache, added = package.add_rest_jobs(dest, {"LaunchDaemons": {key: staged, **(seed or {})}})
        assert plistlib.loads((dest / "xpc/launchd.plist").read_bytes()) == cache
        assert set(added) == {label + ".plist" for label in LABELS
                              if label != diag.POWER_JOB or env.get("POWERLOG_TRIAL") == "1"}
        bodies = {"/LaunchDaemons/" + n: (dest / "LaunchDaemons" / n).read_bytes() for n in [*added, local]}
        diag.verify_service_trials(package.SERVICE_TRIALS, cache, bodies.__getitem__)
        for key, job in cache["LaunchDaemons"].items():
            assert plistlib.loads(bodies[key.removeprefix("/System/Library")]) == job
            label = job["Label"]
            assert job.get("MachServices") == originals[label].get("MachServices")
            if label == diag.POWER_JOB and env.get("POWERLOG_TRIAL") == "1":
                assert job.get("RunAtLoad") is True
            else:
                assert "RunAtLoad" not in job
            if label == CONFIG and env.get("USB_DEVICE_EVENTS") == "1":
                assert job["KeepAlive"] is True
            elif label == diag.POWER_EXTENDED and env.get("POWERLOG_TRIAL") == "1":
                assert job["KeepAlive"] == originals[label]["KeepAlive"]
            else:
                assert "KeepAlive" not in job
            if label in diag.POWER_NOTIFY:
                source_events = originals[label]["LaunchEvents"]
                expected = {"com.apple.xpc.activity": source_events["com.apple.xpc.activity"]}
                if env.get("POWERLOG_TRIAL") == "1":
                    expected[diag.NOTIFY] = {n: source_events[diag.NOTIFY][n] for n in diag.POWER_NOTIFY[label]}
                assert job["LaunchEvents"] == expected
            if label in diag.SCREEN_EVENTS:
                topic, _ = diag.SCREEN_EVENTS[label]
                retained = job.get("LaunchEvents", {}).get(topic)
                expected = originals[label]["LaunchEvents"][topic] if env.get("SCREEN_TIME_EVENTS") == "1" else None
                assert retained == expected
            if label in diag.SCREEN_NOTIFY:
                notifications = job.get("LaunchEvents", {}).get(diag.NOTIFY, {})
                names = diag.SCREEN_NOTIFY[label] if env.get("SCREEN_TIME_EVENTS") == "1" else ()
                assert notifications == {n: originals[label]["LaunchEvents"][diag.NOTIFY][n] for n in names}
            if label in diag.SCREEN_DIST:
                subscriptions = job.get("LaunchEvents", {}).get(diag.DISTRIBUTED, {})
                keys = diag.SCREEN_DIST[label] if env.get("SCREEN_TIME_EVENTS") == "1" else ()
                assert subscriptions == {n: originals[label]["LaunchEvents"][diag.DISTRIBUTED][n] for n in keys}
        return package.SERVICE_TRIALS, cache, bodies

    baseline = build("base", {})
    assert baseline == build("disabled", {"POWERLOG_TRIAL": "0", "SCREEN_TIME_EVENTS": "0"})
    trial = {"POWERLOG_TRIAL": "1"}
    flags, cache, bodies = build("power", trial)
    power = "/LaunchDaemons/" + diag.POWER_JOB + ".plist"
    assert {p for p, b in bodies.items() if b != baseline[2].get(p)} == {
        "/LaunchDaemons/" + label + ".plist"
        for label in (diag.POWER_JOB, diag.POWER_EXTENDED, *diag.POWER_NOTIFY)}
    screen = build("screen", {"SCREEN_TIME_EVENTS": "1"})
    assert len(screen[2]) == len(baseline[2])
    assert sum(b != baseline[2][p] for p, b in screen[2].items()) == 4
    rejected(lambda: build("no-rest", dict(trial, REST="0")), "requires REST")
    rejected(lambda: build("invalid-rest", {"REST": "yes"}), "REST expects 0 or 1")
    rejected(lambda: build("invalid", {"POWERLOG_TRIAL": "yes"}), "expects 0 or 1")
    duplicate_mobileasset_endpoint = {
        "/System/Library/LaunchDaemons/com.example.other.plist": {
            "Label": "com.example.other",
            "MachServices": {diag.MOBILEASSET_ENDPOINT: True},
        },
    }
    rejected(lambda: build("mobileasset-duplicate", {"SCREEN_TIME_EVENTS": "1"},
                       duplicate_mobileasset_endpoint),
             "com.apple.mobileassetd: missing or disabled")
    stale_spaceattribution = {
        "/System/Library/LaunchDaemons/com.apple.spaceattributiond.plist": {
            "Label": diag.SPACEATTRIBUTION_JOB,
            "ProgramArguments": ["/usr/libexec/spaceattributiond"],
            "MachServices": {diag.SPACEATTRIBUTION_ENDPOINT: True},
            "_LimitLoadToDeviceTree": {"filesystems": "e-apfs"},
        },
    }
    rejected(lambda: build("spaceattribution-stale", {"SCREEN_TIME_EVENTS": "1"},
                       stale_spaceattribution),
             "stale _LimitLoadToDeviceTree restriction")
    shared = {"other": {"Label": "other", "MachServices": {diag.POWER_ENDPOINTS[1]: True}}}
    rejected(lambda: build("conflict", trial, shared), "missing or disabled")
    rejected(lambda: diag.verify_service_trials(screen[0], baseline[1], baseline[2].__getitem__), "declarations")
    rejected(lambda: diag.verify_service_trials(baseline[0], screen[1], screen[2].__getitem__), "stale Screen Time")
    rejected(lambda: diag.verify_service_trials(baseline[0], cache, bodies.__getitem__), "stale PowerLog")
    all_on = build("all-on", dict(trial, SCREEN_TIME_EVENTS="1", USB_DEVICE_EVENTS="1"))
    assert len(all_on[2]) == len(baseline[2]) + 1
    assert not any(label not in LABELS + [LOCAL] for label in
                   [job["Label"] for job in all_on[1]["LaunchDaemons"].values()])

    def check_damage(label, corrupt, reason, profile=screen):
        enabled, altered, data = deepcopy(profile)
        path = "/LaunchDaemons/" + label + ".plist"
        job = altered["LaunchDaemons"]["/System/Library" + path]
        corrupt(job)
        data[path] = plistlib.dumps(job)
        rejected(lambda: diag.verify_service_trials(enabled, altered, data.__getitem__), reason)

    check_damage(diag.USAGE_AGENT, lambda j: j["LaunchEvents"][diag.NOTIFY].pop(diag.USAGE_NOTIFICATIONS[1]),
                 "missing activity notifications")
    check_damage(diag.USAGE_AGENT, lambda j: j["LaunchEvents"][diag.NOTIFY].update(other={}),
                 "activity notifications")
    check_damage("com.apple.ScreenTimeAgent",
                 lambda j: next(iter(j["LaunchEvents"][diag.MIGRATION].values())).pop("RequiresBuddyComplete"),
                 "migration criteria")
    check_damage("com.apple.dmd",
                 lambda j: next(iter(j["LaunchEvents"][diag.SETTINGS].values())).pop("SettingsGroups"),
                 "settings group")
    check_damage(SETTINGS_AGENT, lambda j: j["MachServices"].pop(diag.SCREEN_ENDPOINTS[SETTINGS_AGENT]),
                 "missing or conflicting")
    check_damage("com.apple.ScreenTimeAgent", lambda j: j["LaunchEvents"][diag.NOTIFY].pop(diag.FIRST_UNLOCK),
                 "activity notifications")
    check_damage("com.apple.dmd", lambda j: j["LaunchEvents"][diag.DISTRIBUTED].clear(),
                 "distributed notifications")
    check_damage(diag.USAGE_AGENT, lambda j: j["LaunchEvents"][diag.DISTRIBUTED].update(unrelated={}),
                 "distributed notifications")
    check_damage("com.apple.storagedatad", lambda j: j.update(Disabled=True), "missing or disabled", all_on)
    check_damage("com.apple.storagedatad", lambda j: j.update(UserName="root"), "detail provider", all_on)
    check_damage("com.apple.storagekitd", lambda j: j["MachServices"].pop("com.apple.storagekitd.dm"),
                 "missing or conflicting", all_on)
    check_damage("com.apple.cache_delete", lambda j: j.update(ProgramArguments=["/unexpected"]),
                 "detail provider", all_on)
    check_damage(diag.POWER_EXTENDED, lambda j: j.update(RunAtLoad=True), "startup trigger", all_on)
    for policy in (True, {"PathState": {diag.POWER_MARKER: False}}, {"PathState": {diag.POWER_MARKER: 1}},
                   {"PathState": {"/another": True}}, {"PathState": {diag.POWER_MARKER: True, "/extra": True}},
                   {"PathState": {diag.POWER_MARKER: True}, "SuccessfulExit": False}):
        check_damage(diag.POWER_EXTENDED, lambda j: j.update(KeepAlive=policy), "PowerLog path", all_on)
    check_damage(diag.POWER_EXTENDED, lambda j: j.pop("KeepAlive"), "PowerLog path", all_on)
    check_damage(diag.POWER_JOB, lambda j: j.update(LaunchEvents={"other": {}}), "PowerLog events", all_on)
    check_damage(diag.POWER_JOB, lambda j: j.pop("RunAtLoad"), "PowerLog RunAtLoad", all_on)
    for label, (_, _, _, endpoints) in diag.POWER_PROVIDERS.items():
        check_damage(label, lambda j: j.update(Program="/unexpected"), "power service program", all_on)
        check_damage(label, lambda j: j.update(ProgramArguments=["/unexpected"]), "power service program", all_on)
        check_damage(label, lambda j: j.update(UserName="unexpected"), "power service program", all_on)
        check_damage(label, lambda j: j["MachServices"].update({endpoints[0]: False}), "missing or conflicting", all_on)
    for label, names in diag.POWER_NOTIFY.items():
        for name in names:
            check_damage(label, lambda j: j["LaunchEvents"][diag.NOTIFY].pop(name), "battery notifications", all_on)
        check_damage(label, lambda j: j["LaunchEvents"][diag.NOTIFY].update(other={}), "battery notifications", all_on)
        check_damage(label, lambda j: j["LaunchEvents"][diag.NOTIFY][name].update(Notification="unexpected"),
                     "battery notifications", all_on)
        check_damage(label, lambda j: j.update(KeepAlive=True), "startup trigger", all_on)
    stale = deepcopy(baseline[1])
    path = "/System/Library/LaunchDaemons/"
    for label in (diag.POWER_EXTENDED, *diag.POWER_NOTIFY):
        base_job = stale["LaunchDaemons"][path + label + ".plist"]
        replaced = cache["LaunchDaemons"][path + label + ".plist"]
        stale["LaunchDaemons"][path + label + ".plist"] = replaced
        rejected(lambda: diag.verify_service_trials(baseline[0], stale, baseline[2].__getitem__), "stale PowerLog")
        stale["LaunchDaemons"][path + label + ".plist"] = base_job
    for argv in ([], "/usr/libexec/mobileassetd", ["/unexpected"],
                 ["/System/Library/PrivateFrameworks/MobileAsset.framework/Support/mobileassetd"],
                 ["/usr/libexec/mobileassetd", "--unexpected"]):
        check_damage(diag.MOBILEASSET_JOB, lambda j: j.update(ProgramArguments=argv),
                     "unexpected command line", all_on)
    check_damage(diag.MOBILEASSET_JOB, lambda j: j.pop("ProgramArguments"),
                 "unexpected command line", all_on)
    for program in ("/unexpected", "/usr/libexec/mobileassetd"):
        check_damage(diag.MOBILEASSET_JOB, lambda j: j.update(Program=program),
                     "unexpected command line", all_on)
    check_damage(diag.MOBILEASSET_JOB, lambda j: j["MachServices"].pop("com.apple.mobileassetd"),
                 "missing or conflicting", all_on)
    check_damage(diag.MOBILEASSET_JOB, lambda j: j["MachServices"].clear(),
                 "no Mach services", all_on)
    check_damage(diag.SPACEATTRIBUTION_JOB,
                 lambda j: j.update(_LimitLoadToDeviceTree={"filesystems": "e-apfs"}),
                 "stale _LimitLoadToDeviceTree restriction", all_on)
    bad = deepcopy(cache)
    job = bad["LaunchDaemons"]["/System/Library" + power]
    job["KeepAlive"] = True
    power_path = "/LaunchDaemons/" + diag.POWER_JOB + ".plist"
    rejected(lambda: diag.verify_service_trials(flags, bad, bodies.__getitem__), "disagree")
    bad_bodies = dict(bodies)
    bad_bodies[power_path] = plistlib.dumps(job)
    rejected(lambda: diag.verify_service_trials(flags, bad, bad_bodies.__getitem__), "startup trigger")
    del job["KeepAlive"]
    del job["MachServices"][diag.POWER_ENDPOINTS[0]]
    bad_bodies[power_path] = plistlib.dumps(job)
    rejected(lambda: diag.verify_service_trials(flags, bad, bad_bodies.__getitem__), "missing or conflicting")
    usb, ucache, ubodies = build("usb", {"USB_DEVICE_EVENTS": "1"})
    assert {key for key, data in ubodies.items() if data != baseline[2][key]} == {
        "/LaunchDaemons/" + label + ".plist" for label in (CONFIG, LOCAL)}
    rejected(lambda: diag.verify_service_trials(usb, baseline[1], baseline[2].__getitem__), "rebuild userland")
    rejected(lambda: diag.verify_service_trials(baseline[0], ucache, ubodies.__getitem__), "stale USB")
    path = "/LaunchDaemons/" + LOCAL + ".plist"
    local = ucache["LaunchDaemons"]["/System/Library" + path]
    del local["Sockets"]["MyIPv6Socket"]["SockNodeName"]
    ubodies[path] = plistlib.dumps(local)
    rejected(lambda: diag.verify_service_trials(usb, ucache, ubodies.__getitem__), "loopback")
    print("PASS: baseline, explicit off, isolated and combined PowerLog, Screen Time and USB trials; "
          "mobileassetd and spaceattributiond final-image checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ios-rootfs", type=Path, help="test with original 23G90 launchd plists")
    with tempfile.TemporaryDirectory(prefix="package-services-") as temp:
        exercise(Path(temp), parser.parse_args().ios_rootfs)
