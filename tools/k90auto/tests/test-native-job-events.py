#!/usr/bin/env python3
"""Check local 23G90 launch events without running daemons or contacting an account."""
import argparse
from copy import deepcopy
from pathlib import Path
import os
import plistlib
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/k90auto"))
import package_diagnostics as diag  # noqa: E402

JOBS = ROOT / "hackios-xnu-userland/userland/mkjobs.py"
TOPIC = "com.apple.notifyd.matching"
CLOCK = "com.apple.systemconfiguration"
ACTIVITY = "com.apple.xpc.activity"
START = "com.apple.bluetooth.daemonStarted"
LABELS = {
    "akd": ("/System/Library/PrivateFrameworks/AuthKit.framework/akd", "com.apple.ak.auth.xpc"),
    "accountsd": ("/System/Library/Frameworks/Accounts.framework/accountsd", "com.apple.accountsd.accountmanager"),
    "amsaccountsd": ("/System/Library/PrivateFrameworks/AppleMediaServices.framework/amsaccountsd",
                     "com.apple.xpc.amsaccountsd"),
    "appleaccountd": ("/usr/libexec/appleaccountd", "com.apple.aa.accountService.xpc"),
    "trustd": ("/usr/libexec/trustd", "com.apple.trustd"),
    "nsurlsessiond": ("/usr/libexec/nsurlsessiond", "com.apple.nsurlsessiond"),
    "timed": ("/usr/libexec/timed", "com.apple.timed.xpc"),
    "cloudpaird": ("/usr/libexec/audioaccessoryd", "com.apple.AudioAccessoryServices"),
    "bluetoothuserd": ("/usr/libexec/bluetoothuserd", "com.apple.bluetoothuser.xpc"),
}
BT = ("bluetoothuserd", "cloudpaird")
TARGETS = {
    "akd": ["com.apple.springboard.lockstate", "com.apple.mobile.keybagd.lock_status"],
    "appleaccountd": ["com.apple.mobile.keybagd.first_unlock"],
    "amsaccountsd": ["com.apple.AppleMediaServices.accountCachedData.dataUpdated",
                     "com.apple.AppleMediaServices.activeicloudaccountchanged"],
    "cloudpaird": [START], "bluetoothuserd": [START],
}
TIME = {"airplane mode changed": {"Identifier": "com.apple.radios.plist", "KeyPath": "AirplaneMode", "Value": False}}


def simulated(name):
    program, service = LABELS[name]
    job = dict(Label="com.apple." + name, MachServices={service: True}, KeepAlive=True, StartInterval=3600,
               UserName={"timed": "_timed", "trustd": "_trustd"}.get(name, "mobile"))
    if name in (*BT, "nsurlsessiond"):
        job["Program"] = program
    if name != "nsurlsessiond":
        job["ProgramArguments"] = [program]
    if name in TARGETS:
        job["LaunchEvents"] = {TOPIC: {k: {"Notification": k} for k in TARGETS[name] + ["irrelevant"]},
                               "com.apple.bluetooth.discovery": {"unused": {}}, "com.apple.alarm": True}
    if name in ("akd", "appleaccountd"):
        job["LaunchEvents"][ACTIVITY] = {"example": {"Interval": 7200}}
    if name == "timed":
        job["LaunchEvents"] = {CLOCK: dict(deepcopy(TIME), unrelated={})}
    return job


def declarations(source):
    result = {}
    for name in LABELS:
        if source is None:
            result[name] = simulated(name)
        else:
            p = source / ("com.apple." + name + ".plist")
            assert p.is_file() and p.stat().st_size < 65536
            result[name] = plistlib.loads(p.read_bytes())
    return result


def run(originals, accounts, bluetooth, script):
    flags = {"ACCOUNT_EVENTS": str(int(accounts)), "ALLOW": "bluetooth" if bluetooth else ""}
    with tempfile.TemporaryDirectory() as t:
        folder = Path(t)
        src = folder / "ios"
        dest = folder / "dest"
        jobs = src / "System/Library/LaunchDaemons"
        jobs.mkdir(parents=True)
        for name, job in originals.items():
            (jobs / ("com.apple." + name + ".plist")).write_bytes(plistlib.dumps(job))
            exe = src / Path(LABELS[name][0]).relative_to("/")
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.touch()
        env = {key: os.environ[key] for key in ("PATH", "SystemRoot", "TMP", "TEMP") if key in os.environ}
        subprocess.run([sys.executable, "-B", str(script), "--rest", str(src), str(dest)],
                       env={**env, **flags}, check=True, stdout=subprocess.DEVNULL, timeout=30)
        bodies = {"/LaunchDaemons/" + p.name: p.read_bytes() for p in dest.glob("*.plist")}
    cache = {"LaunchDaemons": {"/System/Library" + k: plistlib.loads(v) for k, v in bodies.items()}}
    trials = diag.service_trials(flags, True)
    trials["bt_start_events"] = bluetooth
    return trials, cache, bodies


def job(cache, name):
    return cache["LaunchDaemons"]["/System/Library/LaunchDaemons/com.apple." + name + ".plist"]


def verify(profile):
    flags, cache, bodies = profile
    diag.verify_service_trials(flags, cache, bodies.__getitem__)


def reject(f, message):
    try:
        f()
    except ValueError as ex:
        assert message in str(ex), str(ex)
        return
    raise AssertionError("accepted " + message)


def damaged(profile, name, edit, reason, change_disk=True):
    flags, cache, bodies = deepcopy(profile)
    d = job(cache, name)
    edit(d)
    if change_disk:
        bodies["/LaunchDaemons/com.apple." + name + ".plist"] = plistlib.dumps(d)
    reject(lambda: verify((flags, cache, bodies)), reason)


def exercise(source):
    originals = declarations(source)
    profiles = {}
    for accounts in (False, True):
        for bt in (False, True):
            current = run(originals, accounts, bt, JOBS)
            flags, cache, bodies = current
            for name in LABELS:
                if not bt and name == "bluetoothuserd":
                    assert "/LaunchDaemons/com.apple.bluetoothuserd.plist" not in bodies
                    continue
                item = job(cache, name)
                assert item["MachServices"] == originals[name]["MachServices"]
                events = item.get("LaunchEvents", {})
                expected = {}
                src_events = originals[name].get("LaunchEvents", {})
                if src_events.get(ACTIVITY):
                    expected[ACTIVITY] = src_events[ACTIVITY]
                if name in TARGETS and (bt if name in BT else accounts):
                    expected[TOPIC] = {n: {"Notification": n} for n in TARGETS[name]}
                if name == "timed" and accounts:
                    expected[CLOCK] = TIME
                assert expected == events, (name, list(expected), list(events))
                if name != "timed":
                    assert not {"RunAtLoad", "KeepAlive", "StartInterval"} & item.keys()
            verify(current)
            profiles[accounts, bt] = current
    baseline, both = profiles[False, False], profiles[True, True]
    reject(lambda: diag.service_trials({"ACCOUNT_EVENTS": "yes"}, True), "expects 0 or 1")
    reject(lambda: diag.service_trials({"ACCOUNT_EVENTS": "1"}, False), "requires REST")
    reject(lambda: verify((baseline[0], *profiles[True, False][1:])), "stale account")
    reject(lambda: verify((baseline[0], *profiles[False, True][1:])), "stale Bluetooth")
    for name in TARGETS:
        damaged(both, name, lambda d: d["LaunchEvents"].pop(TOPIC), "native notifications")
        damaged(both, name, lambda d: d["LaunchEvents"][TOPIC].update(extra={}), "native notifications")
    damaged(both, "timed", lambda d: d["LaunchEvents"][CLOCK]["airplane mode changed"].update(Value=0),
            "clock events")
    damaged(both, "timed", lambda d: d.update(StartInterval=1), "clock startup")
    damaged(both, "akd", lambda d: d.update(Program="/unexpected"), "native service executable")
    damaged(both, "appleaccountd", lambda d: d.update(UserName="other"), "native service executable")
    damaged(both, "trustd", lambda d: d.update(Disabled=True), "missing or disabled")
    damaged(both, "accountsd", lambda d: d["MachServices"].update({"com.apple.ak.auth.xpc": True}), "conflicting")
    damaged(both, "nsurlsessiond", lambda d: d["MachServices"].clear(), "no Mach services")
    damaged(both, "akd", lambda d: d.update(KeepAlive=True), "startup trigger")
    damaged(both, "appleaccountd", lambda d: d.pop("LaunchEvents"), "disagree", False)
    # Missing and malformed source declarations must not be synthesized by the generator.
    changed = deepcopy(originals)
    changed["akd"]["LaunchEvents"][TOPIC][TARGETS["akd"][0]].update(extra=True)
    changed["timed"]["LaunchEvents"][CLOCK]["airplane mode changed"]["Value"] = 0
    del changed["appleaccountd"]["LaunchEvents"][TOPIC]
    _, out, _ = run(changed, True, True, JOBS)
    assert TARGETS["akd"][0] not in job(out, "akd")["LaunchEvents"][TOPIC]
    assert CLOCK not in job(out, "timed").get("LaunchEvents", {})
    assert TOPIC not in job(out, "appleaccountd").get("LaunchEvents", {})
    print("PASS: native account/clock/Bluetooth events, 4 profiles, damaged jobs and stale caches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ios-rootfs", type=Path, help="optional system image containing stock launchd declarations")
    root = parser.parse_args().ios_rootfs
    exercise(root / "System/Library/LaunchDaemons" if root else None)

