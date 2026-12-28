#!/usr/bin/env python3
"""Copy one file off the iOS a round is running.

usage: tools/k90auto/fetch.py ROUND_DIR DEVICE_PATH OUT     (ROUND_DIR "-": the running iOS, no round)

When nothing else talks to the device (a round left running-held, or "-"), annsh "outbox PATH" copies
the file into one physical piece of kernel memory, whose address the kernel logs ("outbox: N bytes for
the host at 0x..."); "oem stage ADDRESS LENGTH" and "get_staged" read it at USB speed (71 KB in
0.07 s on 2026-11-15, against about 10 KB/s for "cat"). While run-auto.py still runs the round, or
when the outbox fails, the file comes through "cat" instead: each "cat PATH OFFSET" answers as many
48-byte lines as fit in one command's output and says where the next one starts ("cat end SIZE next
AT"); this asks again from there until the whole file is read. OUT is written only after all offset,
Base64, footer and size checks pass. A failed read preserves its verified prefix in OUT.partial.
Both routes use a private staging directory beside OUT; cat keeps only one response in RAM.
DEVICE_PATH must be a single word without whitespace; OUT may include spaces.
Exit status: 0 for a complete file, 1 for a failed read.
"""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
try:
    import usbmux  # noqa: E402
except ImportError:
    usbmux = None  # noqa: E402

MAX_RETRIES = 3   # re-reads of one chunk after a dropped console line or a missing footer


def fastboot(*args, timeout=60):
    return subprocess.run(["fastboot", "-s", "xnuloader", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def direct_round(round_dir):
    """Unowned or malformed round records do not permit direct reads."""
    if round_dir == "-":
        return True
    try:
        record = json.loads((Path(round_dir) / "run/reboot.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(record, dict) and record.get("left") == "running-held"


def via_usbmux(round_dir, path, out):
    """Fetch PATH directly over K90M usbmux PULL when in direct mode and usbmux is active."""
    if usbmux is None or not direct_round(round_dir):
        return None
    try:
        transport, dev = usbmux.select_direct_transport()
    except usbmux.UsbmuxError as exc:
        print(f"fetch: {exc}", file=sys.stderr)
        return 1
    if transport != "usbmux" or dev is None:
        return None
    try:
        size = usbmux.K90SideChannelClient(device=dev).pull_file(path, out)
        if type(size) is not int or size < 0 or not out.is_file() or out.stat().st_size != size:
            raise OSError("missing file or incorrect length")
    except Exception as exc:
        print(f"fetch: usbmux pull failed for {path}: {exc}", file=sys.stderr)
        return 1
    return 0


def rsh(round_dir, *words):
    # Keep both ends of the child process pipes on UTF-8 even on legacy Windows code pages.
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(HERE / "rsh.py"), round_dir, *words],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def transferred(*args):
    result = fastboot(*args)
    return result.returncode == 0 and "FAILED" not in result.stdout + result.stderr


def via_outbox(round_dir, path, out, staging):
    """The file through kern.annibale.outbox, or None when that way does not work here."""
    if not direct_round(round_dir):
        return None   # run-auto.py owns the USB channel and stages its own logs in between
    result = rsh(round_dir, "outbox", path)
    m = re.search(rf"^outbox {re.escape(path)}: (\d+) of \1 bytes$", result.stdout, re.M)
    if result.returncode != 0 or m is None:
        print(f"fetch: outbox failed ({result.stdout.strip() or result.stderr.strip()}); using cat", file=sys.stderr)
        return None
    size = int(m.group(1))
    log = staging / "snapshot.log"
    staged = staging / "outbox.bin"
    if not (transferred("oem", "log") and transferred("get_staged", str(log)) and log.is_file()):
        print("fetch: failed to read current log; using cat", file=sys.stderr)
        return None
    match = re.compile(r"outbox: (\d+) bytes for the host at (0x[0-9a-f]+)")
    last = None
    with log.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            for current in match.finditer(line):
                last = current
    if not last or int(last[1]) != size:
        print("fetch: the latest outbox does not match; using cat", file=sys.stderr)
        return None
    if (not transferred("oem", f"stage {last[2][2:]} {size:x}")
            or not transferred("get_staged", str(staged))
            or not staged.is_file() or staged.stat().st_size != size):
        print("fetch: staging the outbox failed; using cat", file=sys.stderr)
        return None
    staged.replace(out)
    print(f"fetch: {path}: {size} bytes to {out} (outbox)")
    return 0


def via_cat(round_dir, path, stream):
    """Append validated replies to a private file. Retry only the uncommitted response."""
    retries = 0
    expected = None
    while True:
        before = stream.tell()
        result = rsh(round_dir, "cat", path, str(before))
        if result.returncode != 0:
            if retries < MAX_RETRIES:
                retries += 1
                print(f"fetch: rsh exit {result.returncode} at offset {before}, retry {retries}/{MAX_RETRIES}",
                      file=sys.stderr)
                continue
            print(f"fetch: rsh failed at offset {before} with exit {result.returncode}", file=sys.stderr)
            print(result.stdout, end="", file=sys.stderr)
            print(result.stderr, end="", file=sys.stderr)
            return False
        chunk = bytearray()
        size = after = None
        dropped_msg = None
        for line in result.stdout.splitlines():
            m = re.fullmatch(r"\s*cat (\d+) (\S+)", line)
            if m:
                offset = before + len(chunk)
                if after is not None:
                    print("fetch: unexpected data after footer", file=sys.stderr)
                    return False
                if int(m[1]) != offset:
                    dropped_msg = f"fetch: expected offset {offset}, got {m[1]}: the console dropped a line"
                    break
                try:
                    chunk += base64.b64decode(m[2], validate=True)
                except ValueError as error:
                    print(f"fetch: invalid base64 at offset {offset}: {error}", file=sys.stderr)
                    stream.write(chunk)
                    return False
                continue
            m = re.fullmatch(r"\s*cat end (\d+) next (\d+)", line)
            if m:
                if after is not None:
                    print("fetch: duplicate footer", file=sys.stderr)
                    return False
                size, after = int(m[1]), int(m[2])
        end = before + len(chunk)
        if dropped_msg is not None or size is None or after != end:
            reason = dropped_msg or f"fetch: no end line for offset {end}"
            if retries < MAX_RETRIES:
                retries += 1
                print(f"{reason} (retry {retries}/{MAX_RETRIES} from {before})", file=sys.stderr)
                continue
            if dropped_msg is not None:
                stream.write(chunk)
            print(reason, file=sys.stderr)
            return False
        if end > size:
            print(f"fetch: received {end} bytes, exceeding declared file size {size}", file=sys.stderr)
            return False
        if expected is not None and size != expected:
            print(f"fetch: source size changed from {expected} to {size}", file=sys.stderr)
            return False
        expected = size
        stream.write(chunk)
        if end == size:
            return True
        if not chunk:
            print(f"fetch: no progress at offset {end}, declared file size {size}", file=sys.stderr)
            return False
        retries = 0


def main():
    if len(sys.argv) != 4:
        print(__doc__.strip())
        return 1
    round_dir, path, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    if not path or not path.isprintable() or " " in path:
        print("fetch: DEVICE_PATH cannot contain blanks or controls", file=sys.stderr)
        return 1
    try:
        # Keep replacements on the destination volume. Never borrow or delete a
        # user's existing OUT.log or OUT.staged, even after a failed transfer.
        with tempfile.TemporaryDirectory(prefix=".k90-fetch-", dir=out.parent) as tmp:
            staging = Path(tmp)
            received = staging / "received.bin"
            done = via_usbmux(round_dir, path, received)
            if done is not None:
                if done == 0:
                    count = received.stat().st_size
                    received.replace(out)
                    print(f"fetch: {path}: {count} bytes to {out} (usbmux)")
                return done
            done = via_outbox(round_dir, path, out, staging)
            if done is not None:
                return done
            staged = received
            with staged.open("wb") as stream:
                complete = via_cat(round_dir, path, stream)
                count = stream.tell()
            if not complete:
                partial = out.with_name(out.name + ".partial")
                try:
                    staged.replace(partial)
                except OSError as error:
                    print(f"fetch: incomplete: could not write {partial}: {error}", file=sys.stderr)
                else:
                    print(f"fetch: incomplete: saved {count} verified bytes to {partial}", file=sys.stderr)
                return 1
            staged.replace(out)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"fetch: cannot complete download: {error}", file=sys.stderr)
        return 1
    print(f"fetch: {path}: {count} bytes to {out}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
