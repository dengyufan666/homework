"""一键流水线：原始 JSON → 清洗 → SQLite(requests_issues.db) → 统计分析 → 程序静态/动态/符号分析 → 图表。

用法：
    python -m src.pipeline
    python -m src.pipeline --skip-charts
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

from .analyze import analyze_issues, save_results
from .charts import generate_all_charts
from .clean import export_issues_csv, load_raw_items, parse_raw_issue
from .code_analysis import analyze_source, save_code_analysis
from .config import DATA_DIR, DB_PATH, FIGURES_DIR, PROJECT_ROOT, RAW_DIR, RESULTS_DIR
from .database import count_issues, save_issues
from .dynamic_trace import save_dynamic_trace, trace_requests_scenarios
from .libcst_analysis import analyze_with_libcst, save_libcst_analysis
from .symbolic_analysis import analyze_symbolic, save_symbolic_analysis


def count_test_cases(tests_dir: Path | None = None) -> int:
    """统计 tests/ 目录中 test_ 开头的测试方法数量（用于架构图标注）。"""
    tests_dir = tests_dir or (PROJECT_ROOT / "tests")
    n = 0
    for path in sorted(tests_dir.glob("test_*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        n += len(re.findall(r"^\s*def test_", text, flags=re.MULTILINE))
    return n


def run_pipeline(skip_charts: bool = False) -> dict:
    t0 = time.time()
    raw_items = load_raw_items(RAW_DIR)
    if not raw_items:
        raise FileNotFoundError(f"未找到原始数据，请先运行 python -m src.collect：{RAW_DIR}")

    parsed = [parse_raw_issue(x) for x in raw_items]
    pr_count = sum(1 for x in parsed if x.is_pr)
    issues = [x for x in parsed if not x.is_pr]
    print(f"[1/6] 读取原始条目 {len(raw_items)} 条：issue {len(issues)} / PR {pr_count}")

    # 入库 + 导出 CSV
    save_issues(DB_PATH, issues, reset=True)
    assert count_issues(DB_PATH) == len(issues)
    export_issues_csv(issues, DATA_DIR / "requests_issues.csv")
    print(f"[2/6] 已写入 SQLite：{DB_PATH}（表 issues，{len(issues)} 行）")

    # 统计分析
    results = analyze_issues(issues, pr_count=pr_count)
    paths = save_results(results, RESULTS_DIR)
    print(f"[3/6] 统计结果已保存：{paths['json']}")

    # 程序静态分析（ast + libcst）、符号分析（z3）与动态追踪（sys.settrace + pysnooper）
    code_results = analyze_source()
    code_path = save_code_analysis(code_results)
    libcst_results = analyze_with_libcst(ast_result=code_results)
    libcst_path = save_libcst_analysis(libcst_results)
    symbolic_results = analyze_symbolic()
    symbolic_path = save_symbolic_analysis(symbolic_results)
    trace_results = trace_requests_scenarios()
    trace_path = save_dynamic_trace(trace_results)
    s = code_results["summary"]
    t = trace_results["summary"]
    lc = libcst_results["summary"]
    sy = symbolic_results["summary"]
    print(
        f"[4/6] 程序分析完成：ast {s['files']} 个源文件 / {s['raise_sites']} 个 raise / {s['functions']} 个函数；"
        f"libcst {lc['cst_nodes']} 个 CST 节点 / {lc['public_api_exported']} 项公共导出（与 ast 一致={libcst_results['cross_check']['all_match']}）；"
        f"z3 {sy['verified']}/{sy['total']} 条性质验证通过；动态 4 场景调用 {t['total_calls']} 次 / "
        f"pysnooper 日志 {trace_results['pysnooper']['summary']['logs_written']} 个 → "
        f"{code_path.name}, {libcst_path.name}, {symbolic_path.name}, {trace_path.name}"
    )

    # 图表
    if not skip_charts:
        figs = generate_all_charts(
            issues,
            results,
            FIGURES_DIR,
            code_results=code_results,
            trace_results=trace_results,
            libcst_results=libcst_results,
            symbolic_results=symbolic_results,
            test_count=count_test_cases(),
        )
        print(f"[5/6] 已生成 {len(figs)} 张图表：{FIGURES_DIR}")
    else:
        print("[5/6] 已跳过图表生成")

    print(f"[6/6] 流水线完成，用时 {time.time() - t0:.1f}s")
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="requests bug 报告分析流水线")
    parser.add_argument("--skip-charts", action="store_true")
    args = parser.parse_args(argv)
    run_pipeline(skip_charts=args.skip_charts)
    return 0


if __name__ == "__main__":
    sys.exit(main())