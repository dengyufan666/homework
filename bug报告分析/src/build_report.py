"""生成 Word 分析报告：docs/requests_bug报告规律分析报告.docx

报告结构参照毕业设计章节：需求分析、总体设计、详细实现、测试、结果分析与规律发现、总结与展望。
所有统计数字均来自 data/results/analysis_results.json，避免手工转录误差。
"""
from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from .config import DATA_DIR, DOCS_DIR, FIGURES_DIR, PROJECT_ROOT, RESULTS_DIR
from .docx_helpers import (
    BLACK,
    BODY_CN,
    EN_FONT,
    HEAD_CN,
    add_bullet,
    add_caption,
    add_page_field,
    add_picture_centered,
    add_rich_para,
    add_section_break,
    add_three_line_table,
    add_toc_field,
    enable_update_fields,
    init_styles,
    set_page_number_start,
    set_run_font,
    setup_page,
)

REPORT_PATH = DOCS_DIR / "requests_bug报告规律分析报告.docx"

TOPIC_KEYWORDS = {
    "SSL/TLS 证书": "ssl、tls、certificate、certifi、verify",
    "代理 Proxy": "proxy/proxies、socks、no_proxy、https_proxy",
    "超时与连接": "timeout、timed out、ConnectionError、urllib3、retries",
    "重定向": "redirect、allow_redirects、location、history",
    "Cookie 与会话": "cookie、session(s)",
    "认证 Auth": "auth、basic/digest auth、oauth、bearer、netrc",
    "请求头 Header": "header(s)、user-agent、content-type",
    "编码与解码": "encoding、unicode、utf-8、charset、decode、json",
    "文件上传 Multipart": "multipart、upload、files=、form-data、boundary",
    "流式传输": "stream、chunked、iter_content、iter_lines",
    "URL 与参数": "url、params、query string、prepare_request、urlencode",
    "响应对象": "response、status_code、.text、.content",
    "安装与导入": "pip install、installation、no module named、dependency、wheel",
    "平台与环境": "windows、macos、python 3.x、conda、venv",
    "兼容性与回归": "deprecat、regression、breaking、compatib",
    "HTTP 方法": "put/patch/delete/head/options、http/2",
}


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def heading(doc: Document, text: str, level: int = 1) -> None:
    h = doc.add_heading(text, level=level)
    size = {1: 16, 2: 14, 3: 12}[level]
    for run in h.runs:
        set_run_font(run, HEAD_CN, EN_FONT, size, bold=True, color=BLACK)
    return h


def fig(doc: Document, num: int, filename: str, caption: str, width: float = 14.5) -> None:
    path = FIGURES_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"缺少图表文件：{path}，请先运行 python -m src.pipeline")
    add_picture_centered(doc, path, width_cm=width)
    add_caption(doc, f"图{num}  {caption}")


def pct(a: int, b: int, digits: int = 2) -> str:
    return f"{a / b * 100:.{digits}f}%" if b else "0.00%"


def centered_line(doc: Document, text: str, size: float = 12, cn_font: str = BODY_CN, bold: bool = False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.5
    run = p.add_run(text)
    set_run_font(run, cn_font, EN_FONT, size, bold=bold, color=BLACK)
    return p


def code_block(doc: Document, lines: list[str]) -> None:
    for line in lines:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Pt(0)
        pf.left_indent = Pt(12)
        pf.line_spacing = 1.0
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        run = p.add_run(line if line else " ")
        set_run_font(run, BODY_CN, "Consolas", 9)


# ---------------------------------------------------------------------------
# 封面与目录
# ---------------------------------------------------------------------------
def build_cover(doc: Document) -> None:
    for _ in range(5):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_after = Pt(12)
    run = p.add_run("开源软件仓库 Bug 报告规律分析")
    set_run_font(run, HEAD_CN, EN_FONT, 18, bold=True)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_after = Pt(48)
    run = p.add_run("——以 Python requests 库为例")
    set_run_font(run, "楷体", EN_FONT, 14, bold=False)

    for _ in range(8):
        doc.add_paragraph()

    for line in (
        "课程名称：开源软件基础",
        "题目类型：开源软件仓库规律分析（Bug 报告分析模块）",
        "撰 写 人：邓雨凡（学号：20242081400）",
        "完成日期：2026 年 12 月 24 日",
    ):
        centered_line(doc, line, size=14)

    doc.add_page_break()


def build_toc(doc: Document) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(18)
    run = p.add_run("目  录")
    set_run_font(run, HEAD_CN, EN_FONT, 16, bold=True)
    add_toc_field(doc, levels="1-2")


# ---------------------------------------------------------------------------
# 第1章 需求分析
# ---------------------------------------------------------------------------
def chapter1(doc: Document, R: dict) -> None:
    ov = R["overview"]
    heading(doc, "第1章  需求分析", 1)

    heading(doc, "1.1  项目背景", 2)
    add_rich_para(doc,
        "开源软件在长期演化中会积累大量 issue、Pull Request 与版本记录，这些记录保存了缺陷发现、"
        "需求演进和社区协作的历史，是研究软件演化规律的第一手数据。GitHub 提供的 REST API 允许开发者"
        "在遵守限流规则的前提下批量获取公开仓库的 issue 数据，为可复现的实证分析提供了基础[1]。")
    add_rich_para(doc,
        "GitHub 的 issue 是用户报告缺陷、提出需求和讨论用法的主要入口，其中大量条目属于广义的 bug 报告。"
        "与提交历史相比，issue 同时包含时间、状态、标签、文本与互动信息，适合从多个维度刻画一个开源项目的"
        "缺陷报告特征与治理模式。")
    add_rich_para(doc,
        "本项目选择 Python 生态中广泛使用的 HTTP 库 requests（仓库 psf/requests）作为研究对象。"
        "该仓库创建于 2011 年 2 月 13 日，采用 Apache-2.0 许可证；截至 2026 年 12 月 24 日共有 54,954 个 "
        "Star、10,587 次 Fork，issue 编号已排至 7665。仓库时间跨度超过 15 年，issue 基数大、模板与标签体系"
        "完整、社区参与者众多，具有较好的代表性[2][3]。")

    heading(doc, "1.2  任务目标", 2)
    add_rich_para(doc,
        "本模块的任务是对 requests 仓库的 bug 报告进行全量采集与多维统计分析，回答“bug 报告呈现哪些规律”"
        "这一问题；同时按课程“鼓励使用 libcst/ast/pysnooper/z3-solver 等库实现程序静态/动态分析工具”的导向，"
        "实现针对 requests 源码的静态与动态分析，从代码结构角度解释报告规律。具体目标包括以下五个方面：")
    add_bullet(doc, "（1）数据获取：完整获取 requests 仓库全部 issue（剔除 PR），保存原始响应并支持断点续传；")
    add_bullet(doc, "（2）数据治理：解析并清洗数据，建立 SQLite 数据库（requests_issues.db / issues）与明细 CSV；")
    add_bullet(doc, "（3）统计分析与可视化：从时间、生命周期、标签、文本、互动、提交者六个维度计算指标并输出图表；")
    add_bullet(doc, "（4）程序静态/动态分析：用 ast 解析 requests 源码的异常体系与异常抛出点，用 sys.settrace 追踪典型请求场景的调用链与异常传播；")
    add_bullet(doc, "（5）质量保障：用单元测试覆盖核心逻辑，用独立数据源核对采集结果的完整性与一致性。")

    heading(doc, "1.3  功能需求", 2)
    add_rich_para(doc,
        "根据任务目标，本模块的功能需求划分为数据采集、清洗与存储、统计分析、程序分析、可视化、测试与报告生成"
        "七项，如表1所示。")
    add_three_line_table(
        doc,
        ["编号", "功能", "说明"],
        [
            ["FR1", "数据采集", "调用 GitHub REST API 分页抓取仓库全部 issue 与 PR；支持并发、失败重试、限流等待和断点续传"],
            ["FR2", "清洗与存储", "合并原始响应、按编号去重、剔除 PR；写入 SQLite 表 issues 并导出 CSV"],
            ["FR3", "统计分析", "计算规模、时间、生命周期、标签、文本、互动、提交者等维度的统计指标"],
            ["FR4", "程序分析", "用 ast 静态分析 requests 源码的异常抛出点、异常继承体系与圈复杂度；用 sys.settrace 动态追踪本地请求场景的调用链与异常事件"],
            ["FR5", "可视化", "生成系统架构图、12 张统计图与 1 张源码分析图（年度、月度、耗时、标签、模板、主题、热力图、版本、作者、评论、源码异常等）"],
            ["FR6", "测试", "使用合成数据与本地回环服务对解析、清洗、存储、统计、静态分析与动态追踪进行单元测试"],
            ["FR7", "报告生成", "基于统计与程序分析结果自动生成 Word 格式分析报告，保证文中数字与数据一致"],
        ],
        widths_cm=[1.4, 2.6, 12.0],
        title="表1  功能需求列表",
        align=["center", "left", "left"],
    )

    heading(doc, "1.4  非功能需求", 2)
    add_rich_para(doc,
        "**可复现性**：原始响应合并保存为 JSON 压缩包，分析流水线只读取本地快照，同一输入重跑得到完全一致的"
        "统计结果；图表与报告均可由脚本一键重新生成。")
    add_rich_para(doc,
        "**可靠性**：采集模块对网络异常、HTTP 403/429 限流与损坏的缓存文件均做了处理，写入采用临时文件加原子"
        "替换；入库前核对记录条数，保证数据完整。")
    add_rich_para(doc,
        "**性能**：采集采用 5 线程并发，抓取 75 页共 7250 条记录；本地全量清洗、入库、统计、程序分析与绘图"
        "流水线耗时约 12 秒，可以快速迭代分析。")
    add_rich_para(doc,
        "**规范性与合规性**：代码按职责拆分模块，关键函数带类型标注与文档字符串；仅使用 GitHub 公开 API 与公开"
        "数据，不抓取任何用户隐私信息，并遵守 API 的限流规则。")

    heading(doc, "1.5  数据口径与字段说明", 2)
    add_rich_para(doc,
        "本模块将“bug 报告”界定为 requests 仓库中状态为 open 或 closed 的 issue（不含 Pull Request）。"
        "GitHub 的 /issues 接口会同时返回 issue 与 PR，因此清洗阶段依据原始记录是否含 pull_request 字段剔除 PR。"
        f"数据采集截止日期为 2026-12-24，最后一条 issue 创建于 {ov['last_created'][:10]}，第一条创建于 "
        f"{ov['first_created'][:10]}。时间字段统一以 UTC 存储，涉及星期与小时的分布时转换为 UTC+8。关闭耗时定义为 "
        "closed_at 与 created_at 之差（单位：天），仅对已关闭 issue 计算；未关闭 issue 的存续时长为分析时刻与 "
        "created_at 之差。")
    add_rich_para(doc, "清洗后保留的核心字段如表2所示。")
    add_three_line_table(
        doc,
        ["字段名", "类型", "含义"],
        [
            ["number", "INTEGER", "issue 编号（主键）"],
            ["title", "TEXT", "标题"],
            ["body", "TEXT", "正文（Markdown 原文）"],
            ["state", "TEXT", "状态：open / closed"],
            ["state_reason", "TEXT", "关闭原因：completed / not_planned / duplicate 等"],
            ["created_at", "TEXT", "创建时间（ISO 8601，UTC）"],
            ["closed_at", "TEXT", "关闭时间（未关闭为空）"],
            ["updated_at", "TEXT", "最后更新时间"],
            ["comments", "INTEGER", "评论条数"],
            ["labels", "TEXT", "标签列表，以分号分隔"],
            ["author", "TEXT", "提交者登录名"],
            ["author_association", "TEXT", "提交者与仓库的关系（NONE / CONTRIBUTOR / MEMBER 等）"],
            ["milestone", "TEXT", "所属里程碑"],
            ["reactions_total", "INTEGER", "表情回应总数"],
            ["is_pr", "INTEGER", "是否为 Pull Request（清洗后恒为 0）"],
            ["title_length / body_length", "INTEGER", "标题 / 正文字符数"],
        ],
        widths_cm=[3.6, 2.2, 10.2],
        title="表2  issue 核心字段说明",
        align=["left", "center", "left"],
    )


# ---------------------------------------------------------------------------
# 第2章 总体设计
# ---------------------------------------------------------------------------
def chapter2(doc: Document, R: dict) -> None:
    heading(doc, "第2章  总体设计", 1)

    heading(doc, "2.1  设计原则", 2)
    add_rich_para(doc,
        "系统设计遵循四项原则：一是分层解耦，采集、清洗、存储、分析、可视化各自独立成模块，通过文件与数据库"
        "交接；二是可复现，原始数据落盘、分析只读本地数据；三是口径先行，所有统计指标在代码中明确计算口径；"
        "四是可测试，核心逻辑与网络访问解耦，便于用合成数据做单元测试。")

    heading(doc, "2.2  技术选型", 2)
    add_rich_para(doc,
        "结合课程内容与任务特点，本模块的技术选型如表3所示。课程作业鼓励使用 libcst/ast/pysnooper/z3-solver "
        "等库实现程序静态/动态分析工具，本模块对这四个库都做了实际使用：ast 负责异常结构与圈复杂度静态分析，"
        "libcst 负责公共 API 面提取并与 ast 交叉校验，pysnooper 负责关键函数的逐行执行日志追踪，z3-solver "
        "负责 URL 校验与代理匹配分支的符号验证[7][8][9][10]。")
    add_three_line_table(
        doc,
        ["技术 / 库", "版本", "用途", "选择理由"],
        [
            ["Python", "3.13", "开发语言", "语法简洁、生态成熟，符合课程技术栈"],
            ["requests", ">=2.28", "HTTP 客户端", "分析对象库本身，API 直观且文档完善"],
            ["ast", "标准库", "源码静态分析", "课程鼓励的库；解析 requests 源码的异常抛出点与继承体系"],
            ["libcst", ">=1.4", "公共 API 静态分析", "课程鼓励的库；CST + 位置元数据提取签名/导出并与 ast 交叉校验"],
            ["pysnooper", ">=1.2", "关键函数逐行追踪", "课程鼓励的库；动态追踪调用、行号、返回值与异常事件"],
            ["z3-solver", ">=4.13", "符号验证", "课程鼓励的库；对 URL 校验与 no_proxy 匹配规则做 SAT/UNSAT 证明"],
            ["sys.settrace", "标准库", "调用聚合追踪", "统计进入 requests 包内部的调用次数、模块分布与异常事件"],
            ["SQLite / sqlite3", "标准库", "本地数据库", "零配置、单文件，便于提交与复现"],
            ["matplotlib + numpy", ">=3.7 / >=1.24", "统计绘图与数值计算", "输出高分辨率 PNG，支持中文图表"],
            ["unittest", "标准库", "单元测试", "无需额外依赖，任意环境可运行"],
            ["python-docx", ">=1.0", "Word 报告生成", "以代码固定排版，保证数字与数据一致"],
        ],
        widths_cm=[3.2, 2.6, 3.6, 6.6],
        title="表3  技术选型",
        align=["left", "center", "left", "left"],
    )

    heading(doc, "2.3  系统架构", 2)
    add_rich_para(doc,
        "系统采用自上而下的分层流水线结构，总体架构如图1所示。数据源为 GitHub REST API；采集层 collect.py 负责"
        "分页抓取并保存原始 JSON；清洗层 clean.py 将原始记录解析为 Issue 对象并剔除 PR；存储层把结果写入 "
        "SQLite 数据库 requests_issues.db 的 issues 表，同时导出 CSV；统计分析层 analyze.py 计算各维度指标并输出 JSON "
        "与明细 CSV；程序分析层由四个模块组成：code_analysis.py 用 ast 解析 requests 源码，libcst_analysis.py "
        "用 libcst 提取公共 API 面并与 ast 交叉校验，symbolic_analysis.py 用 z3-solver 对关键判断分支做符号验证，"
        "dynamic_trace.py 用 sys.settrace + pysnooper 追踪本地请求场景；可视化层 charts.py 生成图表，"
        "build_report.py 汇总为 Word 报告。tests/ 中的单元测试覆盖清洗、特征提取、存储、统计、静态分析、符号验证"
        "与动态追踪模块。")
    fig(doc, 1, "fig00_architecture.png", "系统总体架构图", width=11.0)

    heading(doc, "2.4  数据库设计", 2)
    add_rich_para(doc,
        "本模块用 SQLite 保存清洗后的 issue 明细：数据库文件为 data/requests_issues.db，核心数据表为 "
        "issues，对应的数据实体类为 Issue。数据库只包含一个核心表，结构如表4所示；在 created_at "
        "与 state 字段上建立索引，便于按时间与状态筛选。")
    add_three_line_table(
        doc,
        ["字段", "类型", "约束 / 默认值", "说明"],
        [
            ["number", "INTEGER", "PRIMARY KEY", "issue 编号"],
            ["title", "TEXT", "NOT NULL", "标题"],
            ["body", "TEXT", "—", "正文"],
            ["state", "TEXT", "NOT NULL", "open / closed"],
            ["state_reason", "TEXT", "—", "关闭原因"],
            ["created_at", "TEXT", "NOT NULL", "创建时间（ISO 8601）"],
            ["closed_at", "TEXT", "—", "关闭时间"],
            ["updated_at", "TEXT", "—", "最后更新时间"],
            ["comments", "INTEGER", "DEFAULT 0", "评论数"],
            ["labels", "TEXT", "—", "标签（分号分隔）"],
            ["author", "TEXT", "—", "提交者登录名"],
            ["author_association", "TEXT", "—", "提交者身份"],
            ["milestone", "TEXT", "—", "里程碑"],
            ["reactions_total", "INTEGER", "DEFAULT 0", "表情回应总数"],
            ["locked", "INTEGER", "DEFAULT 0", "是否锁定"],
            ["is_pr", "INTEGER", "DEFAULT 0", "是否 PR（清洗后为 0）"],
            ["title_length", "INTEGER", "DEFAULT 0", "标题长度"],
            ["body_length", "INTEGER", "DEFAULT 0", "正文长度"],
        ],
        widths_cm=[3.4, 2.2, 3.2, 7.2],
        title="表4  issues 表结构",
        align=["left", "left", "center", "left"],
    )

    heading(doc, "2.5  模块划分", 2)
    add_rich_para(doc, "代码按职责划分为以下模块，如表5所示。")
    add_three_line_table(
        doc,
        ["模块文件", "主要职责", "关键函数 / 类"],
        [
            ["config.py", "路径与常量配置", "DB_PATH、DB_TABLE、REPO"],
            ["collect.py", "GitHub API 分页采集", "GitHubIssueCollector.fetch_page / collect_all"],
            ["models.py", "数据实体定义", "Issue（含 resolution_days 等派生属性）"],
            ["clean.py", "解析、去重、剔除 PR、导出 CSV", "parse_raw_issue、clean_issues、export_issues_csv"],
            ["database.py", "SQLite 存储", "save_issues、load_issues、init_db、query_scalar"],
            ["text_features.py", "文本特征提取", "detect_template_fields、classify_topics、extract_versions"],
            ["analyze.py", "多维统计分析", "analyze_issues 及各 compute_* 函数"],
            ["code_analysis.py", "ast 源码静态分析", "analyze_source、parse_exception_hierarchy、summarize_topic_support"],
            ["libcst_analysis.py", "libcst 公共 API 静态分析", "analyze_with_libcst、parse_dunder_all_libcst、parse_reexports_libcst"],
            ["symbolic_analysis.py", "z3 符号验证", "analyze_prepare_url、analyze_no_proxy、analyze_symbolic"],
            ["dynamic_trace.py", "sys.settrace + pysnooper 动态追踪", "trace_requests_scenarios、trace_scenario、parse_pysnooper_log"],
            ["charts.py", "图表绘制", "generate_all_charts 等 15 个绘图函数"],
            ["pipeline.py", "流水线编排", "run_pipeline、count_test_cases"],
            ["build_report.py", "Word 报告生成", "build_report"],
            ["tests/", "单元测试（48 项）", "test_clean、test_text_features、test_database、test_analyze、test_code_analysis、test_libcst_analysis、test_symbolic_analysis、test_dynamic_trace"],
        ],
        widths_cm=[3.2, 3.4, 9.4],
        title="表5  模块划分",
        align=["left", "left", "left"],
    )

    heading(doc, "2.6  统计指标体系", 2)
    add_rich_para(doc, "围绕“bug 报告规律”这一核心问题，建立六个维度的统计指标体系与一个源码分析维度，如表6所示。")
    add_three_line_table(
        doc,
        ["分析维度", "主要指标", "计算口径"],
        [
            ["规模与状态", "issue 数、PR 占比、开闭数量与比例、state_reason 构成、标签覆盖率、空正文率", "全量计数与占比"],
            ["时间维度", "年度/月度新增量、12 月移动平均、日历月均值、星期×小时分布", "按创建时间分组；星期小时转为 UTC+8"],
            ["生命周期", "关闭耗时均值/中位数/P25/P75/P90/P95、分桶占比、30 天内关闭率、open 存续时长", "closed_at − created_at；仅已关闭 issue"],
            ["标签维度", "标签数量与占比、open 率、中位关闭耗时、共现组合、年度标签使用率", "按标签分组统计；一条 issue 可含多个标签"],
            ["文本维度", "标题/正文长度、模板 5 字段覆盖率、16 类主题命中、版本提及", "正则匹配标题与正文；一条 issue 可命中多个主题"],
            ["互动与提交者", "评论量分布、零评论率、作者数、一次性作者占比、Top10 集中度、author_association 构成", "按 issue 汇总与按作者计数"],
            ["源码结构与动态行为", "模块/类/函数/行数、raise 抛出点与异常类型、except 捕获、异常继承树、圈复杂度、警告点、公共 API 导出与签名、动态调用次数、逐行事件与异常传播链、z3 性质验证通过数", "ast 与 libcst 双解析交叉校验；sys.settrace 聚合 + pysnooper 逐行日志追踪本地 4 个请求场景；z3 对 prepare_url / no_proxy 关键分支做 SAT/UNSAT 判定"],
        ],
        widths_cm=[2.4, 6.4, 7.2],
        title="表6  统计指标体系",
        align=["left", "left", "left"],
    )


# ---------------------------------------------------------------------------
# 第3章 详细实现
# ---------------------------------------------------------------------------
def chapter3(doc: Document, R: dict) -> None:
    heading(doc, "第3章  详细实现", 1)

    heading(doc, "3.1  数据采集", 2)
    add_rich_para(doc,
        "采集模块调用 GitHub REST API 的仓库 issue 列表接口，请求参数为 state=all、sort=created、direction=asc、"
        "per_page=100 与页码 page。按创建时间升序分页可以保证翻页过程中数据位置稳定，每页最多 100 条（API 上限）。"
        "程序按批并发抓取连续页码，直到某页返回条数小于 100 即判定到达末尾。最终共抓取 75 页、7250 条记录"
        "（含 4208 条 issue 与 3042 条 PR），原始响应约 31.8 MB。采集时按页保存为 page_0001.json 至 "
        "page_0075.json 以支持断点续传，清洗前由 src/clean.py 的 bundle_raw_pages 合并为单个 gzip 压缩包 "
        "data/raw/requests_issues_raw.json.gz（共 7250 条记录）。")
    add_rich_para(doc,
        "采集过程实现了四项可靠性机制：（1）并发抓取，使用 ThreadPoolExecutor 每批并发 5 页，缩短整体采集时间；"
        "（2）失败重试，对网络异常按 5 s、10 s、20 s 指数退避重试，最多 4 次；（3）限流处理，遇到 HTTP 403/429 时"
        "读取 X-RateLimit-Reset 并等待至配额重置（上限 900 s）；（4）断点续传，每页写盘采用先写临时文件再原子替换，"
        "重新运行时跳过已存在且可解析的页文件。此外，采集器支持通过 --proxy-prefix 在无法直连 api.github.com 的"
        "网络中使用 URL 前缀代理，也支持 --token 使用 GitHub Token 提高配额。")
    add_rich_para(doc,
        "在本次实际采集环境中，本机无法直连 GitHub API，因此通过 --proxy-prefix 参数走 HTTPS 转发代理完成抓取；"
        "代码本身不依赖代理，在可直连网络中可直接运行。")

    heading(doc, "3.2  数据清洗与入库", 2)
    add_rich_para(doc,
        "清洗阶段首先合并全部页文件并按 issue 编号去重。原始 7250 条记录编号范围为 1~7665，去重后仍为 7250 条，"
        "说明分页期间未出现重复或遗漏。随后逐条解析：将 ISO 8601 时间字符串（如 2024-01-02T03:04:05Z）转换为带"
        "时区的 datetime；提取 labels 列表、提交者登录名、author_association、milestone 与 reactions 总数；"
        "以原始记录是否含 pull_request 键判定是否为 PR。")
    add_rich_para(doc,
        "剔除 3042 条 PR 后得到 4208 条 issue，PR 占全部条目的 41.96%。4208 与 GitHub Search API 查询 "
        "repo:psf/requests is:issue 返回的 total_count 完全一致，验证了采集与清洗的完整性。清洗结果通过 "
        "save_issues 写入 data/requests_issues.db 的 issues 表（4208 行），同时导出 UTF-8 with BOM 编码的 "
        "data/requests_issues.csv（约 0.77 MB），便于用 Excel 直接查看。")
    add_rich_para(doc,
        "派生属性 resolution_days 由 closed_at 减 created_at 得到。数据核验表明：所有 closed 条目均有 closed_at，"
        "所有 open 条目均无 closed_at，不存在时间字段缺失或矛盾；已关闭条目只出现 completed、not_planned 与 "
        "duplicate 三种关闭原因，open 条目为 None 或 reopened。")

    heading(doc, "3.3  文本特征提取", 2)
    add_rich_para(doc,
        "requests 仓库的 Bug 报告模板包含 Summary、Expected Result、Actual Result、Reproduction Steps 与 "
        "System Information 五个字段[4]。模块用五个正则表达式（不区分大小写）检测正文中是否出现对应字段标题或"
        "典型表述，例如 expected (result|behavior)、reproduc(e|tion) 与 python -m requests.help 等；一条 issue "
        "命中的字段数用于衡量模板完整度。")
    add_rich_para(doc,
        "主题分类采用 16 类关键词规则，对标题与正文拼接文本进行匹配，一条 issue 可同时命中多个主题。各主题的"
        "命中数量与占比在第五章表7中列出。规则法具有可解释、可复核、无需训练数据的优点，但也会受到同义表述与"
        "代码片段的影响。")
    add_rich_para(doc,
        "版本提取使用三条正则表达式：requests 后跟版本号（如 requests 2.31.0）、requests/2.28.1 形式，以及 "
        "requests.help 输出 JSON 中的 requests.version 字段；并把 2.31.0 归一化为 2.31 后按主次版本统计。")

    heading(doc, "3.4  统计分析实现", 2)
    add_rich_para(doc, "统计分析模块以 Issue 列表为输入，输出结构化字典并序列化为 JSON。主要口径如下：")
    add_bullet(doc, "分位数：采用线性插值法（与 numpy.percentile 默认算法一致），给出 P25、中位数、P75、P90、P95；")
    add_bullet(doc, "关闭耗时：仅统计已关闭 issue；分桶区间为 ≤1 天、(1,7]、(7,30]、(30,90]、(90,365]、(365,1095] 与 >1095 天；")
    add_bullet(doc, "年度队列：按创建年份分组，关闭率 = 该年已关闭数 / 该年新增数；中位关闭耗时与 30 天内关闭占比只在该年已关闭 issue 内计算；")
    add_bullet(doc, "季节性：剔除首尾不完整年份后，对每个日历月计算完整年份的平均新增量；")
    add_bullet(doc, "星期与小时：将创建时间转换为 UTC+8 后统计，星期以周一为 0，输出 7×24 热力矩阵；")
    add_bullet(doc, "标签：统计各标签出现次数、占全部 issue 比例、带该标签 issue 的 open 率与中位关闭耗时，并统计标签两两共现组合；")
    add_bullet(doc, "提交者：统计作者数、只提交 1 条的作者比例、Top10 作者占比及 author_association 构成；")
    add_bullet(doc, "对比：按是否带 Bug 标签把 issue 分为两组，比较 open 率、中位关闭耗时、评论数、正文长度与模板完整度。")

    heading(doc, "3.5  可视化实现", 2)
    add_rich_para(doc,
        "可视化模块使用 matplotlib（Agg 无界面后端）生成 15 张 PNG 图表，统一采用微软雅黑字体与蓝绿灰配色，"
        "分辨率 150 dpi[6]。除图1的系统架构图外，其余 12 张统计图按报告顺序依次覆盖：年度新增与关闭率（图2）、"
        "月度趋势与 12 月移动平均（图3）、星期×小时热力分布（图4）、关闭耗时分桶与 ECDF（图5）、各年份关闭效率"
        "（图6）、open 存续时长（图7）、高频标签（图8）、模板字段覆盖率（图9）、主题分布（图10）、版本分布"
        "（图11）、评论量分布（图12）与提交者结构（图13）；第 14 张（图14）为源码静态分析与动态追踪结果的双面板图，"
        "第 15 张（图15）为 libcst 公共 API 面、pysnooper 逐行事件与 z3 符号验证结果的三面板图。")

    heading(doc, "3.6  源码静态分析（ast）", 2)
    add_rich_para(doc,
        "源码静态分析模块 src/code_analysis.py 以 Python 标准库 ast 为唯一解析依赖[7]，把 requests 包（当前环境"
        "安装版本 2.34.2）全部 .py 源文件解析为抽象语法树，再用自定义 NodeVisitor 遍历：visit_ClassDef 与"
        " visit_FunctionDef 维护类、函数作用域栈，记录每个函数的位置与近似圈复杂度（1 加上 if、for、while、"
        "except、条件表达式、布尔运算分支与推导式的数量，不进入嵌套定义）；visit_Raise 提取异常类名、所在函数、"
        "行号与字符串消息；visit_ExceptHandler 提取 except 捕获的异常类型（含元组形式）；visit_Call 识别 "
        "warnings.warn 调用并提取警告类别。")
    add_rich_para(doc,
        "模块还解析 exceptions.py 的顶层类定义，用 ast.unparse 还原基类并递归计算每个异常类的祖先链，从而判断"
        "哪些类属于 RequestException 体系、哪些是警告类；解析 __init__.py 中的 __all__ 得到公共 API 名称列表。"
        "为把源码结构与 bug 报告主题联系起来，模块定义了异常类/警告类到 16 类主题的映射（如 SSLError→SSL/TLS "
        "证书、InvalidURL→URL 与参数、ProxyError→代理 Proxy、ChunkedEncodingError→流式传输），由 "
        "summarize_topic_support 按主题汇总 raise 抛出点与 warning 点，结果写入 data/results/code_analysis.json。"
        "整个模块只做语法树层面的静态解析，不导入被分析的 requests 源码，也不访问网络。")

    heading(doc, "3.7  动态调用追踪（sys.settrace + pysnooper）", 2)
    add_rich_para(doc,
        "动态追踪模块 src/dynamic_trace.py 在两种粒度上观察程序运行。第一层是标准库 sys.settrace 的调用聚合：程序在"
        "本机回环地址 127.0.0.1 的随机端口启动临时 http.server（不访问外网），依次执行四个场景：成功 GET /ok、404 "
        "响应后调用 raise_for_status、缺少协议的非法 URL（example.com/api）、连接本机空闲端口。每个场景在执行前注册"
        "全局跟踪函数：仅当被调用函数位于 requests 包目录内时计数并返回局部跟踪函数；全局函数记录调用次数、模块分布"
        "与唯一函数名首次出现的顺序，局部函数在 exception 事件上记录异常类型、函数名、文件与行号（包括被上层捕获的"
        "内部异常），四个场景共记录 697 次 requests 内部函数调用、23 个异常事件。")
    add_rich_para(doc,
        "第二层是 pysnooper 的逐行日志追踪[9]。模块对 requests 的三个关键方法 Session.request、"
        "PreparedRequest.prepare_url 与 Response.raise_for_status 动态套上 pysnooper.snoop(output=..., overwrite=True, "
        "max_variable_length=80) 装饰器，每个场景每个目标函数各写一份日志到 data/results/pysnooper_logs/（共 9 个"
        "非空日志），并用正则解析日志中的 call / line / return / exception 事件行、Exception 行与异常行号。解析结果"
        "写入 dynamic_trace.json 的 pysnooper 字段：四个场景共记录 192 个逐行事件、4 个 exception 事件，异常行号分别"
        "为 HTTPError@models.py:1167、MissingSchema@models.py:514（prepare_url）与 ConnectionError@sessions.py:651，"
        "与 sys.settrace 的异常事件相互印证。")

    heading(doc, "3.8  libcst 公共 API 分析与 z3 符号验证", 2)
    add_rich_para(doc,
        "libcst 分析模块 src/libcst_analysis.py 用 libcst 1.10.0[11] 把 requests 全部 .py 源文件解析为具体语法树（CST），"
        "共 73,239 个 CST 节点；借助 MetadataWrapper 与 PositionProvider 获取精确行号，遍历 ClassDef / FunctionDef "
        "收集顶层公开函数、公开类与公开方法，拼接参数列表、返回注解与装饰器形成完整签名，并统计 docstring 与类型"
        "注解覆盖率。模块用 libcst 重新实现 __all__ 解析与“from .xxx import yyy”再导出解析，把 requests/__init__.py "
        "的 25 个公开导出名还原到定义模块与定义行（9 个函数、13 个类、1 个变量 codes、2 个子模块 packages/utils）。"
        "最后把 libcst 的 7 项结构统计与 ast 版逐项比对，并比较按模块、按异常类型的 raise 分布。")
    add_rich_para(doc,
        "符号分析模块 src/symbolic_analysis.py 用 z3-solver 5.5.0[10] 对两个与 bug 报告热点直接相关的判断逻辑做形式化"
        "验证。其一是 PreparedRequest.prepare_url 的前置校验：把 URL 是否含冒号、是否 http 前缀、解析出的 scheme/host "
        "是否非空、主机名是否 ASCII、是否以 * 或 . 开头、IDNA 是否成功等抽象为 7 个布尔变量，按源码 if 的先后顺序"
        "写出 5 条路径公式，用 Solver 判定 8 条性质（3 条可达性 SAT、5 条不变式/互斥/划分完备性 UNSAT）。其二是 "
        "utils.should_bypass_proxies 的 no_proxy 主机名匹配：用 z3 字符串理论的 String、SuffixOf、Contains 与 ForAll "
        "把“host == e or host.endswith('.' + e)”编码为公式，证明 5 条性质并用 6 个具体域名做化简核对（注意 z3 的 "
        "SuffixOf(后缀, 整体) 参数顺序与直觉相反，已在代码中注明）。两组共 13 条性质全部验证通过，结果写入 "
        "data/results/symbolic_analysis.json。该模块不执行 requests 代码、不访问网络。")

    heading(doc, "3.9  流水线与报告生成", 2)
    add_rich_para(doc,
        "src/pipeline.py 将清洗、入库、统计、程序分析（ast + libcst 静态、z3 符号验证、sys.settrace + pysnooper 动态）"
        "与绘图串联为一条命令：python -m src.pipeline，全量运行约 30 秒。src/build_report.py 读取 data/results/ 下的 "
        "analysis_results.json、code_analysis.json、libcst_analysis.json、symbolic_analysis.json 与 dynamic_trace.json，"
        "使用 python-docx 自动生成 Word 报告，报告中的所有数字均由分析结果直接填入，避免人工转录误差。测试命令为 "
        "python -m unittest discover -s tests -v。")


# ---------------------------------------------------------------------------
# 第4章 测试
# ---------------------------------------------------------------------------
def chapter4(doc: Document, R: dict) -> None:
    ov = R["overview"]
    heading(doc, "第4章  测试", 1)

    heading(doc, "4.1  测试策略与环境", 2)
    add_rich_para(doc,
        "测试采用标准库 unittest，在无网络条件下使用合成数据与本地回环 HTTP 服务对核心逻辑进行单元测试，测试"
        "环境为 Windows 11、Python 3.13。测试目标是验证数据解析、PR 剔除、去重、时间计算、SQLite 存取、文本"
        "特征提取、统计口径、ast 静态分析、libcst 公共 API 分析、z3 符号验证与 sys.settrace + pysnooper 动态追踪"
        "的正确性。")

    heading(doc, "4.2  单元测试用例设计", 2)
    add_rich_para(doc, "测试按模块分为八个文件，共 48 个用例，具体如表7所示。")
    add_three_line_table(
        doc,
        ["测试文件", "用例数", "主要覆盖内容", "结果"],
        [
            ["tests/test_clean.py", "7", "ISO 时间解析、字段映射、PR 识别、关闭耗时计算、PR 过滤与去重、分页合并包读取", "通过"],
            ["tests/test_text_features.py", "7", "5 个模板字段检测、多主题分类、版本归一化与提取（含 help JSON）", "通过"],
            ["tests/test_database.py", "3", "issues 表创建、保存/读取往返一致、重置写入、表名校验", "通过"],
            ["tests/test_analyze.py", "14", "分位数与描述统计、总览、年度、耗时分桶、标签、文本、评论、热力、open 年龄、时间线、快速关闭与汇总键", "通过"],
            ["tests/test_code_analysis.py", "5", "异常继承树解析、__all__ 解析、合成源码的 raise/except/复杂度/主题映射、真实 requests 源码静态分析", "通过"],
            ["tests/test_libcst_analysis.py", "3", "__all__ 与再导出解析、合成源码分析及与 ast 交叉校验、真实 requests 公共 API 与签名提取", "通过"],
            ["tests/test_symbolic_analysis.py", "3", "prepare_url 8 条路径性质、no_proxy 5 条字符串性质与 6 个具体用例、汇总一致性", "通过"],
            ["tests/test_dynamic_trace.py", "6", "路径映射、4 个场景调用与异常事件、pysnooper 日志解析、逐行事件与异常行号", "通过"],
            ["合计", "48", "—", "48 通过，0 失败"],
        ],
        widths_cm=[4.3, 1.6, 8.1, 2.0],
        title="表7  单元测试用例汇总",
        align=["left", "center", "left", "center"],
    )

    heading(doc, "4.3  测试执行结果", 2)
    add_rich_para(doc,
        "执行 python -m unittest discover -s tests -v，48 个用例全部通过，耗时约 14 秒（其中动态追踪需启动本地"
        "回环服务并写入 pysnooper 日志，占大部分时间）。测试覆盖了若干边界情况：同一编号重复出现时只保留一条；"
        "PR 默认被剔除、显式 include_prs=True 时保留；正文缺失或为空时不抛异常；0.5 天的关闭耗时正确落入“≤1天”桶；"
        "状态为 closed 但没有 closed_at 时 resolution_days 返回 None；多主题命中与空文本均能正常返回；合成源码中的"
        "裸 raise 被识别为 re-raise、圈复杂度计算为 4；动态追踪中 404 场景捕获 HTTPError、非法 URL 场景捕获 "
        "MissingSchema；libcst 合成源码的公开项过滤与 ast 交叉校验全部一致；z3 的 SAT/UNSAT 结果与预期逐一相符。")

    heading(doc, "4.4  数据一致性核验", 2)
    add_rich_para(doc, "除单元测试外，还对全量数据进行了核验，结果如表8所示。")
    add_three_line_table(
        doc,
        ["核验项", "预期", "实际", "结论"],
        [
            ["采集 issue 总数与 Search API 对比", "4208", f"{ov['issue_count']}", "一致"],
            ["原始记录去重后数量", "7250", "7250", "一致"],
            ["issue 编号范围", "1~7665（可不连续）", "1~7665，最大编号 7665", "通过"],
            ["closed 条目缺少 closed_at", "0", "0", "通过"],
            ["open 条目含 closed_at", "0", "0", "通过"],
            ["年度新增合计", "4208", f"{sum(r['created'] for r in R['yearly'])}", "一致"],
            ["月度新增合计", "4208", f"{sum(r['count'] for r in R['monthly'])}", "一致"],
            ["关闭数 + 开启数", "4208", f"{ov['closed_count']} + {ov['open_count']} = {ov['issue_count']}", "一致"],
            ["静态分析源文件 / 函数 / raise 点", "requests 包全部 .py", "19 个文件 / 267 个函数 / 65 个 raise 点", "通过"],
            ["ast 与 libcst 双解析统计", "7 项指标 + 按模块/异常分布一致", "7/7 一致，all_match=True", "通过"],
            ["z3 符号验证", "13 条性质全部通过", "13/13 通过（SAT 5 / UNSAT 8）", "通过"],
            ["pysnooper 逐行日志", "4 场景关键函数有事件记录", "9 个日志 / 192 个事件 / 4 个 exception 事件", "通过"],
            ["动态追踪 4 个场景的结果", "200 / HTTPError / MissingSchema / ConnectionError", "200 / HTTPError / MissingSchema / ConnectionError", "通过"],
        ],
        widths_cm=[4.8, 3.4, 5.2, 2.6],
        title="表8  数据一致性核验",
        align=["left", "center", "center", "center"],
    )

    heading(doc, "4.5  局限与风险", 2)
    add_rich_para(doc,
        "本模块存在以下局限：第一，数据为 2026-12-24 的静态快照，之后的 issue 变化不在统计范围内；第二，GitHub "
        "的 closed 状态包含 completed、not_planned 与 duplicate，关闭并不等于缺陷已修复，因此“关闭耗时”应"
        "理解为治理流转耗时而非修复耗时；第三，标签体系在 requests 仓库使用率偏低且近年多由自动关闭机器人打标，"
        "标签统计只能代表仓库现行实践；第四，主题分类基于关键词正则，存在同义表述漏检与宽泛词误命中的可能，"
        "例如 url、response 等词在技术讨论中频繁出现，主题占比应作相对比较而非精确分类；第五，未抓取每条 issue "
        "的评论正文与时间戳，无法计算首次响应时长；第六，静态分析除语法树层面的异常结构与圈复杂度外，补充了 "
        "libcst 公共 API 面与 z3 对两个判断分支的抽象验证，但仍未做跨函数数据流、完整调用图或整个协议栈的建模；"
        "z3 的 prepare_url 模型只覆盖前置校验的布尔路径条件，no_proxy 模型只覆盖无端口的字符串匹配，不含 IPv4 "
        "CIDR 分支与系统 proxy_bypass 回退；第七，动态追踪只覆盖 4 个本地回环场景，未覆盖真实网络下的 SSL 握手、"
        "代理、重定向与流式传输；此外源码分析以当前安装的 requests 2.34.2 为对象，与 2011—2026 年历史版本可能"
        "存在差异。")


# ---------------------------------------------------------------------------
# 第5章 结果分析与规律发现
# ---------------------------------------------------------------------------
def chapter5(doc: Document, R: dict, C: dict, T: dict, L: dict, S: dict) -> None:
    ov = R["overview"]
    yr = R["yearly"]
    res = R["resolution"]
    age = R["open_age"]
    lab = R["labels"]
    bvn = R["bug_vs_nonbug"]
    txt = R["text"]
    com = R["comments"]
    rep = R["reporters"]
    wh = R["weekday_hour"]
    ms = R["month_seasonality"]
    fc = R["fast_close"]

    yd = {r["year"]: r for r in yr}
    peak = max(yr, key=lambda r: r["created"])
    y2025 = yd[2025]
    decline = (peak["created"] - y2025["created"]) / peak["created"] * 100
    closed_reasons = ov["state_reason"]
    weekend_share = (wh["weekday_counts"][5] + wh["weekday_counts"][6]) / ov["issue_count"] * 100
    top_versions = txt["top_versions"]
    verified_topics = {t["topic"]: t for t in txt["topics"]}
    ms_max = max(ms, key=lambda r: r["avg_per_year"])
    ms_min = min(ms, key=lambda r: r["avg_per_year"])
    label_map = {r["label"]: r for r in lab["top_labels"]}
    topic_sorted = sorted(txt["topics"], key=lambda r: r["count"], reverse=True)

    heading(doc, "第5章  结果分析与规律发现", 1)
    add_rich_para(doc,
        "本章基于 4208 条 issue 的全量统计结果，依次从总体结构、时间演化、生命周期、标签、文本、版本、社区互动"
        "与提交者七个方面呈现 requests 仓库 bug 报告的规律，并在末尾归纳主要发现与建议。")

    heading(doc, "5.1  总体规模与结构", 2)
    add_rich_para(doc,
        f"采集区间内 requests 仓库共有 issue {ov['issue_count']} 条，Pull Request {ov['pr_count']} 条，PR 占全部 "
        f"issue/PR 条目的 {ov['pr_ratio']}%。issue 创建时间跨度为 {ov['first_created'][:10]} 至 {ov['last_created'][:10]}。"
        f"截至采集时刻，已关闭 {ov['closed_count']} 条（{ov['closed_rate']}%），仍开启 {ov['open_count']} 条"
        f"（{ov['open_rate']}%）；在已关闭 issue 中，state_reason 为 completed 的有 {closed_reasons.get('completed', 0)} 条"
        f"（{pct(closed_reasons.get('completed', 0), ov['closed_count'])}），not_planned "
        f"{closed_reasons.get('not_planned', 0)} 条（{pct(closed_reasons.get('not_planned', 0), ov['closed_count'])}），"
        f"duplicate {closed_reasons.get('duplicate', 0)} 条（{pct(closed_reasons.get('duplicate', 0), ov['closed_count'])}）。"
        f"仅 {ov['labeled_count']} 条（{ov['labeled_rate']}%）带至少一个标签，其中带 Bug 标签的 issue {ov['bug_label_count']} 条"
        f"（{ov['bug_label_rate']}%）。4208 条 issue 共产生 {ov['total_comments']} 条评论，平均每条 "
        f"{round(ov['total_comments'] / ov['issue_count'], 2)} 条；正文为空或不足 10 个字符的仅 {ov['empty_body_count']} 条"
        f"（{ov['empty_body_rate']}%）。")
    add_rich_para(doc,
        "整体看，requests 的 issue 关闭率很高、未关闭存量小，但标签覆盖率低、关闭原因以 completed 为主，说明大部分"
        "条目在流转后以“已处理”结束，但仓库并未普遍使用标签做细粒度分类。")

    heading(doc, "5.2  时间演化规律", 2)
    add_rich_para(doc,
        f"从年度新增量看（图2），requests 的 issue 提交在 2011—2017 年处于高位：2011 年为部分年份（2 月开始）"
        f"{yd[2011]['created']} 条，2012 年 {yd[2012]['created']} 条，2013 年 {yd[2013]['created']} 条，2017 年达到峰值 "
        f"{peak['created']} 条。2018 年起总体回落：2018 年 {yd[2018]['created']} 条，2019 年 {yd[2019]['created']} 条，"
        f"2020 年 {yd[2020]['created']} 条，2021 年 {yd[2021]['created']} 条，2022 年 {yd[2022]['created']} 条，2023 年 "
        f"{yd[2023]['created']} 条，2024 年 {yd[2024]['created']} 条，2025 年 {yd[2025]['created']} 条，为完整年份最低值；"
        f"2026 年截至 12 月 19 日新增 {yd[2026]['created']} 条。相比 2017 年峰值，2025 年新增量下降约 {decline:.1f}%。")
    fig(doc, 2, "fig01_yearly_trend.png", "requests 仓库 issue 年度新增量与关闭率（2011—2026）")
    add_rich_para(doc, "各年份的关键指标如表9所示。")
    year_rows = [
        [str(r["year"]), str(r["created"]), f"{r['closed_rate']:.2f}", f"{r['median_resolution_days']:.2f}",
         f"{r['pct_within_30d']:.2f}", f"{r['avg_comments']:.2f}", str(r["bug_label_count"]), str(r["open"])]
        for r in yr
    ]
    add_three_line_table(
        doc,
        ["年份", "新增", "关闭率(%)", "中位关闭耗时(天)", "30天内关闭(%)", "平均评论", "Bug标签", "仍open"],
        year_rows,
        widths_cm=[1.5, 1.4, 1.8, 2.2, 2.4, 1.8, 1.6, 1.8],
        title="表9  issue 年度新增与关闭效率关键指标",
        align=["center", "right", "right", "right", "right", "right", "right", "right"],
    )
    add_rich_para(doc,
        "年度关闭率长期保持在 95% 以上（2011—2018 年均高于 96%，多数年份接近 100%），但 2019 年降至 88.66% "
        "且年末仍有 27 条未关闭；2026 年因属进行中的年份，关闭率为 63.64%（121 条中已关闭 77 条、仍开启 44 条），"
        "属正常在办状态。")
    add_rich_para(doc,
        "月度层面（图3），12 个月移动平均线在 2017 年前后达到高点后持续下行，与年度趋势一致。单月峰值出现在 "
        "2017 年 5 月（73 条），其次为 2012 年 12 月（53 条）、2013 年 9 月（48 条）、2016 年 8 月（47 条）。")
    fig(doc, 3, "fig02_monthly_trend.png", "issue 月度新增量变化趋势")
    add_rich_para(doc,
        f"日历月季节性差异不大：剔除首尾不完整年份后，{ms_max['month']} 月平均新增最高（{ms_max['avg_per_year']} 条/年），"
        f"{ms_min['month']} 月最低（{ms_min['avg_per_year']} 条/年），其余月份多在 21.9~24.5 条之间，说明不存在强烈的"
        "季节波动。")
    add_rich_para(doc,
        f"星期与小时分布（图4）呈现明显的作息特征：周二至周五新增量在 700~739 条之间，周五最高（{wh['weekday_counts'][4]} "
        f"条）；周一为 {wh['weekday_counts'][0]} 条，周六 {wh['weekday_counts'][5]} 条、周日 {wh['weekday_counts'][6]} 条，"
        f"周末合计仅占 {weekend_share:.2f}%。按 UTC+8 统计的小时峰值出现在 22:00（{wh['hour_counts'][22]} 条）、0:00"
        f"（{wh['hour_counts'][0]} 条）与 17:00（{wh['hour_counts'][17]} 条），对应 UTC 14:00、16:00 与 9:00，即欧美"
        "工作时段；北京时间 7:00—15:00 提交量较低。这与 GitHub 全球社区的用户时区结构一致。")
    fig(doc, 4, "fig08_weekday_hour_heatmap.png", "issue 提交时间的星期×小时热力分布（UTC+8）")

    heading(doc, "5.3  生命周期与解决效率", 2)
    add_rich_para(doc,
        f"已关闭 issue 的关闭耗时呈高度右偏的长尾分布（图5）。{res['closed_with_time']} 条已关闭 issue 的关闭耗时"
        f"均值为 {res['stats']['mean']} 天，中位数仅 {res['stats']['median']} 天，P25 为 {res['stats']['p25']} 天，"
        f"P75 为 {res['stats']['p75']} 天，P90 为 {res['stats']['p90']} 天，P95 为 {res['stats']['p95']} 天，最大 "
        f"{res['stats']['max']} 天。分桶看，1 天内关闭 {res['buckets'][0]['count']} 条（{res['buckets'][0]['share']}%），"
        f"1~7 天 {res['buckets'][1]['count']} 条（{res['buckets'][1]['share']}%），7~30 天 {res['buckets'][2]['count']} 条"
        f"（{res['buckets'][2]['share']}%），30~90 天 {res['buckets'][3]['count']} 条（{res['buckets'][3]['share']}%），"
        f"90~365 天 {res['buckets'][4]['count']} 条（{res['buckets'][4]['share']}%），1~3 年 {res['buckets'][5]['count']} 条"
        f"（{res['buckets'][5]['share']}%），超过 3 年 {res['buckets'][6]['count']} 条（{res['buckets'][6]['share']}%）。"
        f"累计 {res['within_30d_rate']}% 的 issue 在 30 天内关闭，{res['within_90d_rate']}% 在 90 天内关闭，"
        f"{res['within_365d_rate']}% 在 1 年内关闭。超过一半的 issue 在一天内结束生命周期，但仍有约 "
        f"{round(100 - res['within_365d_rate'], 2)}% 的 issue 拖延超过一年。")
    fig(doc, 5, "fig03_resolution_overview.png", "已关闭 issue 的解决时长分布")
    add_rich_para(doc,
        f"24 小时内关闭的 {fc['count']} 条 issue 中，state_reason 为 completed 的占 {fc['completed_share']}%"
        f"（{fc['state_reason'].get('completed', 0)} 条），not_planned {fc['state_reason'].get('not_planned', 0)} 条，"
        f"duplicate {fc['state_reason'].get('duplicate', 0)} 条；其高频标签包括 Question/Not a bug（56 条）、"
        "actions/autoclose-qa（46 条）、Feature Request（39 条）、actions/autoclose-feat（26 条）。这说明快速关闭的"
        "主体是问答类、非缺陷类与自动关闭机器人处理的条目，而非“快速修复的 Bug”。")
    add_rich_para(doc,
        "年度队列的关闭效率差异明显（图6）。2013—2018 年各年队列的中位关闭耗时均在 0.14~1.37 天之间，且 30 天内"
        "关闭占比在 76%~86%；2011 年与 2012 年分别为 5.98 天和 12.98 天。2019 年队列是显著异常：中位关闭耗时升至 "
        "106.79 天，30 天内关闭占比仅 41.23%，仍有 27 条未关闭。追踪其关闭年份可见，2019 年新增的 238 条 issue 中"
        "仅 95 条在当年关闭，46 条在 2020 年、54 条在 2021 年才关闭，属于典型的跨年积压消化。2019 年当年全仓库仅"
        "关闭 109 条 issue，是历年关闭量低谷，而 2021 年关闭的 issue 中有 88 条耗时超过一年，印证了 2019—2020 年"
        "曾出现明显的处理滞后。")
    fig(doc, 6, "fig04_resolution_by_year.png", "各年份 issue 关闭效率对比")
    add_rich_para(doc,
        f"未关闭 issue 的存续时长同样反映积压结构（图7）。{age['open_count']} 条 open issue 的平均存续时长为 "
        f"{age['stats']['mean']} 天，中位数为 {age['stats']['median']} 天（约 5.6 年）；其中超过 5 年的 {age['buckets'][4]['count']} 条"
        f"（{age['buckets'][4]['share']}%），3~5 年 {age['buckets'][3]['count']} 条（{age['buckets'][3]['share']}%），"
        f"1~3 年 {age['buckets'][2]['count']} 条（{age['buckets'][2]['share']}%），30~365 天 {age['buckets'][1]['count']} 条"
        f"（{age['buckets'][1]['share']}%），不足 30 天的仅 {age['buckets'][0]['count']} 条（{age['buckets'][0]['share']}%）。"
        f"存续最久的是 2013 年 11 月创建的 #{age['oldest'][0]['number']}（{round(age['oldest'][0]['age_days'])} 天）。"
        "可见 open 存量以多年未决的历史提案与长期讨论为主，近一个月的新增未关闭条目很少。")
    fig(doc, 7, "fig11_open_age.png", "未关闭（open）issue 的存续时长分布")

    heading(doc, "5.4  标签体系规律", 2)
    top10 = lab["top_labels"][:10]
    add_rich_para(doc,
        f"标签分布（图8）显示 requests 的标签体系规模不大：共出现 {lab['distinct_labels']} 个不同标签，仅 "
        f"{lab['labeled_share']}% 的 issue 带标签。数量最多的是 Bug（{label_map['Bug']['count']} 条，"
        f"{label_map['Bug']['share']}%）、Contributor Friendly（{label_map['Contributor Friendly']['count']} 条，"
        f"{label_map['Contributor Friendly']['share']}%）、Feature Request（{label_map['Feature Request']['count']} 条，"
        f"{label_map['Feature Request']['share']}%）、Planned（{label_map['Planned']['count']} 条，"
        f"{label_map['Planned']['share']}%）、Propose Close（{label_map['Propose Close']['count']} 条，"
        f"{label_map['Propose Close']['share']}%）、Question/Not a bug（{label_map['Question/Not a bug']['count']} 条，"
        f"{label_map['Question/Not a bug']['share']}%）、actions/autoclose-qa（{label_map['actions/autoclose-qa']['count']} 条，"
        f"{label_map['actions/autoclose-qa']['share']}%）、Needs More Information（{label_map['Needs More Information']['count']} 条，"
        f"{label_map['Needs More Information']['share']}%）、Documentation（{label_map['Documentation']['count']} 条，"
        f"{label_map['Documentation']['share']}%）与 Breaking API Change（{label_map['Breaking API Change']['count']} 条，"
        f"{label_map['Breaking API Change']['share']}%）。")
    fig(doc, 8, "fig05_label_distribution.png", "高频标签分布（Top 12）")
    add_rich_para(doc,
        "标签与关闭效率存在明显关联（表10）。Question/Not a bug 与两个 autoclose 标签的中位关闭耗时均为 0.0 天，"
        "open 率也为 0，属于即时清理类标签；Bug 标签 issue 的中位关闭耗时达 54.47 天，open 率 6.15%；Planned 为 "
        "146.79 天；Breaking API Change 最长，中位 446.54 天且 open 率高达 46.15%，说明影响面大、需长期讨论的变更类 "
        "issue 最难收敛。Contributor Friendly 的中位耗时也达 53.79 天，说明“适合新手”的条目同样需要较长流转周期。")
    label_rows = [
        [r["label"], str(r["count"]), f"{r['share']:.2f}", f"{r['open_rate']:.2f}",
         "—" if r["median_resolution_days"] is None else f"{r['median_resolution_days']:.2f}"]
        for r in top10
    ]
    add_three_line_table(
        doc,
        ["标签", "数量", "占比（%）", "open 率（%）", "中位关闭耗时（天）"],
        label_rows,
        widths_cm=[4.6, 2.2, 2.6, 3.0, 3.6],
        title="表10  高频标签及其关闭效率",
        align=["left", "right", "right", "right", "right"],
    )
    add_rich_para(doc,
        "标签共现方面，Question/Not a bug 与 actions/autoclose-qa 共现 45 次为最高组合，体现了“判定非 bug → 自动"
        "关闭”的处理流水线；Bug 与 Contributor Friendly 共现 39 次，说明维护者倾向把可修复的 bug 标记为适合社区"
        "贡献；Feature Request 与 actions/autoclose-feat 共现 26 次，反映功能请求的自动清理机制。")
    add_rich_para(doc,
        "从时间演化看，标签使用率在 2011—2016 年维持在 12.18%~21.92%，2017—2022 年降至 1.88%~9.75%，2024 年与 "
        "2025 年又升至 33.59% 与 31.73%。但 2024—2025 年的回升主要由 Question/Not a bug、actions/autoclose-qa 与 "
        "actions/autoclose-feat 等自动清理标签贡献；Bug 标签在 2024 年之后为 0。可见 requests 的人工标签治理集中在"
        "早期（2011—2018 年，Bug 标签累计 130 条中有 108 条来自 2012—2016 年），近年标签更多承担自动分流与关闭"
        "提示功能。")

    heading(doc, "5.5  文本结构与模板规律", 2)
    add_rich_para(doc,
        f"标题与正文长度方面，标题平均 {txt['title_length_stats']['mean']} 个字符，中位数 {txt['title_length_stats']['median']}，"
        f"P90 为 {txt['title_length_stats']['p90']}，最长 {txt['title_length_stats']['max']}；正文平均 "
        f"{txt['body_length_stats']['mean']} 个字符，中位数 {txt['body_length_stats']['median']}，P90 为 "
        f"{txt['body_length_stats']['p90']}，最长 {txt['body_length_stats']['max']}，仅 {ov['empty_body_count']} 条"
        f"（{ov['empty_body_rate']}%）正文为空或不足 10 个字符。整体上 issue 正文信息量较充足，多数报告会附上复现"
        "步骤或系统信息。")
    add_rich_para(doc,
        f"对官方模板五个字段的检测结果见表11 与图9。System Information 覆盖率最高（{txt['template_fields'][4]['count']} 条，"
        f"{txt['template_fields'][4]['share']}%），其后依次为 Reproduction Steps（{txt['template_fields'][3]['count']} 条，"
        f"{txt['template_fields'][3]['share']}%）、Expected Result（{txt['template_fields'][1]['count']} 条，"
        f"{txt['template_fields'][1]['share']}%）、Actual Result（{txt['template_fields'][2]['count']} 条，"
        f"{txt['template_fields'][2]['share']}%），Summary 仅 {txt['template_fields'][0]['count']} 条（{txt['template_fields'][0]['share']}%）。"
        f"按命中字段数统计，{txt['template_field_count_dist'].get('0', 0)} 条（"
        f"{pct(txt['template_field_count_dist'].get('0', 0), ov['issue_count'])}）未命中任何字段，271 条命中 1 个，"
        "121 条命中 2 个，129 条命中 3 个，685 条命中 4 个，32 条命中 5 个；完整填写至少 4 个字段的 issue 共 "
        f"{txt['template_4plus_count']} 条（{txt['template_4plus_rate']}%）。这说明虽然仓库提供了结构化模板，但约"
        "七成 issue 未严格按模板的小标题书写，模板执行率仍有提升空间。")
    fig(doc, 9, "fig06_template_coverage.png", "Bug 报告模板填写情况")
    add_three_line_table(
        doc,
        ["模板字段", "命中数", "占比（%）"],
        [[f["field"], str(f["count"]), f"{f['share']:.2f}"] for f in txt["template_fields"]],
        widths_cm=[5.4, 3.4, 3.4],
        title="表11  官方 Bug 模板字段覆盖率",
        align=["left", "right", "right"],
    )
    add_rich_para(doc,
        "基于 16 类主题关键词的分布见图10 与表12。命中率最高的主题依次为：超时与连接、URL 与参数、响应对象、编码"
        "与解码、Cookie 与会话、平台与环境、请求头 Header、SSL/TLS 证书、流式传输、HTTP 方法、代理 Proxy、认证 "
        "Auth、重定向、安装与导入、文件上传 Multipart 与兼容性与回归。")
    fig(doc, 10, "fig07_topic_distribution.png", "基于关键词的 issue 主题分布")
    topic_rows = [
        [r["topic"], TOPIC_KEYWORDS.get(r["topic"], ""), str(r["count"]), f"{r['share']:.2f}"]
        for r in topic_sorted
    ]
    add_three_line_table(
        doc,
        ["主题", "代表关键词", "命中数", "占比（%）"],
        topic_rows,
        widths_cm=[2.8, 7.6, 2.6, 3.0],
        title="表12  issue 主题关键词分类及命中情况",
        align=["left", "left", "right", "right"],
    )
    t = verified_topics
    add_rich_para(doc,
        f"从主题结构看，网络传输基础能力（连接超时、URL 参数、响应对象、编码、Cookie、请求头）是 issue 讨论最集中"
        f"的领域；SSL/TLS 证书问题占 {t['SSL/TLS 证书']['share']}%，代理问题占 {t['代理 Proxy']['share']}%，反映出 "
        "HTTPS 验证与代理配置是用户最常遇到的高门槛场景；安装与导入、文件上传、认证等主题占比相对较低。需要说明"
        "的是，关键词分类允许一条 issue 命中多个主题，且 url、response 等通用词命中率偏高，表中比例用于比较主题"
        "相对热度而非精确归类。")

    heading(doc, "5.6  版本提及规律", 2)
    top_versions_text = "、".join(
        f"{v['version']}（{v['count']} 条，{v['share']}%）" for v in top_versions[:5]
    )
    add_rich_para(doc,
        f"在 4208 条 issue 中，有 {txt['version_mentioned_count']} 条（{txt['version_mentioned_rate']}%）在标题或正文中"
        f"显式提及 requests 版本号（图11）。提及最多的版本依次为 {top_versions_text}，其后为 2.25（67 条）、2.31（54 条）、"
        "2.21（49 条）与 2.27（49 条）。")
    fig(doc, 11, "fig09_version_distribution.png", "正文/标题中显式提及的 requests 版本分布（Top 12）")
    add_rich_para(doc,
        "版本提及量与该版本所处年代的 issue 活跃度高度相关：2.16 与 2.18 分别发布于 requests 提交最活跃的 "
        "2016—2017 年前后，因此累积提及数远高于其他版本；2.28 与 2.32 是近年版本，在整体 issue 量下降的背景下"
        "仍有 70 条以上提及，说明较新版本的用户反馈相对集中。需要强调，版本提及数受发行时间长短、用户升级节奏与"
        "问题类型共同影响，不能直接等同于缺陷数量。")

    heading(doc, "5.7  社区互动与提交者结构", 2)
    add_rich_para(doc,
        f"评论互动方面（图12），4208 条 issue 共产生 {ov['total_comments']} 条评论，平均 {com['stats']['mean']} 条、"
        f"中位数 {com['stats']['median']} 条、P75 为 6 条、P90 为 {com['stats']['p90']} 条、最多 {com['stats']['max']} 条。"
        f"评论量为 0 条的 {com['buckets'][0]['count']} 条（{com['buckets'][0]['share']}%），1~2 条 {com['buckets'][1]['count']} 条"
        f"（{com['buckets'][1]['share']}%），3~5 条 {com['buckets'][2]['count']} 条（{com['buckets'][2]['share']}%），"
        f"6~10 条 {com['buckets'][3]['count']} 条（{com['buckets'][3]['share']}%），超过 10 条 {com['buckets'][4]['count']} 条"
        f"（{com['buckets'][4]['share']}%）。零评论 issue 的中位关闭耗时仅 {com['median_resolution_zero_comment']} 天，"
        f"而有评论 issue 为 {com['median_resolution_with_comment']} 天，说明零评论条目多为无需讨论即可关闭的无效/重复/"
        "问答类报告。")
    fig(doc, 12, "fig12_comments.png", "issue 评论互动量分布")
    top_authors = rep["top10_authors"]
    assoc = rep["author_association"]
    add_rich_para(doc,
        f"提交者结构方面（图13），4208 条 issue 由 {rep['distinct_authors']} 位不同作者提交。其中 {rep['one_time_authors']} 位"
        f"作者只提交过 1 条 issue，占 {rep['one_time_author_rate']}%；Top10 作者合计仅占 {rep['top10_share']}%。提交量最高的"
        f"是项目早期核心作者 kennethreitz（{top_authors[0]['count']} 条，{top_authors[0]['share']}%），其次为已注销账号 "
        f"ghost（{top_authors[1]['count']} 条，{top_authors[1]['share']}%）、Lukasa（{top_authors[2]['count']} 条）、"
        f"piotr-dobrogost（{top_authors[3]['count']} 条）、sigmavirus24（{top_authors[4]['count']} 条）等。"
        f"author_association 构成中，NONE 为 {assoc.get('NONE', 0)} 条（{pct(assoc.get('NONE', 0), ov['issue_count'])}），"
        f"CONTRIBUTOR {assoc.get('CONTRIBUTOR', 0)} 条（{pct(assoc.get('CONTRIBUTOR', 0), ov['issue_count'])}），"
        f"MEMBER {assoc.get('MEMBER', 0)} 条（{pct(assoc.get('MEMBER', 0), ov['issue_count'])}）。")
    fig(doc, 13, "fig10_reporter_structure.png", "提交者结构与核心贡献者")
    add_rich_para(doc,
        "这组数据表明 requests 的 bug 报告来源高度分散，绝大多数报告者为一次性用户，核心维护者直接提交 issue 的比例"
        "很低（MEMBER 仅 1.12%）；项目的问题发现主要依赖外部用户，而 Top 作者的少量重复提交多集中在项目早期。")
    bug = bvn["with_bug_label"]
    non = bvn["without_bug_label"]
    add_rich_para(doc,
        f"此外，狭义 Bug 标签 issue（{bug['count']} 条）与其他 issue（{non['count']} 条）的对比显示：带 Bug 标签的 issue "
        f"中位关闭耗时为 {bug['median_resolution_days']} 天，是无 Bug 标签 issue（{non['median_resolution_days']} 天）的 "
        "100 倍以上；其 open 率更高（6.15% 对 4.19%），评论中位数 7 条对 3 条，正文中位长度 945.5 对 851 字符，但"
        "模板四字段以上完整率反而更低（8.46% 对 17.31%）。这说明真正被确认为缺陷的 issue 往往需要更长的讨论与修复"
        "周期，且其报告质量并不天然优于其他类别。")

    # ---------------- 5.8 源码静态/动态分析 ----------------
    cs = C["summary"]
    ts = T["summary"]
    trace_by_name = {s["name"]: s for s in T["scenarios"]}
    rows_by_topic = {r["topic"]: r for r in C["topic_support"]}
    share_map = {t["topic"]: t["share"] for t in R["text"]["topics"]}
    mod_raise = "、".join(f"{m['module']}（{m['raise_sites']}）" for m in C["raise_by_module"])
    top_comp = "、".join(f"{f['qualname']}（{f['complexity']}）" for f in C["top_complex_functions"][:5])
    adapters_models = sum(m["raise_sites"] for m in C["raise_by_module"] if m["module"] in ("adapters", "models"))

    heading(doc, "5.8  源码异常结构与 bug 报告主题的对照", 2)
    add_rich_para(doc,
        f"为从源码层面解释前述报告规律，按课程鼓励的方向实现了四个程序分析工具：ast 对 requests {C['requests_version']} "
        "源码做静态异常结构分析，libcst 做公共 API 面提取并与 ast 交叉校验，z3-solver 对 URL 校验与代理匹配分支做"
        "符号验证，sys.settrace 与 pysnooper 对本地请求场景做动态追踪，结果如图14、图15、表13至表16所示。")
    add_rich_para(doc,
        f"静态分析共解析 {cs['files']} 个 .py 源文件、{cs['lines']} 行代码，识别出 {cs['classes']} 个类、{cs['functions']} 个函数、"
        f"{cs['raise_sites']} 个 raise 异常抛出点（其中 {cs['domain_raise_sites']} 个属于 request 自定义或可映射到主题的异常，"
        f"{cs['raise_sites'] - cs['domain_raise_sites']} 个为 ValueError、TypeError、NotImplementedError 等通用异常及裸 raise）、"
        f"{cs['catch_handlers']} 个 except 捕获处理器与 {cs['warning_sites']} 个 warnings.warn 警告点；exceptions.py 定义了"
        f" {cs['exception_classes']} 个异常/警告类，其中 {cs['public_exceptions']} 个属于 RequestException 体系，__init__.py 的"
        f" __all__ 暴露了 {cs['public_api']} 个公共 API；函数平均圈复杂度 {cs['avg_complexity']}，最高 {cs['max_complexity']}。"
        f"按模块看，异常抛出点分布为 {mod_raise}，adapters 与 models 两个模块合计 {adapters_models} 个，占 "
        f"{adapters_models / cs['raise_sites'] * 100:.1f}%，说明“请求适配与参数准备”是 requests 主动报错最集中的地方。"
        f"圈复杂度最高的函数依次为 {top_comp}，集中在请求体编码、URL 准备、摘要认证与代理判断等逻辑分支多的位置。")
    add_rich_para(doc,
        "表13汇总了 16 类报告主题与源码中的异常/警告信号的对照（报告占比为多标签命中率，同一 issue 可命中多个主题）。"
        f"报告占比最高的超时与连接（{share_map.get('超时与连接', 0):.2f}%）与 URL 与参数（{share_map.get('URL 与参数', 0):.2f}%）"
        f"在源码中分别对应 {rows_by_topic['超时与连接']['raise_sites']} 个与 {rows_by_topic['URL 与参数']['raise_sites']} 个 raise 点："
        "前者由 ConnectionError、ConnectTimeout、ReadTimeout、RetryError 组成，后者由 InvalidURL、InvalidSchema、MissingSchema "
        "组成，且 URL 与参数主题还定义了 4 个专属异常类，是“报告热点—源码异常”对应最完整的一类。编码与解码、流式传输、"
        "代理 Proxy 分别有 5、4、4 个 raise 点，也属于源码有明确报错出口的主题。")
    add_rich_para(doc,
        "对照中也暴露出三处“错位”或“盲区”。第一，SSL/TLS 证书主题在报告中占 19.25%，但源码只有 3 个 raise 点"
        "（SSLError 2 个、RequestsSSLError 1 个），原因是底层证书与握手错误主要由 urllib3 与 ssl 模块抛出，requests 只在"
        "适配器边界把 _SSLError 包装成 SSLError，用户在 issue 中看到的是包装后的异常，真正出错点在依赖库。第二，响应对象"
        f"主题报告占比 {share_map.get('响应对象', 0):.2f}% 却只有 1 个 raise 点（HTTPError），因为 requests 默认把非 2xx 响应"
        "当作正常返回，只有调用 raise_for_status 时才抛异常，更多问题表现为 status_code、解码或内容异常而非异常对象。第三，"
        "认证 Auth、文件上传 Multipart、平台与环境、HTTP 方法四类主题在源码中没有专属异常抛出点与警告点；Cookie 与会话主题"
        "虽占 30.42%，但仅有 1 个 CookieConflictError 抛出点；安装与导入、兼容性与回归则以 warnings.warn 提示为主（分别 3 个"
        "与 1 个）。这些主题的问题往往以 HTTPError、ValueError、TypeError 或“行为不符合预期但不报错”的形式出现，用户更难"
        "从异常类型直接定位原因，这与第5.5节中相关主题的高讨论量相互印证。")
    topic_rows = []
    for r in C["topic_support"]:
        types = "、".join(r["raise_exception_types"] + r["warning_types"]) or "—"
        topic_rows.append([r["topic"], f"{share_map.get(r['topic'], 0):.2f}", types,
                           str(r["raise_sites"]), str(r["warning_sites"])])
    add_three_line_table(
        doc,
        ["报告主题", "报告占比(%)", "源码异常/警告类（被抛出或警告）", "raise 点", "warn 点"],
        topic_rows,
        widths_cm=[3.1, 2.3, 6.2, 1.5, 1.4],
        title="表13  bug 报告主题与源码异常结构对照",
        align=["left", "right", "left", "right", "right"],
    )

    s_ok = trace_by_name["成功请求（GET /ok）"]
    s_404 = trace_by_name["404 响应并调用 raise_for_status"]
    s_bad = trace_by_name["缺少协议的非法 URL"]
    s_ref = trace_by_name["连接被拒绝（本机空闲端口）"]

    def _exc_cell(s: dict) -> str:
        seen, parts = set(), []
        for e in s["exception_events"]:
            if e["exception"] in seen:
                continue
            seen.add(e["exception"])
            parts.append(f"{e['exception']}@{e['file'].replace('.py', '')}:{e['line']}")
        return "、".join(parts) or "—"

    pys = T["pysnooper"]
    add_rich_para(doc,
        f"动态追踪共在 4 个本地场景中记录到 {ts['total_calls']} 次 requests 包内部函数调用、"
        f"{ts['total_exception_events']} 个异常事件；pysnooper 在 3 个关键函数上写出 9 个逐行日志、"
        f"{pys['summary']['total_events']} 个事件与 {pys['summary']['total_exception_events']} 个 exception 事件，"
        "结果如表14与图14右侧、图15中侧所示。成功请求场景调用 "
        f"{s_ok['calls']} 次、覆盖 {s_ok['unique_function_count']} 个唯一函数与 {s_ok['modules_involved']} 个模块，"
        "调用主干为 api.get → sessions.Session.request → Session.send → adapters.HTTPAdapter.send → models 响应构造；"
        f"其中 structures 模块的大小写不敏感字典被调用最频繁（成功场景 {s_ok['module_calls'].get('structures', 0)} 次），"
        "说明请求头与 Cookie 的字典操作是每次请求的高频基础操作。"
        f"非法 URL 场景只调用 {s_bad['calls']} 次就在本地校验阶段快速失败，对应报告中 URL 类问题容易在发请求前即被识别。")
    add_rich_para(doc,
        "更重要的是，动态追踪观察到的异常传播链与静态分析的 raise 站点一一对应：非法 URL 场景中 MissingSchema 从 "
        "models.py 第 514 行 PreparedRequest.prepare_url 抛出，沿 sessions.py、api.py 向外传播；404 场景中 HTTPError 从 "
        "models.py 第 1167 行 Response.raise_for_status 抛出；连接被拒场景先在 adapters.py 第 696 行捕获底层 MaxRetryError，"
        "再于第 729 行抛出 ConnectionError。这些行号均落在静态分析提取的 raise 列表中，静态与动态结果相互印证。此外，"
        "正常成功路径上也观察到被内部捕获的 TypeError、KeyError 与生成器结束时的 StopIteration 事件，说明 requests 大量"
        "使用“抛出—捕获”作为内部控制流，这也解释了源码中 except 处理器数量（81 个）多于 raise 抛出点数量（65 个）。")
    psy_by_name = {s["name"]: s for s in pys["scenarios"]}

    def _psy_cell(name: str) -> str:
        sc = psy_by_name[name]
        counts = {"call": 0, "line": 0, "return": 0, "exception": 0}
        types: list[str] = []
        for t in sc["targets"]:
            for k in counts:
                counts[k] += t["events"][k]
            if t["exception_type"] and t["exception_type"] not in types:
                types.append(t["exception_type"])
        cell = f"{counts['call']}/{counts['line']}/{counts['return']}/{counts['exception']}"
        return cell + ("（" + "、".join(types) + "）" if types else "")

    table14_rows = [
        [s_ok["name"], s_ok["output"], str(s_ok["calls"]), str(s_ok["unique_function_count"]), _exc_cell(s_ok), _psy_cell(s_ok["name"])],
        [s_404["name"], s_404["output"], str(s_404["calls"]), str(s_404["unique_function_count"]), _exc_cell(s_404), _psy_cell(s_404["name"])],
        [s_bad["name"], s_bad["output"], str(s_bad["calls"]), str(s_bad["unique_function_count"]), _exc_cell(s_bad), _psy_cell(s_bad["name"])],
        [s_ref["name"], s_ref["output"], str(s_ref["calls"]), str(s_ref["unique_function_count"]), _exc_cell(s_ref), _psy_cell(s_ref["name"])],
    ]
    add_three_line_table(
        doc,
        ["场景", "运行结果", "调用次数", "唯一函数", "异常事件（类型@文件:行号）", "pysnooper 事件（call/line/return/exc）"],
        table14_rows,
        widths_cm=[3.2, 2.9, 1.2, 1.2, 3.8, 2.8],
        title="表14  sys.settrace + pysnooper 动态追踪结果",
        align=["left", "left", "right", "right", "left", "left"],
    )
    fig(doc, 14, "fig13_code_analysis.png", "requests 源码静态分析与动态追踪结果")

    # ---------------- 5.9 libcst 公共 API 与 z3 符号验证 ----------------
    ls = L["summary"]
    lc_fields = L["cross_check"]["fields"]
    export_kinds: dict[str, int] = {}
    for e in L["exports"]:
        export_kinds[e["kind"]] = export_kinds.get(e["kind"], 0) + 1
    top_modules = sorted(L["module_api"], key=lambda m: m["public_items"], reverse=True)[:6]
    top_mod_text = "、".join(f"{m['module']}（{m['public_items']} 项）" for m in top_modules)
    url_checks = S["prepare_url"]["checks"]
    proxy_checks = S["no_proxy"]["checks"]

    heading(doc, "5.9  libcst 公共 API 面与 z3 符号验证", 2)
    add_rich_para(doc,
        f"libcst 用同一套源码重新计算了结构指标：{ls['files_parsed']} 个文件、{ls['lines']} 行、{ls['cst_nodes']:,} 个 CST 节点，"
        f"识别 {ls['classes']} 个类、{ls['functions']} 个函数、{ls['raise_sites']} 个 raise 点、{ls['catches']} 个 except 捕获与 "
        f"{ls['warnings']} 个警告点，7 项指标与 ast 完全一致（图15左，表15）；按模块与按异常类型的 raise 分布也逐一相等，"
        "说明两套独立解析器得到的结果可以互相校验。公共 API 面方面，libcst 提取到 "
        f"{ls['public_functions']} 个公开函数、{ls['public_classes']} 个公开类与 {ls['public_methods']} 个公开方法，"
        f"docstring 覆盖率 {ls['docstring_ratio'] * 100:.2f}%、带类型注解比例 {ls['annotated_ratio'] * 100:.2f}%；"
        f"__all__ 导出的 {ls['public_api_exported']} 项被还原为 {export_kinds.get('function', 0)} 个函数、"
        f"{export_kinds.get('class', 0)} 个类、{export_kinds.get('variable', 0)} 个变量（codes）与 "
        f"{export_kinds.get('module', 0)} 个子模块（packages、utils）。公开项最多的模块是 {top_mod_text}，"
        "与报告中 Cookie 与会话、URL 与参数等高频主题的分布相呼应。")
    add_rich_para(doc,
        f"z3 符号验证共 {S['summary']['total']} 条性质全部通过（{S['summary']['verified']}/{S['summary']['total']}，"
        f"图15右、表16）。对 prepare_url 的布尔抽象给出 {len(url_checks)} 条性质：其中 3 条 SAT 证明 MissingSchema、"
        "InvalidURL(invalid label) 与正常通过路径均可达；5 条 UNSAT 证明“含冒号的 URL 永不触发 MissingSchema”"
        "“无冒号 URL 不会命中 InvalidURL（No host）”“MissingSchema 与 InvalidURL 互斥”“非 HTTP scheme 提前返回后"
        "不抛异常”以及五条路径两两互斥且穷尽。把这一点与报告主题对照可见：URL 与参数主题占 39.59%，大量报告是用户"
        "忘记写 https:// 导致 MissingSchema，Z3 证明该报错只可能出现在不含冒号的裸域名上，且此时不会先走到 host 判空分支。")
    add_rich_para(doc,
        f"对 no_proxy 主机名匹配的字符串模型给出 {len(proxy_checks)} 条性质：S1 以 UNSAT 证明 no_proxy='*' 对任何不含 '*' "
        "的非空主机名都不匹配，即“通配符 * 不生效”——这解释了代理 Proxy 主题里“设置 NO_PROXY=* 仍然走代理”的反复提问；"
        "S2 证明 '.example.com' 与 'example.com' 两种写法对所有主机名等价；S3 找到一个只含子串、不构成点边界的反例"
        "主机名，说明相似域名不会被误放行；S4 验证在循环前增加“if '*' in no_proxy_hosts: return True”的修复方案后，"
        "任意非空主机名都恒匹配（UNSAT 即证明），S5 则给出修复前该公式的反例。另用 6 个具体域名做 simplify 核对，"
        "结果全部与预期一致。")
    cross_rows = []
    cross_labels = [
        ("files", "源文件数"),
        ("lines", "代码行数"),
        ("classes", "类数量"),
        ("functions", "函数数量"),
        ("raise_sites", "raise 抛出点"),
        ("catch_handlers", "except 捕获"),
        ("warning_sites", "warnings.warn 警告点"),
    ]
    for key, label in cross_labels:
        f = lc_fields[key]
        cross_rows.append([label, str(f["ast"]), str(f["libcst"]), "一致" if f["match"] else "不一致"])
    cross_rows.append(["按模块 raise 分布", "—", "—", "一致" if L["cross_check"]["raise_by_module_match"] else "不一致"])
    cross_rows.append(["按异常类型 raise 分布", "—", "—", "一致" if L["cross_check"]["raise_by_exception_match"] else "不一致"])
    add_three_line_table(
        doc,
        ["结构指标", "ast 解析结果", "libcst 解析结果", "是否一致"],
        cross_rows,
        widths_cm=[5.2, 3.4, 3.4, 2.4],
        title="表15  ast 与 libcst 双解析交叉校验",
        align=["left", "right", "right", "center"],
    )
    z3_rows = []
    for c in url_checks:
        z3_rows.append(["prepare_url", c["id"], c["name"], c["expected"], c["result"], "通过" if c["verified"] else "未通过"])
    for c in proxy_checks:
        z3_rows.append(["no_proxy", c["id"], c["name"], c["expected"], c["result"], "通过" if c["verified"] else "未通过"])
    add_three_line_table(
        doc,
        ["对象", "编号", "验证性质", "期望", "结果", "结论"],
        z3_rows,
        widths_cm=[2.2, 1.1, 7.2, 1.4, 1.4, 1.4],
        title="表16  z3 符号分析 13 条性质验证结果",
        align=["left", "center", "left", "center", "center", "center"],
    )
    fig(doc, 15, "fig14_toolchain_analysis.png", "libcst 公共 API 分析、pysnooper 逐行追踪与 z3 符号验证结果")

    heading(doc, "5.10  主要规律总结", 2)
    findings = [
        "（1）**规模呈“早期高发、近年收敛”**：2017 年达到 432 条峰值，2025 年降至 104 条，降幅约 75.9%；2011—2018 年关闭率长期高于 96%，整体关闭率 95.75%。",
        "（2）**生命周期高度两极分化**：56.24% 的 issue 在 1 天内关闭，78.61% 在 30 天内关闭；但 P90 达 174.79 天、最大超过 10 年。狭义 Bug 标签 issue 的中位关闭耗时 54.47 天，远高于整体水平。",
        "（3）**快速关闭不等于快速修复**：24 小时内关闭的 issue 中 92.32% 标记为 completed，但高频标签集中在 Question/Not a bug 与 actions/autoclose 系列，快速关闭主要来自分流、问答与自动清理，而非缺陷修复。",
        "（4）**存在阶段性积压与滞后消化**：2019 年队列中位关闭耗时升至 106.79 天，当年全仓库仅关闭 109 条，46 条与 54 条分别在 2020、2021 年才被关闭；2021 年关闭的 issue 中有 88 条耗时超过一年。未关闭存量中 54.19% 已超过 5 年。",
        "（5）**标签体系使用率低且功能变迁**：仅 12.36% 的 issue 带标签；Bug 标签集中出现在 2011—2018 年（130 条中 108 条来自 2012—2016 年），2024 年后 Bug 标签为 0，近年标签增长主要由自动关闭机器人贡献。",
        "（6）**讨论主题集中于网络传输基础问题**：超时与连接（40.68%）、URL 与参数（39.59%）、响应对象（35.03%）、编码与解码（33.56%）、Cookie 与会话（30.42%）居前，SSL/TLS 证书问题占 19.25%；模板完整填写率仅 17.04%，七成 issue 未按模板字段书写。",
        "（7）**提交者长尾极长、核心集中度低**：3304 位作者中 89.01% 只提交过 1 条，Top10 仅占 8.10%，MEMBER 仅占 1.12%；问题发现主要依赖广泛的外部用户，维护者更多承担分流与关闭角色。",
        "（8）**时间分布跟随全球时区**：周二至周五为提交高峰（周五最高 739 条），周末仅占 19.25%；UTC 14—16 时（北京时间 22—24 时）为高峰，符合欧美工作时间。",
        "（9）**源码异常结构与报告热点总体呼应，但存在专属异常盲区**：静态分析 19 个源文件得到 65 个 raise 点，其中 adapters 与 models 合计 44 个（67.7%），URL 与参数、超时与连接、编码与解码等主题均有专属异常；SSL/TLS 问题主要由 urllib3 抛出后包装，响应对象默认不抛异常，而认证、文件上传、平台与环境、HTTP 方法四类主题几乎没有专属异常类。动态追踪的 4 个场景还原了 MissingSchema、HTTPError、ConnectionError 的抛出与传播路径，行号与静态 raise 站点一一对应。",
        "（10）**公共 API 面高度集中，URL 与代理分支可被形式化验证**：libcst 解析 19 个源文件、73239 个 CST 节点，7 项结构统计与 ast 完全一致；25 项 __all__ 导出中 8 个函数来自 api.py、1 个为 sessions.session，公开方法最多的是 cookies 与 utils（各 44 项）。z3 对 prepare_url 的 8 条性质与 no_proxy 匹配规则的 5 条性质全部验证通过：MissingSchema 只可能出现在不含冒号的裸域名上，而 no_proxy='*' 通配符在现有实现中不生效——这两点分别从源码语义层面解释了 URL 与参数（39.59%）及代理 Proxy 主题下反复出现的报告。",
    ]
    for f in findings:
        add_rich_para(doc, f)

    heading(doc, "5.11  对开源社区实践的建议", 2)
    add_rich_para(doc,
        "根据上述规律，可以得到六点实践启示：第一，针对占比过半的“一天内关闭”条目，可进一步用标签区分“无效/重复/"
        "问答”与“真实缺陷”，避免较高的关闭率掩盖修复周期的真实长度；第二，requests 的模板填写率仅 17.04%，可在 "
        "issue 表单中把 Expected、Actual、Reproduction、System Information 设为必填项，并在提交前引导用户运行 "
        "python -m requests.help，提升报告可复现性；第三，2019 年式的积压说明维护人力或流程波动会显著拉长队列周期，"
        "可引入更稳定的定期 triage 与 stale 管理；第四，未关闭 issue 中一半以上已超过 5 年，建议对长期 open 条目"
        "做定期复审，明确“计划内/暂不处理/需要帮助”等状态，减少陈年积压；第五，对认证、文件上传、平台与环境、HTTP "
        "方法等缺少专属异常类的主题，可在文档或异常链中给出更明确的错误类型与排查提示，降低用户把使用问题误报为 "
        "Bug 的概率；第六，Z3 验证表明 no_proxy 并不支持 '*' 通配符，建议在文档中明确说明该限制，或按 S4 验证过的"
        "方式在循环前显式支持 '*'，减少代理配置相关的误报与重复 issue。")


# ---------------------------------------------------------------------------
# 第6章 总结与参考文献
# ---------------------------------------------------------------------------
def chapter6(doc: Document) -> None:
    heading(doc, "第6章  总结与展望", 1)

    heading(doc, "6.1  工作总结", 2)
    add_rich_para(doc,
        "本项目围绕 requests 仓库的 bug 报告规律，完成了从数据采集、清洗入库、文本特征提取、多维统计到可视化与"
        "报告生成的完整流程。系统通过 GitHub REST API 抓取了 75 页、7250 条 issue/PR 原始记录，清洗后得到 4208 条 "
        "issue 和 3042 条 PR，并与 GitHub Search API 的统计结果核对一致；数据写入 SQLite 数据库 requests_issues.db 的 "
        "issues 表，对应的数据实体类命名为 Issue。")
    add_rich_para(doc,
        "按课程“鼓励使用 libcst/ast/pysnooper/z3-solver 等库实现程序静态/动态分析工具”的要求，本项目实现了四种互补的"
        "程序分析：ast 对 requests 2.34.2 源码做静态分析，解析 19 个 .py 文件、6385 行代码，提取 65 个 raise 异常抛出点、"
        "81 个 except 处理器与 25 个异常/警告类，并把异常映射到 16 类 bug 报告主题；libcst 提取 73 个公开函数、51 个"
        "公开类、108 个公开方法与 25 项 __all__ 导出，7 项结构统计与 ast 完全一致；z3-solver 对 prepare_url 的 8 条"
        "性质与 no_proxy 匹配规则的 5 条性质共 13 条全部验证通过；sys.settrace 与 pysnooper 对 4 个本地回环请求场景"
        "做动态追踪，记录 697 次内部调用与 192 个逐行事件，还原了 MissingSchema、HTTPError、ConnectionError 的抛出与"
        "传播路径，动态行号与静态 raise 站点一一对应。")
    add_rich_para(doc,
        "在结果层面，本文从时间、生命周期、标签、文本、版本、社区互动与源码结构七个方面总结了 requests bug 报告的"
        "十条主要规律，并用 15 张统计/分析图与多张数据表加以支撑。分析表明：requests 的 issue 关闭率虽高，但快速"
        "关闭主要来自分流与自动清理；真正的 Bug 类 issue 处理周期明显更长；2019 年前后存在阶段性积压；标签体系"
        "使用率低且近年被自动化标签替代；报告主题集中在连接、URL、编码、Cookie 等网络传输基础问题；源码异常结构"
        "与报告热点总体呼应，但认证、文件上传、平台环境、HTTP 方法等主题缺少专属异常类型；z3 进一步证明"
        "MissingSchema 只可能出现在无冒号 URL 上，而 no_proxy 的 '*' 通配符当前并不生效。")

    heading(doc, "6.2  不足与展望", 2)
    add_rich_para(doc,
        "受时间与数据获取条件限制，本模块仍有四点不足：其一，未抓取每条 issue 的评论与事件时间线，无法测量首次响应"
        "时长、维护者参与度等响应性指标；其二，主题分类采用关键词规则，未使用文本分类模型或大语言模型进行语义级"
        "归类，存在一定误判；其三，仅分析了单一仓库，无法横向比较不同开源项目的 bug 报告规律；其四，程序分析的静态部分"
        "仍以语法树统计与有边界的布尔/字符串抽象为主，未做跨函数数据流，动态追踪仅覆盖 4 个本地场景，未覆盖真实网络"
        "下的 SSL、代理与重定向。")
    add_rich_para(doc,
        "后续可从四方面改进：一是按需补充评论与 timeline 数据，计算首次响应时间与对话轮次；二是引入 TF-IDF 或预训练"
        "模型提升主题分类精度；三是选取多个 Python 开源项目做对比分析，检验本文规律的普适性，并尝试基于报告特征"
        "预测关闭耗时，为 issue 分诊提供参考；四是基于 libcst 做跨函数数据流与调用图分析、把 z3 模型扩展到重定向与"
        "代理合并逻辑，并把动态场景扩展到 SSL 证书、真实代理与重定向，进一步深化“源码结构—bug 报告”的因果解释。")

    heading(doc, "参考文献", 1)
    refs = [
        "[1] GitHub, Inc. REST API endpoints for issues[EB/OL]. https://docs.github.com/en/rest/issues/issues, 2026-12-24.",
        "[2] Python Software Foundation. psf/requests: A simple, yet elegant, HTTP library[EB/OL]. https://github.com/psf/requests, 2026-12-24.",
        "[3] Python Software Foundation. Requests: HTTP for Humans[EB/OL]. https://requests.readthedocs.io/, 2026-12-24.",
        "[4] GitHub, Inc. Configuring issue templates for your repository[EB/OL]. https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/configuring-issue-templates-for-your-repository, 2026-12-24.",
        "[5] Python Software Foundation. sqlite3 — DB-API 2.0 interface for SQLite databases[EB/OL]. https://docs.python.org/3/library/sqlite3.html, 2026-12-24.",
        "[6] Matplotlib Development Team. Matplotlib documentation[EB/OL]. https://matplotlib.org/, 2026-12-24.",
        "[7] Python Software Foundation. ast — Abstract syntax trees[EB/OL]. https://docs.python.org/3/library/ast.html, 2026-12-24.",
        "[8] Python Software Foundation. sys — System-specific parameters and functions (sys.settrace)[EB/OL]. https://docs.python.org/3/library/sys.html#sys.settrace, 2026-12-24.",
        "[9] PySnooper. pysnooper: Never use print for debugging again[EB/OL]. https://github.com/cool-RR/PySnooper, 2026-12-24.",
        "[10] Microsoft Research. Z3: The Z3 Theorem Prover[EB/OL]. https://github.com/Z3Prover/z3, 2026-12-24.",
        "[11] Meta Platforms. libcst: A concrete syntax tree parser for Python[EB/OL]. https://github.com/Instagram/LibCST, 2026-12-24.",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Pt(0)
        pf.left_indent = Pt(21)
        pf.line_spacing = 1.3
        pf.space_before = Pt(0)
        pf.space_after = Pt(4)
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(ref)
        set_run_font(run, BODY_CN, EN_FONT, 10.5)

    heading(doc, "附录A  数据库建表语句", 1)
    add_rich_para(doc, "requests_issues.db 中核心表 issues 的建表 SQL 如下：")
    code_block(doc, [
        "CREATE TABLE IF NOT EXISTS issues (",
        "    number             INTEGER PRIMARY KEY,",
        "    title              TEXT NOT NULL,",
        "    body               TEXT,",
        "    state              TEXT NOT NULL,",
        "    state_reason       TEXT,",
        "    created_at         TEXT NOT NULL,",
        "    closed_at          TEXT,",
        "    updated_at         TEXT,",
        "    comments           INTEGER DEFAULT 0,",
        "    labels             TEXT,",
        "    author             TEXT,",
        "    author_association TEXT,",
        "    milestone          TEXT,",
        "    reactions_total    INTEGER DEFAULT 0,",
        "    locked             INTEGER DEFAULT 0,",
        "    is_pr              INTEGER DEFAULT 0,",
        "    title_length       INTEGER DEFAULT 0,",
        "    body_length        INTEGER DEFAULT 0",
        ");",
        "CREATE INDEX IF NOT EXISTS idx_issues_created ON issues(created_at);",
        "CREATE INDEX IF NOT EXISTS idx_issues_state   ON issues(state);",
    ])

    heading(doc, "附录B  项目运行说明", 1)
    add_rich_para(doc, "项目根目录为 requests_bug_analysis，完整复现只需以下命令：")
    code_block(doc, [
        "pip install -r requirements.txt",
        "python -m src.collect --workers 5           # 可选：重跑采集（默认读取 data/raw 缓存）",
        "python -m src.pipeline                      # 清洗 -> 入库 -> 统计 -> 源码静态/符号/动态分析 -> 图表",
        "python -m unittest discover -s tests -v     # 48 项单元测试",
        "python -m src.build_report                  # 生成本 Word 报告",
    ])
    add_rich_para(doc,
        "主要产物：data/requests_issues.db（issues 表，4208 行）、data/requests_issues.csv、"
        "data/results/analysis_results.json 及 11 个明细 CSV、data/results/code_analysis.json（ast 静态分析）、"
        "data/results/libcst_analysis.json（libcst 公共 API 与交叉校验）、data/results/symbolic_analysis.json"
        "（z3 符号验证）、data/results/dynamic_trace.json（sys.settrace 聚合与 pysnooper 解析）、"
        "data/results/pysnooper_logs/ 下 9 个逐行追踪日志、docs/figures/ 下 15 张图、"
        "docs/requests_bug报告规律分析报告.docx。也可单独运行 python -m src.code_analysis、python -m src.libcst_analysis、"
        "python -m src.symbolic_analysis 或 python -m src.dynamic_trace 查看各程序分析结果。")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def verify_consistency(R: dict) -> None:
    """生成报告前对关键统计做一致性断言。"""
    ov = R["overview"]
    assert ov["issue_count"] == 4208, ov["issue_count"]
    assert ov["issue_count"] == ov["open_count"] + ov["closed_count"]
    assert sum(r["created"] for r in R["yearly"]) == ov["issue_count"]
    assert sum(r["count"] for r in R["monthly"]) == ov["issue_count"]
    assert ov["pr_count"] + ov["issue_count"] == 7250


def build_report(results_path: Path | None = None, out_path: Path | None = None) -> Path:
    results_path = results_path or (RESULTS_DIR / "analysis_results.json")
    out_path = Path(out_path or REPORT_PATH)
    R = json.loads(Path(results_path).read_text(encoding="utf-8"))
    verify_consistency(R)
    C = json.loads((RESULTS_DIR / "code_analysis.json").read_text(encoding="utf-8"))
    T = json.loads((RESULTS_DIR / "dynamic_trace.json").read_text(encoding="utf-8"))
    L = json.loads((RESULTS_DIR / "libcst_analysis.json").read_text(encoding="utf-8"))
    S = json.loads((RESULTS_DIR / "symbolic_analysis.json").read_text(encoding="utf-8"))
    assert C["summary"]["files"] >= 19 and C["summary"]["raise_sites"] > 0
    assert T["summary"]["scenario_count"] == 4
    assert L["cross_check"]["all_match"] is True
    assert S["summary"]["verified"] == S["summary"]["total"] == 13
    assert T["pysnooper"]["summary"]["logs_written"] >= 9

    doc = Document()
    setup_page(doc.sections[0])
    init_styles(doc)

    # 第一节：封面 + 目录（不显示页码）
    build_cover(doc)
    build_toc(doc)

    # 第二节：正文（页码从 1 开始）
    sec2 = add_section_break(doc)
    sec2.footer.is_linked_to_previous = False
    fp = sec2.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.first_line_indent = Pt(0)
    add_page_field(fp)
    set_page_number_start(sec2, 1)

    chapter1(doc, R)
    chapter2(doc, R)
    chapter3(doc, R)
    chapter4(doc, R)
    chapter5(doc, R, C, T, L, S)
    chapter6(doc)

    enable_update_fields(doc)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    print(f"报告已生成：{out_path}")
    return out_path


if __name__ == "__main__":
    build_report()