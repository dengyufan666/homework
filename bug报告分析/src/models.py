"""核心数据模型：Issue（对应 SQLite 中的 issues 表）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Issue:
    """一条 GitHub issue（已剔除 Pull Request）。

    在 SQLite 中对应 issues 表。
    """

    number: int
    title: str
    body: str
    state: str                      # open / closed
    state_reason: str | None        # completed / not_planned / reopened / None
    created_at: datetime
    closed_at: datetime | None
    updated_at: datetime
    comments: int
    labels: list[str] = field(default_factory=list)
    author: str = ""
    author_association: str = "NONE"
    milestone: str | None = None
    reactions_total: int = 0
    locked: bool = False
    is_pr: bool = False             # 清洗后恒为 False，保留字段便于与原始数据核对

    # ---------------- 派生属性 ----------------
    @property
    def labels_text(self) -> str:
        return ";".join(self.labels)

    @property
    def title_length(self) -> int:
        return len(self.title or "")

    @property
    def body_length(self) -> int:
        return len(self.body or "")

    @property
    def is_open(self) -> bool:
        return self.state == "open"

    @property
    def has_bug_label(self) -> bool:
        return any(lbl.strip().lower() == "bug" for lbl in self.labels)

    @property
    def resolution_hours(self) -> float | None:
        """关闭耗时（小时）；未关闭返回 None。"""
        if self.closed_at is None:
            return None
        delta = self.closed_at - self.created_at
        return delta.total_seconds() / 3600.0

    @property
    def resolution_days(self) -> float | None:
        h = self.resolution_hours
        return None if h is None else h / 24.0

    def to_db_tuple(self) -> tuple:
        return (
            self.number,
            self.title,
            self.body,
            self.state,
            self.state_reason,
            self.created_at.isoformat(),
            self.closed_at.isoformat() if self.closed_at else None,
            self.updated_at.isoformat(),
            self.comments,
            self.labels_text,
            self.author,
            self.author_association,
            self.milestone,
            self.reactions_total,
            int(self.locked),
            int(self.is_pr),
            self.title_length,
            self.body_length,
        )

    @classmethod
    def from_db_row(cls, row: tuple) -> "Issue":
        (
            number, title, body, state, state_reason, created_at, closed_at,
            updated_at, comments, labels_text, author, author_association,
            milestone, reactions_total, locked, is_pr, _tl, _bl,
        ) = row
        return cls(
            number=number,
            title=title or "",
            body=body or "",
            state=state,
            state_reason=state_reason,
            created_at=datetime.fromisoformat(created_at),
            closed_at=datetime.fromisoformat(closed_at) if closed_at else None,
            updated_at=datetime.fromisoformat(updated_at),
            comments=comments or 0,
            labels=[x for x in (labels_text or "").split(";") if x],
            author=author or "",
            author_association=author_association or "NONE",
            milestone=milestone,
            reactions_total=reactions_total or 0,
            locked=bool(locked),
            is_pr=bool(is_pr),
        )