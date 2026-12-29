"""清洗与解析模块单元测试。"""
import json
import tempfile
import unittest
from datetime import timezone
from pathlib import Path

from src.clean import (
    bundle_raw_pages,
    clean_issues,
    load_raw_items,
    parse_dt,
    parse_raw_issue,
)


def make_raw(number=1, is_pr=False, labels=None, body="body", state="open", closed_at=None):
    item = {
        "number": number,
        "title": "  sample title  ",
        "body": body,
        "state": state,
        "state_reason": "completed" if state == "closed" else None,
        "created_at": "2024-01-01T00:00:00Z",
        "closed_at": closed_at,
        "updated_at": "2024-01-02T00:00:00Z",
        "comments": 3,
        "labels": [{"name": x} for x in (labels or [])],
        "user": {"login": "alice"},
        "author_association": "CONTRIBUTOR",
        "milestone": {"title": "v3.0"},
        "reactions": {"total_count": 2},
        "locked": False,
    }
    if is_pr:
        item["pull_request"] = {"url": "https://api.github.com/..."}
    return item


class TestClean(unittest.TestCase):
    def test_parse_dt(self):
        dt = parse_dt("2024-01-02T03:04:05Z")
        self.assertEqual(dt.year, 2024)
        self.assertEqual(dt.tzinfo, timezone.utc)
        self.assertIsNone(parse_dt(None))

    def test_parse_raw_issue_fields(self):
        it = parse_raw_issue(make_raw(labels=["Bug", "Planned"]))
        self.assertEqual(it.number, 1)
        self.assertEqual(it.title, "sample title")
        self.assertEqual(it.labels, ["Bug", "Planned"])
        self.assertEqual(it.labels_text, "Bug;Planned")
        self.assertEqual(it.author, "alice")
        self.assertEqual(it.author_association, "CONTRIBUTOR")
        self.assertEqual(it.milestone, "v3.0")
        self.assertEqual(it.reactions_total, 2)
        self.assertFalse(it.is_pr)
        self.assertTrue(it.has_bug_label)

    def test_pr_detection(self):
        it = parse_raw_issue(make_raw(is_pr=True))
        self.assertTrue(it.is_pr)

    def test_resolution_days(self):
        it = parse_raw_issue(
            make_raw(state="closed", closed_at="2024-01-11T00:00:00Z")
        )
        self.assertAlmostEqual(it.resolution_days, 10.0, places=3)
        op = parse_raw_issue(make_raw(state="open"))
        self.assertIsNone(op.resolution_days)

    def test_clean_filters_pr_and_dedupes(self):
        items = [
            make_raw(number=2, is_pr=False),
            make_raw(number=1, is_pr=False),
            make_raw(number=3, is_pr=True),
            make_raw(number=2, is_pr=False),
        ]
        issues = clean_issues(items)
        self.assertEqual([x.number for x in issues], [1, 2])
        self.assertTrue(all(not x.is_pr for x in issues))

    def test_clean_include_prs(self):
        items = [make_raw(number=1), make_raw(number=2, is_pr=True)]
        self.assertEqual(len(clean_issues(items, include_prs=True)), 2)

    def test_bundle_and_load_raw_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "page_0001.json").write_text(
                json.dumps([make_raw(number=2), make_raw(number=1)]), encoding="utf-8"
            )
            (d / "page_0002.json").write_text(
                json.dumps([make_raw(number=1), make_raw(number=3, is_pr=True)]), encoding="utf-8"
            )
            bundle = bundle_raw_pages(d)
            self.assertEqual(bundle.name, "requests_issues_raw.json.gz")
            for p in d.glob("page_*.json"):
                p.unlink()
            items = load_raw_items(d)
            self.assertEqual([x["number"] for x in items], [1, 2, 3])
            self.assertTrue(any("pull_request" in x for x in items))


if __name__ == "__main__":
    unittest.main()