"""Optional device log probes and on-demand service trials."""
from dataclasses import dataclass
import json
import plistlib


@dataclass
class LogProbe:
    name: str
    source: str
    processes: list[str]
    flags: list[str]
    includes: tuple[str, ...] = ()

    @property
    def filename(self):
        return f"libannibale-{self.name}.dylib"


def enabled_probes(env):
    probes = []
    for name in ("xpcwatch", "oslog", "bbtrace", "sgtrace", "cstrace"):
        processes = env.get(name.upper(), "").split()
        if not processes:
            continue
        flags = ["-Os", "-Wall", "-Wextra", "-Werror"]
        if name in ("bbtrace", "cstrace"):
            flags.extend(["-framework", "CoreFoundation", "-framework", "IOKit"])
        if name == "oslog":
            if env.get("OSLOG_MASK_PRIVATE") == "1":
                flags.append("-DOSLOG_MASK_PRIVATE")
            if env.get("OSLOG_DEBUG") == "1":
                flags.append("-DOSLOG_LEVEL=OS_LOG_TYPE_DEBUG")
            if env.get("OSLOG_LINES"):
                flags.append(f"-DOSLOG_LINES={int(env['OSLOG_LINES'])}")
            if env.get("OSLOG_MATCH"):
                flags.append("-DOSLOG_MATCH=" + json.dumps(env["OSLOG_MATCH"]))
        source = "oslogwatch" if name == "oslog" else name
        includes = ("userland/src/inject/cstrace_g35e.inc",) if name == "cstrace" else ()
        probes.append(LogProbe(name, f"userland/src/inject/{source}.c", processes, flags, includes))
    return probes


def extension_environment(env):
    settings = {}
    for item in env.get("EXT_ENV", "").split():
        name, _, value = item.partition(":")
        if not name or "/" in name or name in (".", "..") or "=" not in value or value.startswith("="):
            raise SystemExit(f"EXT_ENV item {item!r} is not NAME:KEY=VALUE")
        settings.setdefault(name, []).append(value)
    return settings


POWER_JOB = "com.apple.PerfPowerServices"
POWER_ENDPOINTS = ("com.apple.powerlog-GRRRR-Lite", "com.apple.powerlog.plxpclogger.xpc",
                   "com.apple.powerlog_mover")
MIGRATION = "com.apple.bg.system.task"
SETTINGS = "com.apple.ManagedSettings.effective-settings.changed"
# Validate the actual cache, not just the request. In particular an older userland checkout
# silently drops these events; don't let its output be mistaken for the experimental image.
SCREEN_EVENTS = {
    "com.apple.ScreenTimeAgent": (MIGRATION, ("com.apple.screentime.task.shadow-migration",)),
    "com.apple.ManagedSettingsAgent": (MIGRATION, ("com.apple.ManagedSettingsAgent.PostInstall-Migration",
                                                  "com.apple.ManagedSettingsAgent.system.PostInstall-Migration")),
    "com.apple.UsageTrackingAgent": (SETTINGS, ("com.apple.UsageTrackingAgent.effective-settings.changed",)),
    "com.apple.dmd": (SETTINGS, ("com.apple.dmd.effective-settings",)),
}


NOTIFY = "com.apple.notifyd.matching"
USAGE_AGENT = "com.apple.UsageTrackingAgent"
USAGE_NOTIFICATIONS = ("SignificantTimeChangeNotification",
                       USAGE_AGENT + ".registration.application",
                       USAGE_AGENT + ".registration.now-playing",
                       USAGE_AGENT + ".registration.video",
                       USAGE_AGENT + ".registration.web-domain")
# 23G90 subscriptions. The bundle must carry the native declaration, never
# manufacture a launch notification, fake a first unlock, or force a daemon up.
DISTRIBUTED = "com.apple.distnoted.matching"
FIRST_UNLOCK = "com.apple.mobile.keybagd.first_unlock"
SCREEN_NOTIFY = {
    USAGE_AGENT: USAGE_NOTIFICATIONS,
    "com.apple.ScreenTimeAgent": (FIRST_UNLOCK,),
    "com.apple.dmd": (FIRST_UNLOCK, "SignificantTimeChangeNotification", "com.apple.dmd.budget.didChange"),
}
SCREEN_DIST = {
    USAGE_AGENT: {USAGE_AGENT + ".distributed-notification.duet-sync-coordinator-did-idle":
                  {"Name": "_DKSync2CoordinatorDidIdleNotification"}},
    "com.apple.dmd": {name: {"Name": name} for name in
                      ("com.apple.LaunchServices.applicationRegistered",
                       "com.apple.framework.ctcategories.categoriesdidchange")},
}
# Providers already present in the stock input. Settings displays volume
# totals separately from per-app sizes. Do not infer one from the other.
DETAIL_PROVIDERS = {
    "com.apple.PerfPowerServicesExtended": ("/usr/libexec/PerfPowerServicesExtended", None,
                                           ("com.apple.powerlog-GRRRR-FULL", "com.apple.powerlogd.XPCService.xpc")),
    "com.apple.storagedatad": ("/usr/libexec/storagedatad", "mobile", ("com.apple.storagedatad",)),
    "com.apple.storagekitd": ("/usr/libexec/storagekitd", None, ("com.apple.storagekitd", "com.apple.storagekitd.dm")),
    "com.apple.cache_delete": ("/System/Library/PrivateFrameworks/CacheDelete.framework/deleted", "mobile",
                               ("com.apple.cache_delete", "com.apple.cache_delete.private",
                                "com.apple.cache_delete.public")),
}
SCREEN_ENDPOINTS = {
    "com.apple.ScreenTimeAgent": "com.apple.ScreenTimeAgent.settings",
    "com.apple.ManagedSettingsAgent": "com.apple.ManagedSettingsAgent",
    USAGE_AGENT: USAGE_AGENT + ".data-access",
    "com.apple.dmd": "com.apple.dmd.policy",
    "com.apple.ScreenTimeSettingsAgent": "com.apple.ScreenTimeSettingsAgent.private",
}
MOBILEASSET_JOB = "com.apple.mobileassetd"
MOBILEASSET_PROGRAM = "/System/Library/PrivateFrameworks/MobileAsset.framework/Support/mobileassetd"
MOBILEASSET_ENDPOINT = "com.apple.mobileassetd"
SPACEATTRIBUTION_JOB = "com.apple.spaceattributiond"
SPACEATTRIBUTION_ENDPOINT = "com.apple.spaceattributiond"


def rest_enabled(env):
    value = env.get("REST", "1")
    if value not in ("0", "1"):
        raise ValueError("REST expects 0 or 1")
    return value == "1"


def service_trials(env, rest):
    result = {}
    for key in ("POWERLOG_TRIAL", "SCREEN_TIME_EVENTS", "USB_DEVICE_EVENTS"):
        value = env.get(key, "0")
        if value not in ("0", "1"):
            raise ValueError(f"{key} expects 0 or 1")
        if value == "1" and not rest:
            raise ValueError(f"{key}=1 requires REST=1")
        result[key.lower()] = value == "1"
    return result


def verify_service_trials(trials, cache, read_body):
    """Check both staged plists and final APFS readback. Never synthesize absent services."""
    jobs = cache["LaunchDaemons"]

    def read_job(label):
        path = "/LaunchDaemons/" + label + ".plist"
        job = jobs.get("/System/Library" + path)
        if not job or job.get("Label") != label or job.get("Disabled"):
            raise ValueError(f"{label}: missing or disabled in launchd cache")
        try:
            body = read_body(path)
        except (KeyError, OSError) as exc:
            raise ValueError(f"{label}: missing plist on disk") from exc
        try:
            staged = plistlib.loads(body)
        except (plistlib.InvalidFileException, TypeError, ValueError) as exc:
            raise ValueError(f"{label}: invalid plist on disk") from exc
        if staged != job:
            raise ValueError(f"{label}: plist and launchd cache disagree")
        return job

    def check_job(label):
        job = read_job(label)
        if not job.get("MachServices"):
            raise ValueError(f"{label}: no Mach services")
        if {"RunAtLoad", "KeepAlive", "StartInterval", "StartCalendarInterval",
            "StartOnMount", "QueueDirectories", "WatchPaths"} & job.keys():
            raise ValueError(f"{label}: unexpected startup trigger")
        return job

    def check_endpoint(job, endpoint):
        label = job["Label"]
        owners = [j["Label"] for j in jobs.values() if endpoint in j.get("MachServices", {})]
        if owners != [label] or job["MachServices"].get(endpoint) is not True:
            raise ValueError(f"{label}: missing or conflicting endpoint: {endpoint}")

    if trials["screen_time_events"]:
        mobileasset = check_job(MOBILEASSET_JOB)
        arguments = mobileasset.get("ProgramArguments")
        if (not isinstance(arguments, list) or not arguments or arguments[0] != MOBILEASSET_PROGRAM
                or mobileasset.get("Program") not in (None, MOBILEASSET_PROGRAM)):
            raise ValueError(f"{MOBILEASSET_JOB}: unexpected command line")
        check_endpoint(mobileasset, MOBILEASSET_ENDPOINT)

        space = check_job(SPACEATTRIBUTION_JOB)
        check_endpoint(space, SPACEATTRIBUTION_ENDPOINT)
        if "_LimitLoadToDeviceTree" in space:
            raise ValueError(f"{SPACEATTRIBUTION_JOB}: stale _LimitLoadToDeviceTree restriction")

    if trials["powerlog_trial"]:
        job = check_job(POWER_JOB)
        if job.get("LaunchEvents"):
            raise ValueError(f"{POWER_JOB}: expected Mach lookup only")
        for endpoint in POWER_ENDPOINTS:
            check_endpoint(job, endpoint)
    elif any(job.get("Label") == POWER_JOB for job in jobs.values()):
        raise ValueError("stale PowerLog trial: rebuild the base without PerfPowerServices")

    if trials["powerlog_trial"] and trials["screen_time_events"]:
        for label, (program, user, endpoints) in DETAIL_PROVIDERS.items():
            provider = check_job(label)
            if (provider.get("Program", program) != program or provider.get("ProgramArguments") != [program]
                    or provider.get("UserName") != user):
                raise ValueError(f"{label}: invalid detail provider program or user")
            for name in endpoints:
                check_endpoint(provider, name)

    if trials["screen_time_events"]:
        for label, endpoint in SCREEN_ENDPOINTS.items():
            job = check_job(label)
            check_endpoint(job, endpoint)
            if label not in SCREEN_EVENTS:
                continue
            topic, names = SCREEN_EVENTS[label]
            events = job.get("LaunchEvents", {})
            retained = events.get(topic, {})
            if not isinstance(retained, dict) or set(retained) != set(names):
                raise ValueError(f"{label}: unexpected or missing {topic} declarations")
            for name, criteria in retained.items():
                if not isinstance(criteria, dict):
                    raise ValueError(f"{label}: invalid declaration for {name}")
                if topic == MIGRATION:
                    if criteria.get("PostInstall") is not True or criteria.get("RequiresBuddyComplete") is not True:
                        raise ValueError(f"{label}: missing migration criteria for {name}")
                else:
                    group = "deviceActivity" if label == USAGE_AGENT else "screenTime"
                    groups = criteria.get("SettingsGroups")
                    if not isinstance(groups, list) or group not in groups:
                        raise ValueError(f"{label}: missing settings group for {name}")
            if events.get(NOTIFY, {}) != {
                    name: {"Notification": name} for name in SCREEN_NOTIFY.get(label, ())}:
                raise ValueError(f"{label}: unexpected or missing activity notifications")
            if events.get(DISTRIBUTED, {}) != SCREEN_DIST.get(label, {}):
                raise ValueError(f"{label}: unexpected or missing distributed notifications")
    else:
        for job in jobs.values():
            label = job.get("Label")
            if label in SCREEN_EVENTS:
                topic, names = SCREEN_EVENTS[label]
                events = job.get("LaunchEvents", {})
                if (set(names).intersection(events.get(topic, {})) or
                        set(SCREEN_NOTIFY.get(label, ())).intersection(events.get(NOTIFY, {})) or
                        set(SCREEN_DIST.get(label, {})).intersection(events.get(DISTRIBUTED, {}))):
                    raise ValueError("stale Screen Time trial: rebuild the base with SCREEN_TIME_EVENTS=0")

    # This job comes from the earlier userland/build.sh stage. Refuse a stale staging
    # directory in either direction, including when a diagnostic build is turned off.
    local_label = "com.apple.mobile.lockdown"
    host_topic = "com.apple.iokit.matching"
    host_event = "com.apple.lockdown.USBHost"
    if trials["usb_device_events"]:
        local = read_job(local_label)
        events = local.get("LaunchEvents", {})
        match = events.get(host_topic, {}).get(host_event, {})
        if (set(events) != {host_topic} or set(events[host_topic]) != {host_event}
                or match.get("IOProviderClass") != "IOResources"
                or match.get("IOMatchLaunchStream") is not True or match.get("IOMatchAll") is not True
                or match.get("IOPropertyMatch") != {"AppleUSBCableType": "USBHost"}
                or {"RunAtLoad", "RemoteServices", "KeepAlive"} & local.keys()):
            raise ValueError("USB device trial: rebuild userland with USB_DEVICE_EVENTS=1")
        sockets = local.get("Sockets", {})
        if (set(sockets) != {"MyUnixSocket", "MyIPv4Socket", "MyIPv6Socket"}
                or sockets["MyUnixSocket"].get("SockPathName") != "/var/run/lockdown.sock"):
            raise ValueError("USB device trial: unexpected local socket set")
        for family, address in (("IPv4", "127.0.0.1"), ("IPv6", "::1")):
            sock = sockets["My" + family + "Socket"]
            if (sock.get("SockFamily"), sock.get("SockNodeName"), sock.get("SockServiceName")) != (
                    family, address, "62078"):
                raise ValueError("USB device trial: expected inherited loopback sockets")
        config = read_job("com.apple.configd")
        if (config.get("KeepAlive") is not True or
                config.get("MachServices", {}).get("com.apple.SystemConfiguration.USBDeviceConfig") is not True):
            raise ValueError("USB device trial: missing native configd USB service")
    elif any(host_event in job.get("LaunchEvents", {}).get(host_topic, {})
             for job in jobs.values() if job.get("Label") == local_label):
        raise ValueError("stale USB device trial: rebuild userland with USB_DEVICE_EVENTS=0")
