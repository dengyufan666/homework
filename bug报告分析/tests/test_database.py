"""SQLite 存储层单元测试。"""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src.database import count_issues, load_issues, query_scalar, save_issues
from src.models import Issue


def make_issue(number=1, state="open", labels=None, closed_at=None):
    return Issue(
        number=number,
        title=f"issue {number}",
        body="body text",
        state=state,
        state_reason="completed" if state == "closed" else None,
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        closed_at=closed_at,
        updated_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
        comments=2,
        labels=labels or ["Bug"],
        author="alice",
        author_association="NONE",
    )


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "requests_issues.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_load_roundtrip(self):
        closed_at = datetime(2024, 1, 11, tzinfo=timezone.utc)
        issues = [make_issue(1), make_issue(2, state="closed", labels=["Bug", "Planned"], closed_at=closed_at)]
        n = save_issues(self.db_path, issues)
        self.assertEqual(n, 2)
        self.assertEqual(count_issues(self.db_path), 2)

        loaded = load_issues(self.db_path)
        self.assertEqual([x.number for x in loaded], [1, 2])
        self.assertEqual(loaded[1].labels, ["Bug", "Planned"])
        self.assertEqual(loaded[1].state, "closed")
        self.assertAlmostEqual(loaded[1].resolution_days, 10.0, places=3)
        self.assertIsNone(loaded[0].closed_at)

    def test_reset_clears_old_rows(self):
        save_issues(self.db_path, [make_issue(1), make_issue(2)])
        save_issues(self.db_path, [make_issue(3)], reset=True)
        self.assertEqual(count_issues(self.db_path), 1)
        self.assertEqual(load_issues(self.db_path)[0].number, 3)

    def test_table_named_issues(self):
        save_issues(self.db_path, [make_issue(1)])
        tables = query_scalar(
            self.db_path, "SELECT name FROM sqlite_master WHERE type='table' AND name='issues'"
        )
        self.assertEqual(tables, "issues")


if __name__ == "__main__":
    unittest.main()