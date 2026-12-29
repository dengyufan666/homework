"""文本特征提取：issue 模板字段、主题关键词、版本号提及。"""
from __future__ import annotations

import re
from collections import OrderedDict

# ---------------------------------------------------------------------------
# 1. requests 官方 Bug 报告模板字段检测
#    模板（.github/ISSUE_TEMPLATE）通常包含：
#    Summary / Expected Result / Actual Result / Reproduction Steps / System Information
# ---------------------------------------------------------------------------
TEMPLATE_FIELD_PATTERNS: "OrderedDict[str, re.Pattern[str]]" = OrderedDict(
    [
        ("Summary", re.compile(r"(?im)^\s{0,4}#{0,4}\s*\**\s*summary\s*\**\s*:?\s*$|\bsummary\s*[:：]", re.I)),
        ("Expected Result", re.compile(r"expected\s+(?:result|behaviou?r|output|response)", re.I)),
        ("Actual Result", re.compile(r"actual\s+(?:result|behaviou?r|output|response)", re.I)),
        ("Reproduction Steps", re.compile(r"reproduc(?:e|tion|ible)|steps\s+to\s+reproduce", re.I)),
        ("System Information", re.compile(r"system\s+information|requests\.help|python\s+-m\s+requests\.help|\benvironment\b", re.I)),
    ]
)

# ---------------------------------------------------------------------------
# 2. 主题关键词分类（一条 issue 可命中多个主题）
# ---------------------------------------------------------------------------
TOPIC_PATTERNS: "OrderedDict[str, re.Pattern[str]]" = OrderedDict(
    [
        ("SSL/TLS 证书", re.compile(r"\bssl\b|sslerror|\btls\b|certificate|certifi|ca[_ ]?bundle|self[- ]signed|\bverify\b", re.I)),
        ("代理 Proxy", re.compile(r"\bprox(?:y|ies)\b|socks|\bno_proxy\b|https?_proxy", re.I)),
        ("超时与连接", re.compile(r"timeout|timed\s*out|connection\s*error|connectionerror|max\s*retries|urllib3|\bconnect\b", re.I)),
        ("重定向", re.compile(r"redirect|allow_redirects|location\s+header|\bhistory\b", re.I)),
        ("Cookie 与会话", re.compile(r"\bcookies?\b|\bsession\b|\bsessions\b", re.I)),
        ("认证 Auth", re.compile(r"\bauth\b|authentication|basic\s+auth|digest\s+auth|oauth|bearer\b|netrc|access\s+token", re.I)),
        ("请求头 Header", re.compile(r"\bheaders?\b|user[- ]agent|content[- ]type", re.I)),
        ("编码与解码", re.compile(r"encod(?:ing|e|ed)|unicode|utf-?8|charset|decode|\.json\(\)|\bjson\b", re.I)),
        ("文件上传 Multipart", re.compile(r"multipart|upload|files\s*=|form[- ]data|\bboundary\b", re.I)),
        ("流式传输", re.compile(r"\bstream(?:ing)?\b|chunked|iter_content|iter_lines|content[- ]length", re.I)),
        ("URL 与参数", re.compile(r"\bparams\b|query\s*string|prepare_request|urlencode|url\s*encod|percent[- ]encod|\burl\b", re.I)),
        ("响应对象", re.compile(r"\bresponse\b|status_code|\.text\b|\.content\b|reason\s+phrase", re.I)),
        ("安装与导入", re.compile(r"pip\s+install|installation|no\s+module\s+named|modulenotfounderror|importerror|setuptools|packaging|dependency|wheel\b|version\s+conflict", re.I)),
        ("平台与环境", re.compile(r"\bwindows\b|\bmacos\b|\bwin32\b|\bpython\s*3\.|\bconda\b|\bvenv\b|cpython", re.I)),
        ("兼容性与回归", re.compile(r"deprecat|regression|breaking|backward|compatib", re.I)),
        ("HTTP 方法", re.compile(r"\b(put|patch|delete|head|options)\b|http/?2|http/2", re.I)),
    ]
)

# ---------------------------------------------------------------------------
# 3. requests 版本号提及
# ---------------------------------------------------------------------------
_REQ_VERSION_PATTERNS = [
    re.compile(r"requests\s*(?:version\s*)?(?:==|:)?\s*v?(\d+\.\d+(?:\.\d+)?)", re.I),
    re.compile(r"requests\s*/\s*(\d+\.\d+(?:\.\d+)?)", re.I),
    re.compile(r"[\"']requests[\"']\s*:\s*\{\s*[\"']version[\"']\s*:\s*[\"']([^\"']+)[\"']", re.I),
]


def normalize_version(version: str) -> str:
    """把 2.31.0 归一化为 2.31；已是 2.31 形式则原样返回。"""
    parts = version.strip().split(".")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        return f"{parts[0]}.{parts[1]}"
    return version.strip()


def detect_template_fields(body: str) -> dict[str, bool]:
    """检测正文是否包含官方 Bug 模板的各个字段标题。"""
    body = body or ""
    return {name: bool(pat.search(body)) for name, pat in TEMPLATE_FIELD_PATTERNS.items()}


def count_template_fields(body: str) -> int:
    return sum(detect_template_fields(body).values())


def classify_topics(title: str, body: str) -> list[str]:
    """返回该 issue 命中的主题类别列表（可多选）。"""
    text = f"{title or ''}\n{body or ''}"
    return [name for name, pat in TOPIC_PATTERNS.items() if pat.search(text)]


def extract_versions(text: str) -> list[str]:
    """从标题/正文中提取显式提及的 requests 版本（按主.次归一化去重）。"""
    text = text or ""
    found: list[str] = []
    for pat in _REQ_VERSION_PATTERNS:
        for m in pat.finditer(text):
            v = normalize_version(m.group(1))
            if v and v not in found:
                found.append(v)
    return found