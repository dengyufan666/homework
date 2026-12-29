"""统计分析与特征函数单元测试（使用合成数据）。"""
import unittest
from datetime import datetime, timedelta, timezone

from src.analyze import (
    analyze_issues,
    compute_close_timeline,
    compute_comments,
    compute_fast_close,
    compute_label_activity,
    compute_labels,
    compute_open_age,
    compute_overview,
    compute_resolution,
    compute_text,
    compute_weekday_hour,
    compute_yearly,
    describe,
    percentile,
)
from src.models import Issue

UTC = timezone.utc


def mk(number, created, closed_days=None, labels=None, comments=0, body="", title="title", author="a"):
    created_at = datetime(created[0], created[1], created[2], tzinfo=UTC)
    closed_at = created_at + timedelta(days=closed_days) if closed_days is not None else None
    return Issue(
        number=number,
        title=title,
        body=body,
        state="closed" if closed_days is not None else "open",
        state_reason="completed" if closed_days is not None else None,
        created_at=created_at,
        closed_at=closed_at,
        updated_at=created_at,
        comments=comments,
        labels=labels or [],
        author=author,
        author_association="NONE",
    )


class TestFeatureStats(unittest.TestCase):
    def test_percentile(self):
        self.assertEqual(percentile([1, 2, 3, 4], 50), 2.5)
        self.assertEqual(percentile([10], 90), 10.0)
        self.assertIsNone(percentile([], 50))

    def test_describe(self):
        d = describe([1.0, 2.0, 3.0])
        self.assertEqual(d["count"], 3)
        self.assertEqual(d["mean"], 2.0)
        self.assertEqual(d["median"], 2.0)


class TestAnalyze(unittest.TestCase):
    def setUp(self):
        self.issues = [
            mk(1, (2024, 1, 1), closed_days=10, labels=["Bug"], comments=2,
               body="## Summary\nx\n## Expected Result\na\n## Actual Result\nb\n## Reproduction Steps\nc\n## System Information\nd"),
            mk(2, (2024, 2, 1), closed_days=None, labels=[], comments=0, body="short"),
            mk(3, (2024, 3, 1), closed_days=2, labels=["Feature Request"], comments=1, body="proxy and ssl issue"),
            mk(4, (2024, 4, 1), closed_days=0.5, labels=["Bug"], comments=0, body="requests 2.31.0 timeout"),
        ]

    def test_overview(self):
        ov = compute_overview(self.issues, pr_count=4)
        self.assertEqual(ov["issue_count"], 4)
        self.assertEqual(ov["pr_count"], 4)
        self.assertEqual(ov["pr_ratio"], 50.0)
        self.assertEqual(ov["open_count"], 1)
        self.assertEqual(ov["closed_count"], 3)
        self.assertEqual(ov["open_rate"], 25.0)
        self.assertEqual(ov["bug_label_count"], 2)
        self.assertEqual(ov["labeled_count"], 3)

    def test_yearly(self):
        rows = compute_yearly(self.issues)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["year"], 2024)
        self.assertEqual(r["created"], 4)
        self.assertEqual(r["closed"], 3)
        self.assertEqual(r["open"], 1)
        self.assertEqual(r["median_resolution_days"], 2.0)

    def test_resolution(self):
        res = compute_resolution(self.issues)
        self.assertEqual(res["closed_with_time"], 3)
        self.assertEqual(res["stats"]["median"], 2.0)
        self.assertEqual(res["within_30d_rate"], 100.0)
        buckets = {b["bucket"]: b["count"] for b in res["buckets"]}
        self.assertEqual(buckets["≤1天"], 1)
        self.assertEqual(buckets["1~7天"], 1)
        self.assertEqual(buckets["7~30天"], 1)

    def test_labels(self):
        lab = compute_labels(self.issues)
        top = {r["label"]: r["count"] for r in lab["top_labels"]}
        self.assertEqual(top["Bug"], 2)
        self.assertEqual(top["Feature Request"], 1)
        self.assertEqual(lab["distinct_labels"], 2)

    def test_text_features(self):
        txt = compute_text(self.issues)
        fields = {f["field"]: f["count"] for f in txt["template_fields"]}
        self.assertEqual(fields["Summary"], 1)
        self.assertEqual(fields["Expected Result"], 1)
        self.assertEqual(txt["template_4plus_count"], 1)
        topics = {t["topic"]: t["count"] for t in txt["topics"]}
        self.assertGreaterEqual(topics["代理 Proxy"], 1)
        self.assertGreaterEqual(topics["SSL/TLS 证书"], 1)
        versions = {v["version"]: v["count"] for v in txt["top_versions"]}
        self.assertEqual(versions.get("2.31"), 1)

    def test_comments(self):
        c = compute_comments(self.issues)
        self.assertEqual(c["stats"]["count"], 4)
        self.assertEqual(c["zero_comment_rate"], 50.0)

    def test_weekday_hour_totals(self):
        wh = compute_weekday_hour(self.issues)
        self.assertEqual(sum(wh["weekday_counts"]), 4)
        self.assertEqual(sum(wh["hour_counts"]), 4)
        self.assertEqual(sum(sum(r) for r in wh["heatmap"]), 4)

    def test_open_age(self):
        now = datetime(2024, 12, 31, tzinfo=UTC)
        age = compute_open_age(self.issues, now=now)
        self.assertEqual(age["open_count"], 1)
        self.assertEqual(age["oldest"][0]["number"], 2)

    def test_close_timeline(self):
        rows = compute_close_timeline(self.issues)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["year"], 2024)
        self.assertEqual(rows[0]["closed"], 3)
        self.assertEqual(rows[0]["gt365_count"], 0)

    def test_label_activity(self):
        rows = compute_label_activity(self.issues)
        self.assertEqual(rows[0]["year"], 2024)
        self.assertEqual(rows[0]["created"], 4)
        self.assertEqual(rows[0]["bug_label_count"], 2)
        self.assertEqual(rows[0]["labeled_rate"], 75.0)

    def test_fast_close(self):
        fc = compute_fast_close(self.issues)
        # 仅 #4（0.5 天）在 24 小时内关闭
        self.assertEqual(fc["count"], 1)
        self.assertAlmostEqual(fc["share_of_closed"], 100 / 3, places=1)

    def test_analyze_issues_keys(self):
        results = analyze_issues(self.issues, pr_count=4, now=datetime(2024, 12, 31, tzinfo=UTC))
        for key in ("overview", "yearly", "monthly", "weekday_hour", "resolution",
                    "open_age", "labels", "bug_vs_nonbug", "text", "comments",
                    "reporters", "close_timeline", "label_activity", "fast_close"):
            self.assertIn(key, results)


if __name__ == "__main__":
    unittest.main()