"""可视化：根据分析结果与清洗后的 issue 生成报告图表（PNG）。"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .config import FIGURES_DIR  # noqa: E402
from .models import Issue  # noqa: E402

# 中文字体与统一风格
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150
plt.rcParams["savefig.dpi"] = 150
plt.rcParams["axes.spines.top"] = False
plt.rcParams["axes.spines.right"] = False
plt.rcParams["font.size"] = 10

PALETTE = {
    "primary": "#2F6FA3",
    "secondary": "#4E9F8C",
    "accent": "#E08A3C",
    "danger": "#C0504D",
    "neutral": "#8C9BA5",
    "light": "#A8C5DC",
    "grid": "#E3E8EC",
}


def _save(fig, path: Path) -> Path:
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def fig01_yearly_trend(results: dict, out_dir: Path) -> Path:
    rows = results["yearly"]
    years = [str(r["year"]) for r in rows]
    closed = [r["closed"] for r in rows]
    open_ = [r["open"] for r in rows]
    rates = [r["closed_rate"] for r in rows]

    fig, ax1 = plt.subplots(figsize=(9, 4.6))
    ax1.bar(years, closed, color=PALETTE["secondary"], label="已关闭")
    ax1.bar(years, open_, bottom=closed, color=PALETTE["accent"], label="仍开启")
    ax1.set_xlabel("创建年份")
    ax1.set_ylabel("新增 issue 数（剔除 PR）")
    ax1.grid(axis="y", color=PALETTE["grid"], linewidth=0.8)
    ax1.set_axisbelow(True)
    for i, r in enumerate(rows):
        ax1.text(i, r["created"] * 0.55, str(r["created"]), ha="center",
                 va="center", fontsize=7.5, color="white", fontweight="bold")

    ax2 = ax1.twinx()
    ax2.plot(years, rates, color=PALETTE["primary"], marker="o", linewidth=1.8, label="关闭率")
    ax2.set_ylabel("关闭率（%）")
    ax2.set_ylim(0, 105)
    ax2.spines["right"].set_visible(True)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right", frameon=False, fontsize=8.5)
    ax1.set_title("requests 仓库 issue 年度新增量与关闭率（2011–2026）")
    return _save(fig, out_dir / "fig01_yearly_trend.png")


def fig02_monthly_trend(results: dict, out_dir: Path) -> Path:
    rows = results["monthly"]
    months = [r["month"] for r in rows]
    counts = [r["count"] for r in rows]
    x = np.arange(len(months))

    fig, ax = plt.subplots(figsize=(9.5, 4.0))
    ax.plot(x, counts, color=PALETTE["primary"], linewidth=1.2, alpha=0.9)
    # 12 个月移动平均
    window = 12
    if len(counts) >= window:
        ma = np.convolve(counts, np.ones(window) / window, mode="valid")
        ax.plot(x[window - 1:], ma, color=PALETTE["accent"], linewidth=2.2, label="12 个月移动平均")
    tick_idx = [i for i, m in enumerate(months) if m.endswith("-01")]
    ax.set_xticks(tick_idx)
    ax.set_xticklabels([months[i][:4] for i in tick_idx], rotation=45, fontsize=8)
    ax.set_ylabel("新增 issue 数 / 月")
    ax.set_xlabel("年月")
    ax.grid(axis="y", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8.5)
    ax.set_title("issue 月度新增量变化趋势")
    return _save(fig, out_dir / "fig02_monthly_trend.png")


def fig03_resolution_overview(issues: list[Issue], results: dict, out_dir: Path) -> Path:
    buckets = results["resolution"]["buckets"]
    labels = [b["bucket"] for b in buckets]
    counts = [b["count"] for b in buckets]
    shares = [b["share"] for b in buckets]

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), gridspec_kw={"width_ratios": [1.05, 1]})
    ax = axes[0]
    bars = ax.bar(labels, counts, color=PALETTE["primary"])
    ax.set_title("关闭耗时区间分布")
    ax.set_ylabel("issue 数")
    ax.tick_params(axis="x", rotation=30, labelsize=8.5)
    for b, c, s in zip(bars, counts, shares):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{s:.1f}%", ha="center",
                va="bottom", fontsize=8)
    ax.grid(axis="y", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)

    ax = axes[1]
    days = sorted(
        x.resolution_days for x in issues
        if (not x.is_open) and x.resolution_days is not None and x.resolution_days > 0
    )
    if days:
        y = np.arange(1, len(days) + 1) / len(days) * 100
        ax.plot(days, y, color=PALETTE["secondary"], linewidth=2)
        ax.set_xscale("log")
        ax.set_xlabel("关闭耗时（天，对数坐标）")
        ax.set_ylabel("累计占比（%）")
        ax.set_title("关闭耗时 ECDF 曲线")
        for q, txt in [(50, "中位数"), (90, "P90")]:
            v = float(np.percentile(days, q))
            ax.axvline(v, color=PALETTE["neutral"], linestyle="--", linewidth=1)
            ax.text(v * 1.08, q - 12, f"{txt} {v:.1f} 天", fontsize=8, color="#444444")
        ax.grid(color=PALETTE["grid"], linewidth=0.8)
    fig.suptitle("已关闭 issue 的解决时长分布", y=1.02)
    return _save(fig, out_dir / "fig03_resolution_overview.png")


def fig04_resolution_by_year(results: dict, out_dir: Path) -> Path:
    rows = [r for r in results["yearly"] if r["median_resolution_days"] is not None]
    years = [str(r["year"]) for r in rows]
    med = [r["median_resolution_days"] for r in rows]
    within30 = [r["pct_within_30d"] for r in rows]

    fig, ax1 = plt.subplots(figsize=(9, 4.3))
    ax1.bar(years, med, color=PALETTE["light"], label="关闭耗时中位数（天）")
    for i, v in enumerate(med):
        ax1.text(i, v + max(med) * 0.02, f"{v:.0f}", ha="center", va="bottom", fontsize=7.5)
    ax1.set_ylabel("中位关闭耗时（天）")
    ax1.set_xlabel("创建年份")
    ax1.grid(axis="y", color=PALETTE["grid"], linewidth=0.8)
    ax1.set_axisbelow(True)

    ax2 = ax1.twinx()
    ax2.plot(years, within30, color=PALETTE["accent"], marker="o", linewidth=1.8,
             label="30 天内关闭占比（%）")
    ax2.set_ylabel("30 天内关闭占比（%）")
    ax2.set_ylim(0, 105)
    ax2.spines["right"].set_visible(True)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right", frameon=False, fontsize=8.5)
    ax1.set_title("各年份 issue 关闭效率对比")
    return _save(fig, out_dir / "fig04_resolution_by_year.png")


def fig05_label_distribution(results: dict, out_dir: Path) -> Path:
    rows = results["labels"]["top_labels"][:12][::-1]
    labels = [r["label"] for r in rows]
    counts = [r["count"] for r in rows]
    shares = [r["share"] for r in rows]

    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    bars = ax.barh(labels, counts, color=PALETTE["primary"])
    for b, c, s in zip(bars, counts, shares):
        ax.text(b.get_width() + max(counts) * 0.012, b.get_y() + b.get_height() / 2,
                f"{c}（{s:.1f}%）", va="center", fontsize=8)
    ax.set_xlabel("issue 数")
    ax.set_xlim(0, max(counts) * 1.22)
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("高频标签分布（Top 12）")
    return _save(fig, out_dir / "fig05_label_distribution.png")


def fig06_template_coverage(results: dict, out_dir: Path) -> Path:
    fields = results["text"]["template_fields"]
    names = [f["field"] for f in fields]
    shares = [f["share"] for f in fields]
    dist = results["text"]["template_field_count_dist"]

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.0), gridspec_kw={"width_ratios": [1.25, 1]})
    ax = axes[0]
    bars = ax.bar(names, shares, color=PALETTE["secondary"])
    for b, s in zip(bars, shares):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1, f"{s:.1f}%",
                ha="center", va="bottom", fontsize=8)
    ax.set_ylim(0, 100)
    ax.set_ylabel("包含该字段的 issue 占比（%）")
    ax.tick_params(axis="x", rotation=20, labelsize=8.5)
    ax.grid(axis="y", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("官方模板字段覆盖率")

    ax = axes[1]
    keys = [str(k) for k in range(6)]
    # dist 的键在内存中为 int、从 JSON 读回时为 str，这里两者都兼容
    vals = [dist.get(k, dist.get(str(k), 0)) for k in range(6)]
    ax.bar(keys, vals, color=PALETTE["accent"])
    for i, v in enumerate(vals):
        ax.text(i, v, str(v), ha="center", va="bottom", fontsize=8)
    ax.set_xlabel("命中的模板字段数")
    ax.set_ylabel("issue 数")
    ax.set_title("模板字段完整度分布")
    ax.grid(axis="y", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    fig.suptitle("Bug 报告模板填写情况", y=1.03)
    return _save(fig, out_dir / "fig06_template_coverage.png")


def fig07_topic_distribution(results: dict, out_dir: Path) -> Path:
    rows = sorted(
        [r for r in results["text"]["topics"] if r["count"] > 0],
        key=lambda r: r["count"],
    )
    names = [r["topic"] for r in rows]
    counts = [r["count"] for r in rows]
    shares = [r["share"] for r in rows]

    fig, ax = plt.subplots(figsize=(8.8, 5.4))
    bars = ax.barh(names, counts, color=PALETTE["secondary"])
    for b, c, s in zip(bars, counts, shares):
        ax.text(b.get_width() + max(counts) * 0.012, b.get_y() + b.get_height() / 2,
                f"{c}（{s:.1f}%）", va="center", fontsize=7.8)
    ax.set_xlabel("命中该主题的 issue 数（可多选）")
    ax.set_xlim(0, max(counts) * 1.25)
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("基于关键词的 issue 主题分布")
    return _save(fig, out_dir / "fig07_topic_distribution.png")


def fig08_weekday_hour_heatmap(results: dict, out_dir: Path) -> Path:
    data = np.array(results["weekday_hour"]["heatmap"])
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

    fig, ax = plt.subplots(figsize=(10.5, 3.8))
    im = ax.imshow(data, aspect="auto", cmap="YlGnBu")
    ax.set_yticks(range(7))
    ax.set_yticklabels(weekdays)
    ax.set_xticks(range(0, 24, 2))
    ax.set_xticklabels([f"{h}:00" for h in range(0, 24, 2)], fontsize=8)
    ax.set_xlabel("提交时刻（UTC+8）")
    cbar = fig.colorbar(im, ax=ax, pad=0.015)
    cbar.set_label("issue 数", fontsize=8.5)
    ax.set_title("issue 提交时间的星期×小时热力分布（UTC+8）")
    return _save(fig, out_dir / "fig08_weekday_hour_heatmap.png")


def fig09_version_distribution(results: dict, out_dir: Path) -> Path:
    rows = results["text"]["top_versions"][:12][::-1]
    names = [r["version"] for r in rows]
    counts = [r["count"] for r in rows]

    fig, ax = plt.subplots(figsize=(8.4, 4.4))
    bars = ax.barh(names, counts, color=PALETTE["accent"])
    for b, c in zip(bars, counts):
        ax.text(b.get_width() + max(counts) * 0.015, b.get_y() + b.get_height() / 2,
                str(c), va="center", fontsize=8)
    ax.set_xlabel("提及该版本的 issue 数")
    ax.set_xlim(0, max(counts) * 1.18)
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("正文/标题中显式提及的 requests 版本分布（Top 12）")
    return _save(fig, out_dir / "fig09_version_distribution.png")


def fig10_reporter_structure(results: dict, out_dir: Path) -> Path:
    assoc = results["reporters"]["author_association"]
    top_authors = results["reporters"]["top10_authors"]

    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.2), gridspec_kw={"width_ratios": [1, 1.25]})
    ax = axes[0]
    items = sorted(assoc.items(), key=lambda kv: kv[1], reverse=True)[:5]
    labels = [k for k, _ in items]
    vals = [v for _, v in items]
    ax.pie(vals, labels=labels, autopct="%1.1f%%", startangle=90,
           colors=[PALETTE["primary"], PALETTE["secondary"], PALETTE["accent"],
                   PALETTE["neutral"], PALETTE["light"]],
           textprops={"fontsize": 8})
    ax.set_title("提交者身份构成")

    ax = axes[1]
    authors = [a["author"] for a in top_authors][::-1]
    counts = [a["count"] for a in top_authors][::-1]
    ax.barh(authors, counts, color=PALETTE["primary"])
    for i, v in enumerate(counts):
        ax.text(v + max(counts) * 0.01, i, str(v), va="center", fontsize=8)
    ax.set_xlabel("提交 issue 数")
    ax.set_xlim(0, max(counts) * 1.15)
    ax.tick_params(axis="y", labelsize=8)
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("提交 issue 最多的作者（Top 10）")
    fig.suptitle("提交者结构与核心贡献者", y=1.03)
    return _save(fig, out_dir / "fig10_reporter_structure.png")


def fig11_open_age(results: dict, out_dir: Path) -> Path:
    rows = results["open_age"]["buckets"]
    names = [r["bucket"] for r in rows]
    counts = [r["count"] for r in rows]
    shares = [r["share"] for r in rows]

    fig, ax = plt.subplots(figsize=(8.2, 3.9))
    bars = ax.bar(names, counts, color=PALETTE["danger"])
    for b, c, s in zip(bars, counts, shares):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + max(counts) * 0.015,
                f"{c}（{s:.1f}%）", ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("仍处于 open 的 issue 数")
    ax.set_xlabel("已开启时长")
    ax.set_ylim(0, max(counts) * 1.2 if counts else 1)
    ax.grid(axis="y", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("未关闭（open）issue 的存续时长分布")
    return _save(fig, out_dir / "fig11_open_age.png")


def fig12_comments(results: dict, out_dir: Path) -> Path:
    rows = results["comments"]["buckets"]
    names = [r["bucket"] for r in rows]
    counts = [r["count"] for r in rows]
    shares = [r["share"] for r in rows]

    fig, ax = plt.subplots(figsize=(8.2, 3.9))
    bars = ax.bar(names, counts, color=PALETTE["primary"])
    for b, c, s in zip(bars, counts, shares):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + max(counts) * 0.015,
                f"{c}（{s:.1f}%）", ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("issue 数")
    ax.set_xlabel("评论条数")
    ax.set_ylim(0, max(counts) * 1.2 if counts else 1)
    ax.grid(axis="y", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title("issue 评论互动量分布")
    return _save(fig, out_dir / "fig12_comments.png")


def fig00_architecture(out_dir: Path, test_count: int | None = None) -> Path:
    """系统总体架构图（纵向流程图）。"""
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

    fig, ax = plt.subplots(figsize=(7.6, 9.0))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")

    boxes = [
        (9.28, "数据源：GitHub REST API\npsf/requests 仓库 issue（含 PR）", "#DCE9F5"),
        (8.18, "采集层 collect.py\n分页 100 条 / 并发 / 重试 / 断点续传", "#CFE3F2"),
        (7.08, "原始数据 requests_issues_raw.json.gz\n75 页响应合并为单个压缩包", "#E8F1E4"),
        (5.98, "清洗层 clean.py\n解析时间 / 去重 / 剔除 PR", "#CFE3F2"),
        (4.88, "存储层 requests_issues.db（表 issues）\n同时导出 requests_issues.csv", "#F6E7CE"),
        (3.78, "统计分析 analyze.py\n时间 / 生命周期 / 标签 / 文本 / 互动 / 提交者", "#CFE3F2"),
        (2.68, "程序分析: ast + libcst 静态 / z3 符号\n+ dynamic_trace: sys.settrace + pysnooper 动态", "#E7DFF2"),
        (1.58, "可视化 charts.py（15 张图）\n+ 报告生成 build_report.py → Word", "#E8F1E4"),
    ]
    h = 0.72
    for y, text, color in boxes:
        ax.add_patch(
            FancyBboxPatch((0.7, y - h / 2), 8.6, h,
                           boxstyle="round,pad=0.04,rounding_size=0.12",
                           linewidth=1.1, edgecolor="#4A6B82", facecolor=color)
        )
        ax.text(5.0, y, text, ha="center", va="center", fontsize=9.3, color="#1F2D38")
        if y > 1.58:
            ax.add_patch(FancyArrowPatch((5.0, y - h / 2 - 0.02), (5.0, y - 1.10 + h / 2 + 0.02),
                                         arrowstyle="-|>", mutation_scale=12,
                                         linewidth=1.2, color="#4A6B82"))

    # 测试模块
    ax.add_patch(
        FancyBboxPatch((5.9, 0.16), 3.9, 0.55,
                       boxstyle="round,pad=0.04,rounding_size=0.1",
                       linewidth=1.0, edgecolor="#8A6D3B", facecolor="#FBF1DE",
                       linestyle="--")
    )
    label = f"tests/ 单元测试：unittest {test_count} 项" if test_count else "tests/ 单元测试：unittest"
    ax.text(7.85, 0.435, label, ha="center", va="center", fontsize=8.2, color="#5A4520")
    ax.text(0.8, 0.435, "代码量：src/ 15 个模块", ha="left", va="center", fontsize=8.0, color="#5A6B78")
    ax.set_title("requests Bug 报告分析系统总体架构", fontsize=12.5, pad=6)
    return _save(fig, out_dir / "fig00_architecture.png")


def fig13_code_analysis(code_results: dict, trace_results: dict, out_dir: Path) -> Path:
    """程序分析图：左为 ast 静态异常抛出点（按模块），右为 settrace 动态调用次数（按场景与模块）。"""
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), gridspec_kw={"width_ratios": [1, 1.15]})

    # 左：静态分析——各模块 raise 抛出点
    ax = axes[0]
    rows = sorted(code_results["raise_by_module"], key=lambda r: r["raise_sites"])
    names = [r["module"] for r in rows]
    counts = [r["raise_sites"] for r in rows]
    bars = ax.barh(names, counts, color=PALETTE["primary"])
    for b, c in zip(bars, counts):
        ax.text(b.get_width() + max(counts) * 0.015, b.get_y() + b.get_height() / 2,
                str(c), va="center", fontsize=8.5)
    ax.set_xlabel("raise 异常抛出点数量")
    ax.set_xlim(0, max(counts) * 1.18 if counts else 1)
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    total = code_results["summary"]["raise_sites"]
    ax.set_title(f"静态分析（ast）：{total} 个 raise 的模块分布")

    # 右：动态追踪——各场景调用次数按模块堆叠
    ax = axes[1]
    scenarios = trace_results["scenarios"]
    totals_by_module: dict[str, int] = {}
    for s in scenarios:
        for m, c in s["module_calls"].items():
            totals_by_module[m] = totals_by_module.get(m, 0) + c
    top_modules = [m for m, _ in sorted(totals_by_module.items(), key=lambda kv: kv[1], reverse=True)[:6]]
    ylabels = [s["name"].split("（")[0].replace(" 并调用 raise_for_status", "+raise_for_status") for s in scenarios]
    colors = [PALETTE["primary"], PALETTE["secondary"], PALETTE["accent"],
              PALETTE["light"], PALETTE["neutral"], PALETTE["danger"], "#9B8AC4"]
    left = np.zeros(len(scenarios))
    for i, m in enumerate(top_modules):
        vals = np.array([s["module_calls"].get(m, 0) for s in scenarios], dtype=float)
        ax.barh(ylabels, vals, left=left, color=colors[i % len(colors)], label=m)
        left += vals
    rest = np.array([sum(v for k, v in s["module_calls"].items() if k not in top_modules) for s in scenarios], dtype=float)
    if rest.sum() > 0:
        ax.barh(ylabels, rest, left=left, color="#C9D2D8", label="其他模块")
        left += rest
    for i, s in enumerate(scenarios):
        ax.text(left[i] + max(left) * 0.012, i, f"{int(left[i])} 次", va="center", fontsize=8.3)
    ax.set_xlabel("进入 requests 包内部的函数调用次数")
    ax.set_xlim(0, max(left) * 1.18 if len(left) and max(left) > 0 else 1)
    ax.invert_yaxis()
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(ncol=4, fontsize=7.2, frameon=False, loc="lower center", bbox_to_anchor=(0.45, -0.42))
    ax.set_title("动态追踪（sys.settrace）：各场景调用次数与模块构成")

    fig.suptitle("requests 源码静态分析与动态追踪结果", y=1.02)
    fig.tight_layout()
    fig.savefig(out_dir / "fig13_code_analysis.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_dir / "fig13_code_analysis.png"


_Z3_SHORT = {
    "P1": "P1 可达 MissingSchema",
    "P2": "P2 含冒号不抛 MissingSchema",
    "P3": "P3 无冒号不抛 InvalidURL",
    "P4": "P4 两种异常互斥",
    "P5": "P5 非 HTTP 提前返回隔离",
    "P6": "P6 可达 invalid label",
    "P7": "P7 正常 URL 通过",
    "P8": "P8 五条路径划分完备",
    "S1": "S1 '*' 通配不生效",
    "S2": "S2 前导点写法等价",
    "S3": "S3 相似域名不误匹配",
    "S4": "S4 修复后 '*' 恒匹配",
    "S5": "S5 修复前存在反例",
}


def fig14_toolchain_analysis(
    libcst_results: dict,
    symbolic_results: dict,
    trace_results: dict,
    out_dir: Path,
) -> Path:
    """三面板：libcst 公共 API 面、pysnooper 逐行事件、z3 符号验证结果。"""
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.9),
                             gridspec_kw={"width_ratios": [0.95, 1.0, 1.3]})

    # 左：libcst——各模块公开 API 项数 Top9
    ax = axes[0]
    rows = sorted(libcst_results["module_api"], key=lambda r: r["public_items"], reverse=True)[:9]
    rows = list(reversed(rows))
    names = [r["module"] for r in rows]
    vals = [r["public_items"] for r in rows]
    bars = ax.barh(names, vals, color=PALETTE["secondary"])
    for b, v in zip(bars, vals):
        ax.text(b.get_width() + max(vals) * 0.015, b.get_y() + b.get_height() / 2,
                str(v), va="center", fontsize=8.0)
    ax.set_xlim(0, max(vals) * 1.22 if vals else 1)
    ax.set_xlabel("公开函数 / 类 / 方法数量")
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    s = libcst_results["summary"]
    ax.set_title(f"libcst 公共 API 面（__all__ 导出 {s['public_api_exported']} 项）", fontsize=10.2)
    ax.text(
        0.98, 0.05,
        f"CST 节点 {s['cst_nodes']:,} · 7/7 项与 ast 一致",
        transform=ax.transAxes, ha="right", va="bottom", fontsize=7.6,
        color="#44586A", bbox=dict(boxstyle="round,pad=0.25", facecolor="#F2F6F9", edgecolor="#C9D6E0"),
    )

    # 中：pysnooper——4 场景的逐行事件构成
    ax = axes[1]
    p = trace_results["pysnooper"]
    scenarios = p["scenarios"]
    labels = ["成功 200", "404 + raise_for_status", "非法 URL", "连接被拒"]
    kinds = ["call", "line", "return", "exception"]
    kind_colors = [PALETTE["primary"], PALETTE["light"], PALETTE["secondary"], PALETTE["danger"]]
    left = np.zeros(len(scenarios))
    for kind, color in zip(kinds, kind_colors):
        vals = np.array([sum(t["events"][kind] for t in sc["targets"]) for sc in scenarios], dtype=float)
        ax.barh(labels, vals, left=left, color=color, label=kind)
        left += vals
    for i in range(len(scenarios)):
        ax.text(left[i] + max(left) * 0.015, i, f"{int(left[i])}", va="center", fontsize=8.3)
    ax.set_xlim(0, max(left) * 1.18 if len(left) and max(left) > 0 else 1)
    ax.invert_yaxis()
    ax.set_xlabel("pysnooper 日志事件数（3 个关键函数合计）")
    ax.grid(axis="x", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(ncol=4, fontsize=7.4, frameon=False, loc="lower center", bbox_to_anchor=(0.45, -0.42))
    ax.set_title(f"pysnooper 逐行追踪（{p['summary']['total_events']} 个事件）", fontsize=10.2)

    # 右：z3——13 条性质验证结果
    ax = axes[2]
    checks = symbolic_results["prepare_url"]["checks"] + symbolic_results["no_proxy"]["checks"]
    y = np.arange(len(checks))
    colors = [PALETTE["accent"] if c["result"] == "sat" else PALETTE["primary"] for c in checks]
    ax.barh(y, [1.0] * len(checks), color=colors, height=0.72)
    for i, c in enumerate(checks):
        ax.text(0.5, i, c["result"].upper(), ha="center", va="center", color="white", fontsize=7.3)
    ax.set_yticks(y)
    ax.set_yticklabels([_Z3_SHORT.get(c["id"], c["id"]) for c in checks], fontsize=7.3)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.0)
    ax.set_xticks([])
    for spine in ("left", "bottom"):
        ax.spines[spine].set_visible(False)
    ax.tick_params(axis="y", length=0)
    sy = symbolic_results["summary"]
    ax.set_title(f"z3 符号验证（{sy['verified']}/{sy['total']} 条通过）", fontsize=10.2)
    from matplotlib.patches import Patch
    ax.legend(
        handles=[Patch(facecolor=PALETTE["accent"], label="SAT：路径可达 / 存在反例"),
                 Patch(facecolor=PALETTE["primary"], label="UNSAT：不变式成立 / 已证明")],
        fontsize=7.2, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.24), ncol=1,
    )

    fig.suptitle("libcst 公共 API 分析、pysnooper 逐行追踪与 z3 符号验证结果", y=1.02, fontsize=12.0)
    fig.tight_layout()
    fig.savefig(out_dir / "fig14_toolchain_analysis.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_dir / "fig14_toolchain_analysis.png"


def generate_all_charts(
    issues: list[Issue],
    results: dict,
    out_dir: Path = FIGURES_DIR,
    code_results: dict | None = None,
    trace_results: dict | None = None,
    libcst_results: dict | None = None,
    symbolic_results: dict | None = None,
    test_count: int | None = None,
) -> list[Path]:
    """生成架构图 + 12 张统计图 +（可选）2 张程序分析图，返回文件路径列表。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [
        fig00_architecture(out_dir, test_count=test_count),
        fig01_yearly_trend(results, out_dir),
        fig02_monthly_trend(results, out_dir),
        fig03_resolution_overview(issues, results, out_dir),
        fig04_resolution_by_year(results, out_dir),
        fig05_label_distribution(results, out_dir),
        fig06_template_coverage(results, out_dir),
        fig07_topic_distribution(results, out_dir),
        fig08_weekday_hour_heatmap(results, out_dir),
        fig09_version_distribution(results, out_dir),
        fig10_reporter_structure(results, out_dir),
        fig11_open_age(results, out_dir),
        fig12_comments(results, out_dir),
    ]
    if code_results is not None and trace_results is not None:
        paths.append(fig13_code_analysis(code_results, trace_results, out_dir))
    if libcst_results is not None and symbolic_results is not None and trace_results is not None:
        paths.append(fig14_toolchain_analysis(libcst_results, symbolic_results, trace_results, out_dir))
    return paths