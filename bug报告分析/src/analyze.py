"""bug 报告规律统计：时间、生命周期、标签、文本、互动、提交者等多维度分析。"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import RESULTS_DIR
from .models import Issue
from .text_features import (
    TEMPLATE_FIELD_PATTERNS,
    TOPIC_PATTERNS,
    classify_topics,
    detect_template_fields,
    extract_versions,
)

CST = timezone.utc  # 数据统一用 UTC 存储；星期/小时分析时转换为 UTC+8


def percentile(sorted_vals: list[float], q: float) -> float | None:
    """线性插值分位数（与 numpy.percentile 默认算法一致），q 取 0~100。"""
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * q / 100.0
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[lo] * (hi - k) + sorted_vals[hi] * (k - lo))


def describe(values: list[float]) -> dict:
    """描述性统计：均值、中位数、分位数、极值。"""
    if not values:
        return {"count": 0}
    s = sorted(values)
    return {
        "count": len(s),
        "mean": round(sum(s) / len(s), 2),
        "median": round(percentile(s, 50), 2),
        "p25": round(percentile(s, 25), 2),
        "p75": round(percentile(s, 75), 2),
        "p90": round(percentile(s, 90), 2),
        "p95": round(percentile(s, 95), 2),
        "max": round(s[-1], 2),
        "min": round(s[0], 2),
    }


def _ratio(part: int, whole: int) -> float:
    return round(part / whole * 100, 2) if whole else 0.0


# ---------------------------------------------------------------------------
# 1. 总览
# ---------------------------------------------------------------------------
def compute_overview(
    issues: list[Issue], pr_count: int = 0, now: datetime | None = None
) -> dict:
    now = now or datetime.now(timezone.utc)
    n = len(issues)
    open_n = sum(1 for x in issues if x.is_open)
    closed = [x for x in issues if not x.is_open]
    reasons = Counter((x.state_reason or "unknown") for x in closed)
    labeled = sum(1 for x in issues if x.labels)
    bug_labeled = sum(1 for x in issues if x.has_bug_label)
    authors = {x.author for x in issues if x.author}
    empty_body = sum(1 for x in issues if len((x.body or "").strip()) < 10)
    created = sorted(x.created_at for x in issues)

    return {
        "repo": "psf/requests",
        "analyzed_at": now.isoformat(),
        "issue_count": n,
        "pr_count": pr_count,
        "pr_ratio": _ratio(pr_count, pr_count + n),
        "first_created": created[0].isoformat() if created else None,
        "last_created": created[-1].isoformat() if created else None,
        "open_count": open_n,
        "closed_count": len(closed),
        "open_rate": _ratio(open_n, n),
        "closed_rate": _ratio(len(closed), n),
        "state_reason": dict(reasons.most_common()),
        "not_planned_rate": _ratio(reasons.get("not_planned", 0), len(closed)),
        "labeled_count": labeled,
        "labeled_rate": _ratio(labeled, n),
        "bug_label_count": bug_labeled,
        "bug_label_rate": _ratio(bug_labeled, n),
        "author_count": len(authors),
        "total_comments": sum(x.comments for x in issues),
        "empty_body_count": empty_body,
        "empty_body_rate": _ratio(empty_body, n),
    }


# ---------------------------------------------------------------------------
# 2. 时间维度：年度 / 月度 / 星期与小时
# ---------------------------------------------------------------------------
def compute_yearly(issues: list[Issue]) -> list[dict]:
    """按创建年份分组的队列统计。"""
    by_year: dict[int, list[Issue]] = defaultdict(list)
    for x in issues:
        by_year[x.created_at.year].append(x)

    rows = []
    for year in sorted(by_year):
        cohort = by_year[year]
        closed = [x for x in cohort if not x.is_open]
        res_days = [x.resolution_days for x in closed if x.resolution_days is not None]
        res_sorted = sorted(res_days)
        within_30 = sum(1 for d in res_days if d <= 30)
        rows.append(
            {
                "year": year,
                "created": len(cohort),
                "closed": len(closed),
                "open": len(cohort) - len(closed),
                "closed_rate": _ratio(len(closed), len(cohort)),
                "median_resolution_days": (
                    round(percentile(res_sorted, 50), 2) if res_sorted else None
                ),
                "pct_within_30d": _ratio(within_30, len(res_days)),
                "bug_label_count": sum(1 for x in cohort if x.has_bug_label),
                "avg_comments": round(sum(x.comments for x in cohort) / len(cohort), 2),
            }
        )
    return rows


def compute_monthly(issues: list[Issue]) -> list[dict]:
    cnt: Counter[str] = Counter(x.created_at.strftime("%Y-%m") for x in issues)
    return [{"month": m, "count": cnt[m]} for m in sorted(cnt)]


def compute_month_seasonality(issues: list[Issue]) -> list[dict]:
    """日历月季节性：完整年份（剔除首尾不完整年份）中各月平均新增量。"""
    years = sorted({x.created_at.year for x in issues})
    full_years = set(years[1:-1]) if len(years) > 2 else set(years)
    per_month: dict[int, list[int]] = {m: [] for m in range(1, 13)}
    for y in full_years:
        cohort = [x for x in issues if x.created_at.year == y]
        c = Counter(x.created_at.month for x in cohort)
        for m in range(1, 13):
            per_month[m].append(c.get(m, 0))
    rows = []
    for m in range(1, 13):
        vals = per_month[m]
        rows.append(
            {
                "month": m,
                "avg_per_year": round(sum(vals) / len(vals), 2) if vals else 0,
                "total": sum(vals),
            }
        )
    return rows


def compute_weekday_hour(issues: list[Issue]) -> dict:
    """按 UTC+8 统计星期（0=周一）与小时的分布，并给出 7x24 热力矩阵。"""
    from datetime import timedelta

    tz8 = timezone(timedelta(hours=8))
    weekday = [0] * 7
    hour = [0] * 24
    matrix = [[0] * 24 for _ in range(7)]
    for x in issues:
        local = x.created_at.astimezone(tz8)
        wd = local.weekday()
        h = local.hour
        weekday[wd] += 1
        hour[h] += 1
        matrix[wd][h] += 1
    return {
        "timezone": "UTC+8",
        "weekday_counts": weekday,
        "hour_counts": hour,
        "heatmap": matrix,
        "peak_weekday": max(range(7), key=lambda i: weekday[i]),
        "peak_hour": max(range(24), key=lambda i: hour[i]),
    }


# ---------------------------------------------------------------------------
# 3. 生命周期：解决时长 / 未关闭年龄
# ---------------------------------------------------------------------------
def compute_resolution(issues: list[Issue]) -> dict:
    closed = [x for x in issues if not x.is_open and x.resolution_days is not None]
    days = sorted(x.resolution_days for x in closed)
    bucket_rows = []
    edges = [0, 1, 7, 30, 90, 365, 1095, float("inf")]
    names = ["≤1天", "1~7天", "7~30天", "30~90天", "90~365天", "1~3年", ">3年"]
    for i, name in enumerate(names):
        lo, hi = edges[i], edges[i + 1]
        c = sum(1 for d in days if (d <= 1 if i == 0 else (lo < d <= hi)))
        bucket_rows.append({"bucket": name, "count": c, "share": _ratio(c, len(days))})

    within = {k: _ratio(sum(1 for d in days if d <= k), len(days)) for k in (1, 7, 30, 90, 365)}
    return {
        "closed_with_time": len(days),
        "stats": describe(days),
        "buckets": bucket_rows,
        "within_1d_rate": within[1],
        "within_7d_rate": within[7],
        "within_30d_rate": within[30],
        "within_90d_rate": within[90],
        "within_365d_rate": within[365],
        "within_30d_count": sum(1 for d in days if d <= 30),
    }


def compute_open_age(issues: list[Issue], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    open_issues = [x for x in issues if x.is_open]
    ages = sorted((now - x.created_at).total_seconds() / 86400 for x in open_issues)
    buckets = [
        ("<30天", 0, 30),
        ("30~365天", 30, 365),
        ("1~3年", 365, 1095),
        ("3~5年", 1095, 1825),
        (">5年", 1825, float("inf")),
    ]
    rows = []
    for name, lo, hi in buckets:
        c = sum(1 for a in ages if (a < 30 if name == "<30天" else (lo <= a < hi)))
        rows.append({"bucket": name, "count": c, "share": _ratio(c, len(ages))})
    oldest = sorted(open_issues, key=lambda x: x.created_at)[:5]
    return {
        "open_count": len(open_issues),
        "stats": describe(ages),
        "buckets": rows,
        "oldest": [
            {
                "number": x.number,
                "title": x.title[:80],
                "created": x.created_at.date().isoformat(),
                "age_days": round((now - x.created_at).total_seconds() / 86400, 1),
                "comments": x.comments,
            }
            for x in oldest
        ],
    }


# ---------------------------------------------------------------------------
# 4. 标签维度
# ---------------------------------------------------------------------------
def compute_labels(issues: list[Issue]) -> dict:
    n = len(issues)
    label_counter: Counter[str] = Counter()
    for x in issues:
        label_counter.update(set(x.labels))

    rows = []
    for label, count in label_counter.most_common():
        sub = [x for x in issues if label in x.labels]
        closed = [x for x in sub if not x.is_open and x.resolution_days is not None]
        days = sorted(x.resolution_days for x in closed)
        rows.append(
            {
                "label": label,
                "count": count,
                "share": _ratio(count, n),
                "open_rate": _ratio(sum(1 for x in sub if x.is_open), len(sub)),
                "median_resolution_days": (
                    round(percentile(days, 50), 2) if days else None
                ),
            }
        )

    # 标签两两共现 Top 10
    pair_counter: Counter[tuple[str, str]] = Counter()
    for x in issues:
        labs = sorted(set(x.labels))
        for i in range(len(labs)):
            for j in range(i + 1, len(labs)):
                pair_counter[(labs[i], labs[j])] += 1
    pairs = [
        {"pair": f"{a} + {b}", "count": c} for (a, b), c in pair_counter.most_common(10)
    ]

    labeled = [x for x in issues if x.labels]
    return {
        "distinct_labels": len(label_counter),
        "labeled_share": _ratio(len(labeled), n),
        "top_labels": rows[:20],
        "cooccurrence_top10": pairs,
    }


def compute_bug_vs_nonbug(issues: list[Issue]) -> dict:
    """狭义 Bug 标签 vs 其他 issue 的对比。"""

    def summarize(sub: list[Issue]) -> dict:
        closed = [x for x in sub if not x.is_open and x.resolution_days is not None]
        days = sorted(x.resolution_days for x in closed)
        bodies = sorted(x.body_length for x in sub)
        with_tpl = sum(
            1
            for x in sub
            if sum(detect_template_fields(x.body).values()) >= 4
        )
        return {
            "count": len(sub),
            "open_rate": _ratio(sum(1 for x in sub if x.is_open), len(sub)),
            "median_resolution_days": round(percentile(days, 50), 2) if days else None,
            "median_comments": round(percentile(sorted(x.comments for x in sub), 50), 1),
            "median_body_length": round(percentile(bodies, 50), 1) if bodies else None,
            "template4_plus_rate": _ratio(with_tpl, len(sub)),
        }

    bug = [x for x in issues if x.has_bug_label]
    non = [x for x in issues if not x.has_bug_label]
    return {"with_bug_label": summarize(bug), "without_bug_label": summarize(non)}


# ---------------------------------------------------------------------------
# 5. 文本维度：长度 / 模板 / 主题 / 版本
# ---------------------------------------------------------------------------
def compute_text(issues: list[Issue]) -> dict:
    n = len(issues)
    title_lens = sorted(x.title_length for x in issues)
    body_lens = sorted(x.body_length for x in issues)

    field_counts = Counter()
    field_combo_full = 0
    tpl_field_num = []
    topic_counter: Counter[str] = Counter()
    version_counter: Counter[str] = Counter()
    any_version = 0

    for x in issues:
        fields = detect_template_fields(x.body)
        hit = [k for k, v in fields.items() if v]
        field_counts.update(hit)
        tpl_field_num.append(len(hit))
        if len(hit) >= 4:
            field_combo_full += 1
        for t in classify_topics(x.title, x.body):
            topic_counter[t] += 1
        vs = extract_versions(f"{x.title}\n{x.body}")
        if vs:
            any_version += 1
            version_counter.update(vs)

    template_rows = [
        {
            "field": name,
            "count": field_counts.get(name, 0),
            "share": _ratio(field_counts.get(name, 0), n),
        }
        for name in TEMPLATE_FIELD_PATTERNS
    ]
    topic_rows = [
        {"topic": t, "count": c, "share": _ratio(c, n)}
        for t, c in topic_counter.most_common()
    ]
    version_rows = [
        {"version": v, "count": c, "share": _ratio(c, any_version)}
        for v, c in version_counter.most_common(15)
    ]
    return {
        "title_length_stats": describe([float(v) for v in title_lens]),
        "body_length_stats": describe([float(v) for v in body_lens]),
        "template_fields": template_rows,
        "template_field_count_dist": dict(sorted(Counter(tpl_field_num).items())),
        "template_4plus_count": field_combo_full,
        "template_4plus_rate": _ratio(field_combo_full, n),
        "topics": [
            {"topic": name, "count": topic_counter.get(name, 0), "share": _ratio(topic_counter.get(name, 0), n)}
            for name in TOPIC_PATTERNS
        ],
        "version_mentioned_count": any_version,
        "version_mentioned_rate": _ratio(any_version, n),
        "top_versions": version_rows,
    }


# ---------------------------------------------------------------------------
# 6. 评论与提交者维度
# ---------------------------------------------------------------------------
def compute_comments(issues: list[Issue]) -> dict:
    n = len(issues)
    counts = [x.comments for x in issues]
    buckets = [
        ("0 条", 0, 0),
        ("1~2 条", 1, 2),
        ("3~5 条", 3, 5),
        ("6~10 条", 6, 10),
        (">10 条", 11, 10**9),
    ]
    rows = [
        {
            "bucket": name,
            "count": sum(1 for c in counts if lo <= c <= hi),
            "share": _ratio(sum(1 for c in counts if lo <= c <= hi), n),
        }
        for name, lo, hi in buckets
    ]

    closed = [x for x in issues if not x.is_open and x.resolution_days is not None]
    zero = sorted(x.resolution_days for x in closed if x.comments == 0)
    some = sorted(x.resolution_days for x in closed if x.comments >= 1)
    return {
        "stats": describe([float(c) for c in counts]),
        "buckets": rows,
        "zero_comment_rate": _ratio(sum(1 for c in counts if c == 0), n),
        "median_resolution_zero_comment": round(percentile(zero, 50), 2) if zero else None,
        "median_resolution_with_comment": round(percentile(some, 50), 2) if some else None,
    }


def compute_reporters(issues: list[Issue]) -> dict:
    n = len(issues)
    author_counter = Counter(x.author for x in issues if x.author)
    distinct = len(author_counter)
    one_time = sum(1 for c in author_counter.values() if c == 1)
    top10 = author_counter.most_common(10)
    assoc = Counter(x.author_association for x in issues)
    top10_sum = sum(c for _, c in top10)
    return {
        "distinct_authors": distinct,
        "one_time_authors": one_time,
        "one_time_author_rate": _ratio(one_time, distinct),
        "top10_authors": [
            {"author": a, "count": c, "share": _ratio(c, n)} for a, c in top10
        ],
        "top10_share": _ratio(top10_sum, n),
        "author_association": dict(assoc.most_common()),
    }


# ---------------------------------------------------------------------------
# 7. 时间线补充：关闭年份、标签活跃度、快速关闭
# ---------------------------------------------------------------------------
def compute_close_timeline(issues: list[Issue]) -> list[dict]:
    """按关闭年份汇总：关闭量、中位关闭耗时、超过 1 年才关闭的数量、not planned/duplicate 数。"""
    by_year: dict[int, list[Issue]] = defaultdict(list)
    for x in issues:
        if x.closed_at is not None and x.resolution_days is not None:
            by_year[x.closed_at.year].append(x)
    rows = []
    for year in sorted(by_year):
        sub = by_year[year]
        days = sorted(x.resolution_days for x in sub)
        rows.append(
            {
                "year": year,
                "closed": len(sub),
                "median_resolution_days": round(percentile(days, 50), 2),
                "gt365_count": sum(1 for d in days if d > 365),
                "not_planned_count": sum(1 for x in sub if x.state_reason == "not_planned"),
                "duplicate_count": sum(1 for x in sub if x.state_reason == "duplicate"),
            }
        )
    return rows


def compute_label_activity(issues: list[Issue]) -> list[dict]:
    """按创建年份统计标签使用率与 Bug 标签数量，观察标签体系演化。"""
    by_year: dict[int, list[Issue]] = defaultdict(list)
    for x in issues:
        by_year[x.created_at.year].append(x)
    rows = []
    for year in sorted(by_year):
        sub = by_year[year]
        labeled = sum(1 for x in sub if x.labels)
        rows.append(
            {
                "year": year,
                "created": len(sub),
                "labeled_rate": _ratio(labeled, len(sub)),
                "bug_label_count": sum(1 for x in sub if x.has_bug_label),
            }
        )
    return rows


def compute_fast_close(issues: list[Issue]) -> dict:
    """24 小时内关闭的 issue 统计及其关闭原因构成。"""
    closed = [x for x in issues if x.closed_at is not None and x.resolution_hours is not None]
    fast = [x for x in closed if x.resolution_hours <= 24]
    reasons = Counter((x.state_reason or "unknown") for x in fast)
    return {
        "count": len(fast),
        "share_of_closed": _ratio(len(fast), len(closed)),
        "state_reason": dict(reasons.most_common()),
        "completed_share": _ratio(reasons.get("completed", 0), len(fast)),
    }


# ---------------------------------------------------------------------------
# 8. 汇总入口
# ---------------------------------------------------------------------------
def analyze_issues(
    issues: list[Issue], pr_count: int = 0, now: datetime | None = None
) -> dict:
    now = now or datetime.now(timezone.utc)
    return {
        "overview": compute_overview(issues, pr_count=pr_count, now=now),
        "yearly": compute_yearly(issues),
        "monthly": compute_monthly(issues),
        "month_seasonality": compute_month_seasonality(issues),
        "weekday_hour": compute_weekday_hour(issues),
        "resolution": compute_resolution(issues),
        "open_age": compute_open_age(issues, now=now),
        "close_timeline": compute_close_timeline(issues),
        "label_activity": compute_label_activity(issues),
        "fast_close": compute_fast_close(issues),
        "labels": compute_labels(issues),
        "bug_vs_nonbug": compute_bug_vs_nonbug(issues),
        "text": compute_text(issues),
        "comments": compute_comments(issues),
        "reporters": compute_reporters(issues),
    }


def save_results(results: dict, out_dir: Path = RESULTS_DIR) -> dict[str, Path]:
    """把分析结果保存为 JSON 和多张明细 CSV。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    json_path = out_dir / "analysis_results.json"
    json_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    paths["json"] = json_path

    import csv

    def write_csv(name: str, rows: list[dict]) -> None:
        if not rows:
            return
        p = out_dir / name
        with p.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        paths[name] = p

    write_csv("yearly_stats.csv", results["yearly"])
    write_csv("monthly_stats.csv", results["monthly"])
    write_csv("month_seasonality.csv", results["month_seasonality"])
    write_csv("label_stats.csv", results["labels"]["top_labels"])
    write_csv("topic_stats.csv", results["text"]["topics"])
    write_csv("template_field_stats.csv", results["text"]["template_fields"])
    write_csv("version_stats.csv", results["text"]["top_versions"])
    write_csv("resolution_buckets.csv", results["resolution"]["buckets"])
    write_csv("open_age_buckets.csv", results["open_age"]["buckets"])
    write_csv("comment_buckets.csv", results["comments"]["buckets"])
    write_csv("close_timeline.csv", results.get("close_timeline", []))
    write_csv("label_activity.csv", results.get("label_activity", []))
    return paths