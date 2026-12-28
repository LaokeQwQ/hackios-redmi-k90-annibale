#!/usr/bin/env python3
"""Check the dated K90 issue matrix, not the truth of a hardware fix.

By default this is offline. --live reads only public GitHub Issue metadata
through gh. --snapshot accepts a list of REST issue records or a mapping
from each repository basename to its records. Neither mode executes issue
text, writes to GitHub, or treats a closed issue as a passing device test.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
import runpy
import tempfile
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/progress/2026-12-28-issue-coverage.md"
REPOS = ("hackios-redmi-k90-annibale", "hackios-xnu-kernel", "hackios-xnu-userland")
# Keep snapshot keys and checkout names stable after the upstream renames.
UPSTREAM = {name: name + ("-redmi-k90-annibale" if i else "") for i, name in enumerate(REPOS)}
URL = "https://github.com/iola1999/"
TESTS = {
    "K": ROOT / REPOS[1] / "tools/tests",
    "U": ROOT / REPOS[2] / "tools/tests",
    "A": ROOT / REPOS[2] / "tools/mesa/tests",
    "P": ROOT / "tools/tests",
    "T": ROOT / "tools/k90auto/tests",
    "R": ROOT / "tools/release",
}
STATE = {"开放": "open", "关闭": "closed"}
LABELS = {"已接入", "部分", "待定位", "平台限制"}
ROW = re.compile(r"\[#(\d+)\]\(([^)]+)\)")
TEST = re.compile(r"(K|U|A|P|T|R):([a-z0-9-]+)")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def metadata(records, repo):
    require(isinstance(records, list), f"{repo}: expected list")
    result = {}
    for issue in records:
        require(isinstance(issue, dict), f"{repo}: expected an issue object")
        if "pull_request" in issue:
            continue
        n = issue["number"]
        require(type(n) is int and n > 0 and n not in result, f"{repo}: duplicate or invalid number {n}")
        urls = {f"{URL}{name}/issues/{n}" for name in (repo, UPSTREAM[repo])}
        require(issue["html_url"] in urls, f"{repo}: wrong repository or URL for #{n}")
        require(issue["state"] in STATE.values(), f"#{n}: unknown state")
        count = issue["comments"]
        require(type(count) is int and count >= 0, f"#{n}: invalid comment count")
        if "discussion" in issue:
            require(isinstance(issue["discussion"], list) and len(issue["discussion"]) == count,
                    f"#{n}: incomplete comment download")
        result[n] = (issue["state"], count, issue["updated_at"])
    return result


def live(repo):
    route = f"repos/iola1999/{UPSTREAM[repo]}/issues?state=all&sort=created&direction=asc&per_page=100"
    # Reduce the response in gh so no user-provided text reaches the report.
    query = ".[] | select(has(\"pull_request\") | not) | {number,html_url,state,comments,updated_at} | @json"
    proc = subprocess.run(["gh", "api", "--paginate", route, "--jq", query], check=True,
                          stdout=subprocess.PIPE, encoding="utf-8", timeout=90)
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


def reviewed(text, verify_files=True, cases=None, labels=None):
    found = {}
    for line in text.splitlines():
        if not line.startswith("| [#"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        require(len(cells) == 8, f"wrong number of columns in row {len(found)+1}")
        ref, state, count, title, status, evidence, check, timestamp = cells
        match = ROW.fullmatch(ref)
        require(match and state in STATE and count.isdecimal(), f"invalid row {len(found)+1}")
        n = int(match[1])
        require(n > 0 and match[1] == str(n) and n not in found and match[2] == f"{URL}{REPOS[0]}/issues/{n}", f"duplicate or wrong link #{n}")
        require(status in LABELS and all((title, evidence, check)), f"#{n}: missing status or acceptance evidence")
        require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", timestamp), f"#{n}: invalid UTC time")
        datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ")
        if labels is not None:
            labels[n] = status
        if cases is not None:
            cases[n] = set()
        if verify_files or cases is not None:
            for tag in re.findall(r"\x60([A-Z]:[^\x60]*)\x60", evidence):
                test = TEST.fullmatch(tag)
                require(test, f"#{n}: invalid test reference {tag}")
                path = TESTS[test[1]] / f"test-{test[2]}.py"
                require(path.is_file() and not path.is_symlink() and path.resolve() == path,
                        f"#{n}: missing or redirected test {tag}")
                if cases is not None:
                    cases[n].add(path)
        found[n] = (STATE[state], int(count), timestamp)
    require(found and list(found) == sorted(found), "missing or out-of-order issue rows")
    return found


def document(text, cases=None):
    labels = {}
    found = reviewed(text, cases=cases, labels=labels)
    opened = sum(s == "open" for s, _, _ in found.values())
    comments = sum(c for _, c, _ in found.values())
    expected = (f"**{len(found)} 条 Issue（{opened} 开放、{len(found)-opened} 关闭），"
                f"{comments} 条评论**")
    require(text.count(expected) == 1, f"missing or stale overview; expected {expected}")
    counts = Counter(labels.values())
    scope = (f"**{counts['已接入']} 条已接入、{counts['部分']} 条部分覆盖、"
             f"{counts['待定位']} 条待定位、{counts['平台限制']} 条平台限制**")
    require(text.count(scope) == 1, f"missing or stale implementation totals; expected {scope}")
    return found


def select_tests(known):
    """Only allow exact names already registered by run-host-tests.py."""
    cases = {}
    document(DOC.read_text(encoding="utf-8"), cases)
    wanted = set().union(*cases.values())
    selected = [(repo, path) for repo, path in known if path in wanted]
    require(wanted and {p for _, p in selected} == wanted and len(selected) == len(wanted),
            "empty, duplicate or undiscoverable issue test; check submodules and test registration")
    return selected, cases


def dispositions(cases, results):
    """Report host evidence only. A missing result must never turn into a pass."""
    grouped = {"HOST-FAIL": [], "HOST-INCOMPLETE": [], "HOST-PASS": [], "NO-TEST": []}
    for number, paths in cases.items():
        states = {results.get(path) for path in paths}
        if not paths:
            label = "NO-TEST"
        elif "FAIL" in states:
            label = "HOST-FAIL"
        elif states != {"PASS"}:
            label = "HOST-INCOMPLETE"
        else:
            label = "HOST-PASS"
        grouped[label].append(number)
    return grouped


def inputs(cases):
    """Fingerprint the cited rows and exact scripts, not unrelated prose or host paths."""
    def digest(text):
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    text = DOC.read_text(encoding="utf-8")
    current = {}
    document(text, current)
    require(current == cases, "issue references changed during the run")
    rows = "\n".join(line for line in text.splitlines() if line.startswith("| [#"))
    paths = set().union(*cases.values())
    paths.update(ROOT / "tools" / name for name in
                 ("issue-coverage.py", "run-host-tests.py", "check-batch-clean.py"))
    return {"rows_sha256": digest(rows),
            "scripts_sha256": {p.relative_to(ROOT).as_posix(): digest(p.read_text(encoding="utf-8"))
                               for p in sorted(paths)}}


def report(cases, results, before):
    """One row per issue, one verdict per script. No log text or device data."""
    require(before == inputs(cases), "issue rows or scripts changed during the run")
    require(set(results) == set().union(*cases.values()), "missing or unexpected test results")
    require(all(s in ("PASS", "FAIL", "SKIP") for s in results.values()), "invalid host verdict")
    grouped = dispositions(cases, results)
    statuses = {n: state for state, numbers in grouped.items() for n in numbers}
    relative = {p: p.relative_to(ROOT).as_posix() for p in results}
    return {"format": 1, "device": "NOT_TESTED", "inputs": before,
            "tests": {relative[p]: results[p] for p in results},
            "issues": {str(n): {"host": statuses[n], "tests": sorted(relative[p] for p in cases[n])}
                       for n in cases}}


def save_report(dest, data):
    # Don't replace a previous run or leave an interrupted write at the target name.
    with tempfile.TemporaryDirectory(prefix=".issue-", dir=dest.parent) as temp:
        out = Path(temp) / "report.json"
        out.write_bytes((json.dumps(data, indent=2, sort_keys=True) + "\n").encode("ascii"))
        os.link(out, dest)


def verify_report(path):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate report field")
        return obj

    runner = runpy.run_path(str(ROOT / "tools/run-host-tests.py"))
    tests, cases = select_tests(runner["discover"]())
    raw = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    require(isinstance(raw, dict) and isinstance(raw.get("tests"), dict), "invalid host report")
    results = {p: raw["tests"].get(p.relative_to(ROOT).as_posix()) for _, p in tests}
    expected = report(cases, results, inputs(cases))
    require(json.dumps(raw, sort_keys=True) == json.dumps(expected, sort_keys=True),
            "stale report, incorrect issue mapping or inconsistent verdict")
    for label, numbers in dispositions(cases, results).items():
        print(f"{label} ({len(numbers)}):", " ".join(f"#{n}" for n in numbers))
    print("Host report consistent; no device verdict.")
    return 1 if "FAIL" in results.values() else 2 if "SKIP" in results.values() else 0


def compare(found, current):
    problems = []
    for repo in REPOS:
        require(repo in current, f"missing snapshot for {repo}")
        expected = found if repo == REPOS[0] else {}
        actual = metadata(current[repo], repo)
        for number in sorted(expected.keys() | actual.keys()):
            if expected.get(number) != actual.get(number):
                problems.append(f"{repo}#{number}: reviewed={expected.get(number)} current={actual.get(number)}")
    require(not problems, "\n".join(problems))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--snapshot", type=Path)
    group.add_argument("--live", action="store_true")
    parser.add_argument("--report", type=Path, help="also check issue report consistency and propagate failures/skips")
    args = parser.parse_args()
    found = document(DOC.read_text(encoding="utf-8"))
    scope = "document only"
    if args.live:
        compare(found, {repo: live(repo) for repo in REPOS})
        scope = "3 live repositories"
    elif args.snapshot:
        current = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
        if isinstance(current, list):
            # Single-repo snapshots do not attest to the other two repositories.
            require(metadata(current, REPOS[0]) == found, "top-level issue matrix is stale")
            scope = "top-level snapshot"
        else:
            compare(found, current)
            scope = "3 repository snapshots"
    opened = sum(s == "open" for s, _, _ in found.values())
    print(f"OK: {len(found)} issues, {opened} open, {len(found)-opened} closed, "
          f"{sum(c for _, c, _ in found.values())} comments ({scope}); not hardware acceptance")
    if args.report:
        return verify_report(args.report)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"issue coverage: {exc}")
