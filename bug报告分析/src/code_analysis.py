"""基于 ast 的 requests 源码静态分析（程序静态分析工具）。

功能：
1. 解析 requests 包（已安装版本）全部 .py 源文件为抽象语法树，统计模块、类、函数、行数；
2. 提取所有 raise 语句（异常类型、所在函数、行号、消息）与 except 捕获的异常类型；
3. 解析 exceptions.py 的异常类继承体系，识别公开异常类与 ``__all__`` 公共 API；
4. 计算每个函数的近似圈复杂度并给出 Top N；
5. 把源码中的异常抛出点映射到 bug 报告的主题分类，用于对照“报告热点主题”与“源码异常结构”。

仅依赖标准库 ast，可脱离网络运行。
"""
from __future__ import annotations

import ast
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .config import RESULTS_DIR

# 与 text_features.TOPIC_PATTERNS 的 16 类主题保持一致
TOPICS: tuple[str, ...] = (
    "SSL/TLS 证书",
    "代理 Proxy",
    "超时与连接",
    "重定向",
    "Cookie 与会话",
    "认证 Auth",
    "请求头 Header",
    "编码与解码",
    "文件上传 Multipart",
    "流式传输",
    "URL 与参数",
    "响应对象",
    "安装与导入",
    "平台与环境",
    "兼容性与回归",
    "HTTP 方法",
)

# requests 异常类 / 警告类 → bug 报告主题
EXCEPTION_TOPIC: dict[str, str] = {
    "Timeout": "超时与连接",
    "ConnectTimeout": "超时与连接",
    "ReadTimeout": "超时与连接",
    "ConnectionError": "超时与连接",
    "RetryError": "超时与连接",
    "ProxyError": "代理 Proxy",
    "InvalidProxyURL": "代理 Proxy",
    "SSLError": "SSL/TLS 证书",
    "RequestsSSLError": "SSL/TLS 证书",
    "InvalidURL": "URL 与参数",
    "MissingSchema": "URL 与参数",
    "InvalidSchema": "URL 与参数",
    "URLRequired": "URL 与参数",
    "InvalidHeader": "请求头 Header",
    "TooManyRedirects": "重定向",
    "ChunkedEncodingError": "流式传输",
    "StreamConsumedError": "流式传输",
    "UnrewindableBodyError": "流式传输",
    "ContentDecodingError": "编码与解码",
    "RequestsJSONDecodeError": "编码与解码",
    "InvalidJSONError": "编码与解码",
    "JSONDecodeError": "编码与解码",
    "UnicodeError": "编码与解码",
    "HTTPError": "响应对象",
    "CookieConflictError": "Cookie 与会话",
    "RequestsDependencyWarning": "安装与导入",
    "FileModeWarning": "兼容性与回归",
}

_DECISION_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)
_SKIP_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def default_requests_dir() -> Path:
    """返回当前环境中已安装 requests 包的源码目录。"""
    import requests

    return Path(requests.__file__).resolve().parent


def _node_name(node: ast.AST | None) -> str:
    if node is None:
        return "re-raise"
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    try:
        return ast.unparse(node)  # type: ignore[arg-type]
    except Exception:  # pragma: no cover - 极端语法
        return type(node).__name__


def _complexity(fn_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """近似圈复杂度：1 + 分支/循环/异常处理/布尔运算/推导式个数（不进入嵌套函数）。"""
    score = 1

    def visit(node: ast.AST) -> None:
        nonlocal score
        if isinstance(node, _SKIP_NODES):
            return
        if isinstance(node, _DECISION_NODES):
            score += 1
        elif isinstance(node, ast.BoolOp):
            score += max(len(node.values) - 1, 0)
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            score += len(node.generators)
        for child in ast.iter_child_nodes(node):
            visit(child)

    for stmt in fn_node.body:
        visit(stmt)
    return score


class _SourceVisitor(ast.NodeVisitor):
    """遍历单个源文件，收集类、函数、raise/except 与 warnings.warn 调用。"""

    def __init__(self, rel: str) -> None:
        self.rel = rel
        self.class_stack: list[str] = []
        self.func_stack: list[str] = []
        self.classes: list[dict[str, Any]] = []
        self.functions: list[dict[str, Any]] = []
        self.raises: list[dict[str, Any]] = []
        self.catches: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []

    def _current_function(self) -> str:
        return ".".join(self.class_stack + self.func_stack) or "<module>"

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.classes.append({"name": node.name, "file": self.rel, "line": node.lineno})
        self.class_stack.append(node.name)
        self.generic_visit(node)
        self.class_stack.pop()

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        qual = ".".join(self.class_stack + self.func_stack + [node.name])
        self.functions.append(
            {
                "qualname": qual,
                "file": self.rel,
                "line": node.lineno,
                "complexity": _complexity(node),
            }
        )
        self.func_stack.append(node.name)
        self.generic_visit(node)
        self.func_stack.pop()

    visit_FunctionDef = _visit_func
    visit_AsyncFunctionDef = _visit_func

    def visit_Raise(self, node: ast.Raise) -> None:
        exc = node.exc
        message = ""
        if isinstance(exc, ast.Call):
            name = _node_name(exc.func)
            for arg in exc.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    message = arg.value
                    break
        else:
            name = _node_name(exc) if exc is not None else "re-raise"
        self.raises.append(
            {
                "file": self.rel,
                "line": node.lineno,
                "function": self._current_function(),
                "exception": name,
                "message": message[:120],
            }
        )
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        names: list[str] = []
        t = node.type
        if isinstance(t, ast.Tuple):
            names = [_node_name(e) for e in t.elts]
        elif t is not None:
            names = [_node_name(t)]
        for name in names or ["bare"]:
            self.catches.append(
                {
                    "file": self.rel,
                    "line": node.lineno,
                    "function": self._current_function(),
                    "exception": name,
                }
            )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "warn"
            and isinstance(func.value, ast.Name)
            and func.value.id == "warnings"
        ):
            category = "UserWarning"
            if len(node.args) >= 2:
                category = _node_name(node.args[1])
            for kw in node.keywords:
                if kw.arg == "category":
                    category = _node_name(kw.value)
            message = ""
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                message = node.args[0].value
            self.warnings.append(
                {
                    "file": self.rel,
                    "line": node.lineno,
                    "function": self._current_function(),
                    "category": category,
                    "message": message[:120],
                }
            )
        self.generic_visit(node)


def parse_exception_hierarchy(source_text: str, rel: str = "exceptions.py") -> list[dict[str, Any]]:
    """解析 exceptions.py 中的类定义并计算每个类的祖先类列表。"""
    tree = ast.parse(source_text)
    classes: list[dict[str, Any]] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes.append(
                {
                    "name": node.name,
                    "file": rel,
                    "line": node.lineno,
                    "bases": [_node_name(b) for b in node.bases],
                }
            )
    base_map = {c["name"]: c["bases"] for c in classes}

    def ancestors(name: str, seen: set[str] | None = None) -> list[str]:
        seen = seen or set()
        out: list[str] = []
        for base in base_map.get(name, []):
            if base not in seen:
                seen.add(base)
                out.append(base)
                out.extend(ancestors(base, seen))
        return out

    for c in classes:
        c["ancestors"] = ancestors(c["name"])
        c["is_request_exception"] = c["name"] == "RequestException" or "RequestException" in c["ancestors"]
        c["is_warning"] = c["name"].endswith("Warning")
    return classes


def parse_dunder_all(source_text: str) -> list[str]:
    """从 __init__.py 中解析 __all__ 列表。"""
    tree = ast.parse(source_text)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
        ):
            try:
                value = ast.literal_eval(node.value)
                return [str(x) for x in value]
            except (ValueError, TypeError):
                return []
    return []


def summarize_topic_support(
    raise_sites: list[dict[str, Any]],
    warning_sites: list[dict[str, Any]],
    exception_classes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """把异常抛出点 / 警告点按主题归类，并标注该主题在源码中定义的异常类。"""
    raise_counter: Counter[str] = Counter()
    raise_types: dict[str, set[str]] = defaultdict(set)
    warn_counter: Counter[str] = Counter()
    warn_types: dict[str, set[str]] = defaultdict(set)
    defined_types: dict[str, set[str]] = defaultdict(set)

    for site in raise_sites:
        topic = EXCEPTION_TOPIC.get(site["exception"])
        if topic:
            raise_counter[topic] += 1
            raise_types[topic].add(site["exception"])
    for site in warning_sites:
        topic = EXCEPTION_TOPIC.get(site["category"])
        if topic:
            warn_counter[topic] += 1
            warn_types[topic].add(site["category"])
    for cls in exception_classes:
        topic = EXCEPTION_TOPIC.get(cls["name"])
        if topic:
            defined_types[topic].add(cls["name"])

    rows: list[dict[str, Any]] = []
    for topic in TOPICS:
        rows.append(
            {
                "topic": topic,
                "raise_sites": raise_counter.get(topic, 0),
                "raise_exception_types": sorted(raise_types.get(topic, set())),
                "warning_sites": warn_counter.get(topic, 0),
                "warning_types": sorted(warn_types.get(topic, set())),
                "defined_exception_types": sorted(defined_types.get(topic, set())),
                "has_source_signal": bool(
                    raise_counter.get(topic, 0) or warn_counter.get(topic, 0) or defined_types.get(topic)
                ),
            }
        )
    rows.sort(key=lambda r: (r["raise_sites"] + r["warning_sites"], len(r["defined_exception_types"])), reverse=True)
    return rows


def analyze_source(source_dir: str | Path | None = None, top_n: int = 10) -> dict[str, Any]:
    """对 requests 源码目录做静态分析，返回可 JSON 序列化的结果字典。"""
    pkg_dir = Path(source_dir).resolve() if source_dir else default_requests_dir()
    if not pkg_dir.is_dir():
        raise FileNotFoundError(f"源码目录不存在：{pkg_dir}")

    py_files = sorted(p for p in pkg_dir.rglob("*.py") if "__pycache__" not in p.parts)
    if not py_files:
        raise FileNotFoundError(f"源码目录中没有 .py 文件：{pkg_dir}")

    modules: list[dict[str, Any]] = []
    all_classes: list[dict[str, Any]] = []
    all_functions: list[dict[str, Any]] = []
    raise_sites: list[dict[str, Any]] = []
    catches: list[dict[str, Any]] = []
    warning_sites: list[dict[str, Any]] = []
    exception_classes: list[dict[str, Any]] = []
    public_api: list[str] = []
    try:
        import requests as _requests

        version = getattr(_requests, "__version__", "")
    except Exception:  # pragma: no cover - 未安装 requests 时仍可分析指定目录
        version = ""

    for path in py_files:
        rel = path.relative_to(pkg_dir).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        if rel == "__init__.py":
            public_api = parse_dunder_all(text)
        tree = ast.parse(text, filename=rel)
        visitor = _SourceVisitor(rel)
        visitor.visit(tree)

        module_name = rel[:-3] if rel.endswith(".py") else rel
        modules.append(
            {
                "module": module_name,
                "file": rel,
                "lines": len(text.splitlines()),
                "classes": len(visitor.classes),
                "functions": len(visitor.functions),
                "raise_sites": len(visitor.raises),
                "catches": len(visitor.catches),
                "warnings": len(visitor.warnings),
                "max_complexity": max((f["complexity"] for f in visitor.functions), default=0),
            }
        )
        all_classes.extend(visitor.classes)
        all_functions.extend(visitor.functions)
        raise_sites.extend(visitor.raises)
        catches.extend(visitor.catches)
        warning_sites.extend(visitor.warnings)

        if rel == "exceptions.py":
            exception_classes = parse_exception_hierarchy(text, rel)

    public_exceptions = [
        c["name"] for c in exception_classes if c["is_request_exception"] and not c["name"].startswith("_")
    ]
    raise_by_exception = [
        {
            "exception": name,
            "count": count,
            "topic": EXCEPTION_TOPIC.get(name, "其他/标准异常"),
        }
        for name, count in Counter(s["exception"] for s in raise_sites).most_common()
    ]
    raise_by_module = sorted(
        ({"module": m["module"], "raise_sites": m["raise_sites"]} for m in modules if m["raise_sites"] > 0),
        key=lambda r: r["raise_sites"],
        reverse=True,
    )
    top_complex = sorted(all_functions, key=lambda f: f["complexity"], reverse=True)[:top_n]
    topic_support = summarize_topic_support(raise_sites, warning_sites, exception_classes)

    domain_raises = sum(1 for s in raise_sites if s["exception"] in EXCEPTION_TOPIC)
    complexities = [f["complexity"] for f in all_functions]
    return {
        "requests_version": version,
        "summary": {
            "files": len(modules),
            "lines": sum(m["lines"] for m in modules),
            "classes": len(all_classes),
            "functions": len(all_functions),
            "raise_sites": len(raise_sites),
            "domain_raise_sites": domain_raises,
            "catch_handlers": len(catches),
            "warning_sites": len(warning_sites),
            "exception_classes": len(exception_classes),
            "public_exceptions": len(public_exceptions),
            "public_api": len(public_api),
            "avg_complexity": round(sum(complexities) / len(complexities), 2) if complexities else 0.0,
            "max_complexity": max(complexities, default=0),
        },
        "modules": modules,
        "raise_sites": raise_sites,
        "raise_by_exception": raise_by_exception,
        "raise_by_module": raise_by_module,
        "warning_sites": warning_sites,
        "exception_classes": exception_classes,
        "public_exceptions": public_exceptions,
        "public_api": public_api,
        "top_complex_functions": top_complex,
        "topic_support": topic_support,
    }


def save_code_analysis(result: dict[str, Any], path: str | Path | None = None) -> Path:
    out = Path(path) if path else RESULTS_DIR / "code_analysis.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    res = analyze_source()
    s = res["summary"]
    print(f"requests {res['requests_version']} 源码静态分析：{s['files']} 个文件 / {s['lines']} 行 / "
          f"{s['functions']} 个函数 / {s['raise_sites']} 个异常抛出点")
    print("按模块：", [(m["module"], m["raise_sites"]) for m in res["raise_by_module"]])
    print("按异常：", [(r["exception"], r["count"]) for r in res["raise_by_exception"][:10]])