#!/usr/bin/env python3
"""Checks for paginated issue inventory and local evidence references, without network access."""
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch

tool = runpy.run_path(str(Path(__file__).resolve().parents[1] / "issue-coverage.py"))
names = tool["REPOS"]
base = tool["URL"] + names[0] + "/issues/"
when = "2026-12-24T01:02:03Z"


def record(n):
    return dict(number=n, html_url=base + str(n), state="open", comments=1, updated_at=when)


def row(n):
    return f"| [#{n}]({base}{n}) | 开放 | 1 | scene | 部分 | evidence | check | {when} |"


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.matrix = tool["reviewed"](row(12))
        self.snapshot = {names[0]: [record(12), dict(record(13), pull_request={})],
                         names[1]: [], names[2]: []}

    def test_prs_are_not_issues(self):
        tool["compare"](self.matrix, self.snapshot)

    def test_new_and_removed_rows(self):
        for records in ([], [record(12), record(13)]):
            self.snapshot[names[0]] = records
            with self.assertRaises(ValueError):
                tool["compare"](self.matrix, self.snapshot)

    def test_submodule_issues_need_review(self):
        self.snapshot[names[2]].append(dict(record(1), html_url=tool["URL"] + names[2] + "/issues/1"))
        with self.assertRaises(ValueError):
            tool["compare"](self.matrix, self.snapshot)

    def test_upstream_renames_preserve_local_snapshot_keys(self):
        for repo in names[1:]:
            name = repo + "-redmi-k90-annibale"
            current = dict(record(4), html_url=tool["URL"] + name + "/issues/4")
            self.assertEqual(tool["metadata"]([current], repo)[4], ("open", 1, when))
            with self.assertRaises(ValueError):
                tool["metadata"]([current], names[0])
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout="")) as run:
                tool["live"](repo)
                self.assertIn("/" + name + "/issues?", " ".join(run.call_args.args[0]))

    def test_project_fixture_reference_is_registered(self):
        cases = {}
        tool["reviewed"](row(17).replace("evidence", "`P:android-companion`"), cases=cases)
        self.assertEqual(cases[17], {tool["ROOT"] / "tools/tests/test-android-companion.py"})

    def test_changes_and_wrong_repo(self):
        for change in (dict(state="closed"), dict(comments=2), dict(updated_at="2026-12-24T02:00:00Z"),
                       dict(html_url=base + "15"), dict(discussion=[]), dict(number=True)):
            self.snapshot[names[0]] = [dict(record(12), **change)]
            with self.assertRaises(ValueError):
                tool["compare"](self.matrix, self.snapshot)

    def test_no_duplicates(self):
        with self.assertRaises(ValueError):
            tool["metadata"]([record(12)] * 2, names[0])
        with self.assertRaises(ValueError):
            tool["reviewed"](row(12) + "\n" + row(12))

    def test_missing_repositories(self):
        del self.snapshot[names[1]]
        with self.assertRaises(ValueError):
            tool["compare"](self.matrix, self.snapshot)

    def test_bad_row(self):
        for text in (row(12).replace("evidence", ""), row(12).replace("check", ""),
                     row(12).replace("evidence", "`K:no-such-host-test`"), row(12).replace("部分", "已解决"),
                     row(12).replace("issues/12", "issues/13"), row(12) + "\n" + row(11)):
            with self.assertRaises(ValueError):
                tool["reviewed"](text)

    def test_cli_uses_all_pages_all_states(self):
        output = '\n'.join(tool["json"].dumps(record(n)) for n in range(1, 104))
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=output)) as run:
            self.assertEqual(len(tool["live"](names[0])), 103)
            cmd = run.call_args.args[0]
            self.assertIn("--paginate", cmd)
            self.assertIn("state=all", " ".join(cmd))
            self.assertIn("pull_request", " ".join(cmd))

    def test_dispositions_are_not_issue_closures(self):
        cases = {2: set(), 3: {"a"}, 4: {"a", "b"}, 5: {"a", "c"}, 6: {"b", "d"}}
        result = tool["dispositions"](cases, {"a": "PASS", "b": "SKIP", "d": "FAIL"})
        self.assertEqual(result, {"NO-TEST": [2], "HOST-PASS": [3],
                                  "HOST-INCOMPLETE": [4, 5], "HOST-FAIL": [6]})

    def test_only_exact_registered_cases(self):
        runner = runpy.run_path(str(tool["ROOT"] / "tools/run-host-tests.py"))
        known = runner["discover"]()
        selected, cases = tool["select_tests"](known)
        self.assertTrue(selected)
        self.assertEqual({path for _, path in selected}, set().union(*cases.values()))
        with self.assertRaises(ValueError):
            tool["select_tests"](selected[1:])
        with self.assertRaises(ValueError):
            tool["select_tests"](selected + [selected[0]])

    def test_document(self):
        tool["document"](tool["DOC"].read_text(encoding="utf-8"))

    def test_stale_overview_and_invalid_rows(self):
        summary = "**1 条 Issue（1 开放、0 关闭），1 条评论**"
        status = "**0 条已接入、1 条部分覆盖、0 条待定位、0 条平台限制**"
        full = summary + "\n" + row(12) + "\n" + status
        self.assertEqual(tool["document"](full), self.matrix)
        for bad in (full.replace("1 条评论", "2 条评论"), full.replace("开放 |", "关闭 |"),
                    full.replace("12-24T", "15-24T"), full.replace("#12]", "#012]"),
                    full.replace("部分 |", "已接入 |"), full.replace("1 条部分覆盖", "0 条部分覆盖"),
                    full.replace(status, ""), full + "\n" + status,
                    full + "\n" + row(14), full + "\n" + summary):
            with self.assertRaises(ValueError):
                tool["document"](bad)

    def test_invalid_discussion_records(self):
        for bad in ("a", [1], dict(record(12), discussion="a")):
            with self.assertRaises(ValueError):
                tool["metadata"]([bad], names[0])


if __name__ == "__main__":
    unittest.main()
