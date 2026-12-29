"""原始数据清洗：合并分页、去重、剔除 PR、解析为 Issue。"""
from __future__ import annotations

import csv
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .config import RAW_DIR
from .models import Issue

RAW_BUNDLE_NAME = "requests_issues_raw.json.gz"


def parse_dt(value: str | None) -> datetime | None:
    """解析 GitHub 的 ISO8601 时间（形如 2024-01-02T03:04:05Z）。"""
    if not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _read_items_from_path(path: Path) -> list:
    """读取单个原始数据文件：支持 .json.gz 合并包与 page_*.json 分页文件。"""
    try:
        if path.suffix == ".gz":
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                return json.load(fh)
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, EOFError):
        return []


def load_raw_items(raw_dir: Path = RAW_DIR) -> list[dict]:
    """读取 data/raw 下的原始 issue/PR 数据，按 issue number 去重并升序返回。

    优先读取采集脚本的分页缓存 data/raw/page_*.json（若存在）；
    否则读取随项目分发的合并压缩包 data/raw/requests_issues_raw.json.gz。
    """
    merged: dict[int, dict] = {}
    raw_dir = Path(raw_dir)
    bundle = raw_dir / RAW_BUNDLE_NAME
    pages = sorted(raw_dir.glob("page_*.json"))
    paths = pages if pages else ([bundle] if bundle.exists() else [])
    for path in paths:
        items = _read_items_from_path(path)
        if not isinstance(items, list):
            continue
        for item in items:
            number = item.get("number")
            if isinstance(number, int):
                merged.setdefault(number, item)
    return [merged[k] for k in sorted(merged)]


def bundle_raw_pages(raw_dir: Path = RAW_DIR, out_path: Path | None = None) -> Path:
    """把分页缓存 page_*.json 合并为单个 gzip 压缩包，返回输出文件路径。"""
    raw_dir = Path(raw_dir)
    out_path = Path(out_path) if out_path else raw_dir / RAW_BUNDLE_NAME
    merged: dict[int, dict] = {}
    for path in sorted(raw_dir.glob("page_*.json")):
        items = _read_items_from_path(path)
        if not isinstance(items, list):
            continue
        for item in items:
            number = item.get("number")
            if isinstance(number, int):
                merged.setdefault(number, item)
    payload = [merged[k] for k in sorted(merged)]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out_path, "wt", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    return out_path


def parse_raw_issue(item: dict) -> Issue:
    """把 GitHub API 返回的原始 dict 转为 Issue。"""
    body = item.get("body") or ""
    labels = []
    for lbl in item.get("labels") or []:
        name = lbl.get("name") if isinstance(lbl, dict) else str(lbl)
        if name:
            labels.append(name)

    user = item.get("user") or {}
    milestone = item.get("milestone") or None
    reactions = item.get("reactions") or {}

    return Issue(
        number=int(item["number"]),
        title=(item.get("title") or "").strip(),
        body=body,
        state=item.get("state") or "open",
        state_reason=item.get("state_reason"),
        created_at=parse_dt(item.get("created_at")) or datetime.now(timezone.utc),
        closed_at=parse_dt(item.get("closed_at")),
        updated_at=parse_dt(item.get("updated_at")) or datetime.now(timezone.utc),
        comments=int(item.get("comments") or 0),
        labels=labels,
        author=(user.get("login") or "").strip(),
        author_association=item.get("author_association") or "NONE",
        milestone=milestone.get("title") if isinstance(milestone, dict) else None,
        reactions_total=int(reactions.get("total_count") or 0),
        locked=bool(item.get("locked", False)),
        is_pr="pull_request" in item,
    )


def clean_issues(
    raw_items: Iterable[dict], include_prs: bool = False
) -> list[Issue]:
    """清洗入口：解析、去重、默认剔除 Pull Request，按编号升序返回。"""
    seen: dict[int, Issue] = {}
    for item in raw_items:
        issue = parse_raw_issue(item)
        if not include_prs and issue.is_pr:
            continue
        seen.setdefault(issue.number, issue)
    return [seen[k] for k in sorted(seen)]


def load_clean_issues(raw_dir: Path = RAW_DIR, include_prs: bool = False) -> list[Issue]:
    return clean_issues(load_raw_items(raw_dir), include_prs=include_prs)


CSV_COLUMNS = [
    "number", "title", "state", "state_reason", "created_at", "closed_at",
    "updated_at", "comments", "labels", "author", "author_association",
    "milestone", "reactions_total", "title_length", "body_length",
    "resolution_days", "is_bug_label",
]


def export_issues_csv(issues: Iterable[Issue], path: Path) -> None:
    """把清洗后的 issue 导出为 CSV（UTF-8 with BOM，便于 Excel 打开）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for it in issues:
            writer.writerow(
                {
                    "number": it.number,
                    "title": it.title,
                    "state": it.state,
                    "state_reason": it.state_reason or "",
                    "created_at": it.created_at.isoformat(),
                    "closed_at": it.closed_at.isoformat() if it.closed_at else "",
                    "updated_at": it.updated_at.isoformat(),
                    "comments": it.comments,
                    "labels": it.labels_text,
                    "author": it.author,
                    "author_association": it.author_association,
                    "milestone": it.milestone or "",
                    "reactions_total": it.reactions_total,
                    "title_length": it.title_length,
                    "body_length": it.body_length,
                    "resolution_days": (
                        round(it.resolution_days, 4) if it.resolution_days is not None else ""
                    ),
                    "is_bug_label": int(it.has_bug_label),
                }
            )


if __name__ == "__main__":
    print(f"已合并分页原始数据：{bundle_raw_pages()}")