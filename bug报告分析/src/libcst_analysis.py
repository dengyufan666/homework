"""基于 libcst 的 requests 公共 API 静态分析（程序静态分析工具 · libcst 版）。

与基于标准库 ast 的 code_analysis.py 互补：
1. 用 libcst 的具体语法树（CST）重新遍历 requests 包全部 .py 文件，统计模块、类、函数、
   raise 抛出点、except 捕获与 warnings.warn 警告点，并与 ast 结果逐项交叉校验；
2. 借助 libcst 的 MetadataWrapper + PositionProvider 记录精确行号，提取顶层公开函数、
   公开类、公开方法的完整签名（参数列表、返回注解、装饰器、docstring）；
3. 解析 requests/__init__.py 的 __all__ 与 `from .xxx import yyy` 再导出语句，把每个
   公开导出名还原到其定义模块、定义行与签名，得到可核对的公共 API 清单。

输出 data/results/libcst_analysis.json，可脱离网络运行。
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import libcst as cst
from libcst.metadata import MetadataWrapper, ParentNodeProvider, PositionProvider

from .code_analysis import analyze_source, default_requests_dir
from .config import RESULTS_DIR

_CODE_MODULE = cst.Module([])


def _code(node: cst.CSTNode) -> str:
    """把任意 CST 节点还原为源码文本。"""
    return _CODE_MODULE.code_for_node(node)


def _norm(text: str) -> str:
    return " ".join(text.split())


def _expr_name(expr: cst.BaseExpression | None) -> str:
    """取 raise 目标异常类的简单名，规则与 ast 版 _node_name 保持一致。"""
    if expr is None:
        return "re-raise"
    if isinstance(expr, cst.Call):
        expr = expr.func
    if isinstance(expr, cst.Name):
        return expr.value
    if isinstance(expr, cst.Attribute):
        return expr.attr.value
    return _norm(_code(expr))


def _string_value(expr: cst.BaseExpression | None) -> str:
    if isinstance(expr, cst.SimpleString):
        value = expr.evaluated_value
        if isinstance(value, str):
            return value
    return ""


def _has_annotation(params: cst.Parameters) -> bool:
    items: list[cst.Param] = list(params.posonly_params) + list(params.params) + list(params.kwonly_params)
    if isinstance(params.star_arg, cst.Param):
        items.append(params.star_arg)
    if isinstance(params.star_kwarg, cst.Param):
        items.append(params.star_kwarg)
    return any(p.annotation is not None for p in items)


class _ModuleVisitor(cst.CSTVisitor):
    """遍历单个源文件的 CST，收集结构计数与公开项签名。"""

    METADATA_DEPENDENCIES = (PositionProvider, ParentNodeProvider)

    def __init__(self, rel: str) -> None:
        super().__init__()
        self.rel = rel
        self.class_stack: list[str] = []
        self.func_stack: list[str] = []
        self.node_count = 0
        self.classes: list[dict[str, Any]] = []
        self.functions: list[dict[str, Any]] = []
        self.public_items: list[dict[str, Any]] = []
        self.raises: list[dict[str, Any]] = []
        self.catch_count = 0
        self.warning_calls = 0

    # -- 基础计数 ---------------------------------------------------------
    def on_visit(self, node: cst.CSTNode) -> bool:
        self.node_count += 1
        return super().on_visit(node)

    def _line(self, node: cst.CSTNode) -> int:
        return self.get_metadata(PositionProvider, node).start.line

    def _qualname(self, name: str) -> str:
        return ".".join(self.class_stack + self.func_stack + [name])

    # -- 类与函数 ---------------------------------------------------------
    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        name = node.name.value
        line = self._line(node)
        self.classes.append({"name": name, "file": self.rel, "line": line})
        bases = ", ".join(_norm(_code(b.value)) for b in node.bases)
        doc = node.get_docstring(clean=True) or ""
        self.public_items.append(
            {
                "module": self.rel[:-3] if self.rel.endswith(".py") else self.rel,
                "qualname": self._qualname(name),
                "name": name,
                "kind": "class",
                "signature": f"class {name}({bases})" if bases else f"class {name}",
                "line": line,
                "decorators": [_norm(_code(d.decorator)) for d in node.decorators],
                "has_docstring": bool(doc),
                "annotated": False,
            }
        )
        self.class_stack.append(name)

    def leave_ClassDef(self, original_node: cst.ClassDef) -> None:
        self.class_stack.pop()

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        name = node.name.value
        line = self._line(node)
        qual = self._qualname(name)
        params = "(" + _norm(_code(node.params)) + ")"
        returns = _norm(_code(node.returns.annotation)) if node.returns is not None else ""
        is_async = node.asynchronous is not None
        signature = f"{'async ' if is_async else ''}{name}{params}"
        if returns:
            signature += f" -> {returns}"
        doc = node.get_docstring(clean=True) or ""
        self.functions.append({"qualname": qual, "file": self.rel, "line": line})
        self.public_items.append(
            {
                "module": self.rel[:-3] if self.rel.endswith(".py") else self.rel,
                "qualname": qual,
                "name": name,
                "kind": "method" if self.class_stack else "function",
                "signature": signature,
                "line": line,
                "decorators": [_norm(_code(d.decorator)) for d in node.decorators],
                "has_docstring": bool(doc),
                "annotated": bool(returns) or _has_annotation(node.params),
            }
        )
        self.func_stack.append(name)

    def leave_FunctionDef(self, original_node: cst.FunctionDef) -> None:
        self.func_stack.pop()

    # -- raise / except / warnings.warn -----------------------------------
    def visit_Raise(self, node: cst.Raise) -> None:
        message = ""
        if isinstance(node.exc, cst.Call):
            for arg in node.exc.args:
                if arg.keyword is None:
                    text = _string_value(arg.value)
                    if text:
                        message = text
                        break
        self.raises.append(
            {
                "file": self.rel,
                "line": self._line(node),
                "function": ".".join(self.class_stack + self.func_stack) or "<module>",
                "exception": _expr_name(node.exc),
                "message": message[:120],
            }
        )

    def visit_ExceptHandler(self, node: cst.ExceptHandler) -> None:
        if node.type is None:
            self.catch_count += 1  # 裸 except，与 ast 版的 "bare" 占位一致
        elif isinstance(node.type, cst.Tuple):
            self.catch_count += len(node.type.elements)
        else:
            self.catch_count += 1

    def visit_Call(self, node: cst.Call) -> None:
        func = node.func
        if (
            isinstance(func, cst.Attribute)
            and func.attr.value == "warn"
            and isinstance(func.value, cst.Name)
            and func.value.value == "warnings"
        ):
            self.warning_calls += 1


def parse_dunder_all_libcst(source_text: str) -> list[str]:
    """用 libcst 解析 __init__.py 中的 __all__（支持 tuple / list 字面量）。"""
    module = cst.parse_module(source_text)
    for stmt in module.body:
        if not isinstance(stmt, cst.SimpleStatementLine):
            continue
        for small in stmt.body:
            if not isinstance(small, cst.Assign):
                continue
            for target in small.targets:
                if isinstance(target.target, cst.Name) and target.target.value == "__all__":
                    value = small.value
                    if isinstance(value, (cst.Tuple, cst.List)):
                        names: list[str] = []
                        for element in value.elements:
                            text = _string_value(element.value)
                            if text:
                                names.append(text)
                        return names
    return []


def parse_reexports_libcst(source_text: str) -> dict[str, dict[str, str]]:
    """解析 __init__.py 中 `from .mod import name [as alias]` / `from . import mod` 再导出语句。

    返回：本地导出名 -> {"module": 来源模块, "source_name": 原名}。
    """
    module = cst.parse_module(source_text)
    out: dict[str, dict[str, str]] = {}
    for stmt in module.body:
        if not isinstance(stmt, cst.SimpleStatementLine):
            continue
        for small in stmt.body:
            if not isinstance(small, cst.ImportFrom) or not small.relative:
                continue
            if small.module is None:
                mod = ""
            elif isinstance(small.module, cst.Name):
                mod = small.module.value
            else:
                mod = _norm(_code(small.module))
            if isinstance(small.names, cst.ImportStar):
                continue
            for alias in small.names:
                src = alias.name.value if isinstance(alias.name, cst.Name) else _norm(_code(alias.name))
                local = src
                if alias.asname is not None and isinstance(alias.asname.name, cst.Name):
                    local = alias.asname.name.value
                out[local] = {"module": mod, "source_name": src}
    return out


def _public_top_items(visitor: _ModuleVisitor) -> list[dict[str, Any]]:
    """只保留顶层公开函数/类、公开类的公开方法（排除私有名与嵌套函数）。"""
    items: list[dict[str, Any]] = []
    for item in visitor.public_items:
        parts = item["qualname"].split(".")
        if any(part.startswith("_") for part in parts):
            continue
        if item["kind"] == "function" and len(parts) != 1:
            continue  # 跳过嵌套在函数内的局部函数
        if item["kind"] == "method" and len(parts) != 2:
            continue  # 只保留顶层类的直接方法
        items.append(item)
    return items


def analyze_with_libcst(
    source_dir: str | Path | None = None,
    ast_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """用 libcst 对 requests 源码做公共 API 静态分析，并返回与 ast 结果的交叉校验。"""
    pkg_dir = Path(source_dir).resolve() if source_dir else default_requests_dir()
    if not pkg_dir.is_dir():
        raise FileNotFoundError(f"源码目录不存在：{pkg_dir}")
    py_files = sorted(p for p in pkg_dir.rglob("*.py") if "__pycache__" not in p.parts)
    if not py_files:
        raise FileNotFoundError(f"源码目录中没有 .py 文件：{pkg_dir}")

    modules: list[dict[str, Any]] = []
    public_surface: list[dict[str, Any]] = []
    raise_sites: list[dict[str, Any]] = []
    exception_counter: Counter[str] = Counter()
    module_raise: dict[str, int] = defaultdict(int)
    total_nodes = 0
    total_lines = 0
    total_classes = 0
    total_functions = 0
    total_catches = 0
    total_warnings = 0
    init_text = ""
    top_by_module: dict[str, dict[str, dict[str, Any]]] = {}

    for path in py_files:
        rel = path.relative_to(pkg_dir).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        wrapper = MetadataWrapper(cst.parse_module(text))
        visitor = _ModuleVisitor(rel)
        wrapper.visit(visitor)

        lines = len(text.splitlines())
        module_name = rel[:-3] if rel.endswith(".py") else rel
        items = _public_top_items(visitor)
        top_by_module[module_name] = {}
        for item in items:
            public_surface.append(item)
            if item["kind"] in ("function", "class") and "." not in item["qualname"]:
                top_by_module[module_name][item["name"]] = item

        modules.append(
            {
                "module": module_name,
                "file": rel,
                "lines": lines,
                "cst_nodes": visitor.node_count,
                "classes": len(visitor.classes),
                "functions": len(visitor.functions),
                "raise_sites": len(visitor.raises),
                "catches": visitor.catch_count,
                "warnings": visitor.warning_calls,
                "public_items": len(items),
                "public_functions": sum(1 for i in items if i["kind"] == "function"),
                "public_classes": sum(1 for i in items if i["kind"] == "class"),
                "public_methods": sum(1 for i in items if i["kind"] == "method"),
            }
        )

        total_nodes += visitor.node_count
        total_lines += lines
        total_classes += len(visitor.classes)
        total_functions += len(visitor.functions)
        total_catches += visitor.catch_count
        total_warnings += visitor.warning_calls
        for r in visitor.raises:
            raise_sites.append(r)
            exception_counter[r["exception"]] += 1
            module_raise[module_name] += 1
        if rel == "__init__.py":
            init_text = text

    public_api = parse_dunder_all_libcst(init_text)
    reexports = parse_reexports_libcst(init_text)

    exports: list[dict[str, Any]] = []
    for name in public_api:
        info = reexports.get(name, {"module": "", "source_name": name})
        src_mod = info["module"]
        src_name = info["source_name"]
        item = top_by_module.get(src_mod, {}).get(src_name)
        if item is not None:
            exports.append(
                {
                    "name": name,
                    "from_module": src_mod,
                    "source_name": src_name,
                    "kind": item["kind"],
                    "def_file": item["module"] + ".py",
                    "def_line": item["line"],
                    "signature": item["signature"],
                }
            )
        elif src_mod == "":
            exports.append(
                {
                    "name": name,
                    "from_module": "(子模块)",
                    "source_name": src_name,
                    "kind": "module",
                    "def_file": src_name.replace(".", "/") + "/__init__.py",
                    "def_line": 0,
                    "signature": f"module {src_name}",
                }
            )
        else:
            # 在其它模块里按同名查找（处理多层再导出），找不到则记为变量/常量
            hit = None
            for mod_name, mapping in top_by_module.items():
                if src_name in mapping:
                    hit = (mod_name, mapping[src_name])
                    break
            if hit is not None:
                mod_name, item = hit
                exports.append(
                    {
                        "name": name,
                        "from_module": src_mod,
                        "source_name": src_name,
                        "kind": item["kind"],
                        "def_file": item["module"] + ".py",
                        "def_line": item["line"],
                        "signature": item["signature"],
                    }
                )
            else:
                exports.append(
                    {
                        "name": name,
                        "from_module": src_mod,
                        "source_name": src_name,
                        "kind": "variable",
                        "def_file": f"{src_mod}.py" if src_mod else "__init__.py",
                        "def_line": 0,
                        "signature": f"{src_name} = <赋值或实例>",
                    }
                )

    kinds = Counter(e["kind"] for e in exports)
    doc_items = [i for i in public_surface if i["kind"] in ("function", "method", "class")]
    doc_ratio = (
        round(sum(1 for i in doc_items if i["has_docstring"]) / len(doc_items), 4) if doc_items else 0.0
    )
    annotated_ratio = (
        round(sum(1 for i in doc_items if i["annotated"]) / len(doc_items), 4) if doc_items else 0.0
    )

    summary = {
        "files_parsed": len(modules),
        "lines": total_lines,
        "cst_nodes": total_nodes,
        "classes": total_classes,
        "functions": total_functions,
        "raise_sites": len(raise_sites),
        "catches": total_catches,
        "warnings": total_warnings,
        "public_api_exported": len(public_api),
        "resolved_exports": sum(1 for e in exports if e["kind"] != "variable" and e["kind"] != "module"),
        "export_functions": kinds.get("function", 0),
        "export_classes": kinds.get("class", 0),
        "export_variables": kinds.get("variable", 0),
        "export_modules": kinds.get("module", 0),
        "public_functions": sum(1 for i in public_surface if i["kind"] == "function"),
        "public_classes": sum(1 for i in public_surface if i["kind"] == "class"),
        "public_methods": sum(1 for i in public_surface if i["kind"] == "method"),
        "docstring_ratio": doc_ratio,
        "annotated_ratio": annotated_ratio,
    }

    # 与 ast 版逐项交叉校验
    if ast_result is None:
        ast_result = analyze_source(pkg_dir)
    a = ast_result["summary"]
    ast_raise_by_mod = {m["module"]: m["raise_sites"] for m in ast_result["raise_by_module"]}
    libcst_raise_by_mod = {m["module"]: m["raise_sites"] for m in modules if m["raise_sites"] > 0}
    ast_exc = {r["exception"]: r["count"] for r in ast_result["raise_by_exception"]}
    fields = {
        "files": {"ast": a["files"], "libcst": summary["files_parsed"]},
        "lines": {"ast": a["lines"], "libcst": summary["lines"]},
        "classes": {"ast": a["classes"], "libcst": summary["classes"]},
        "functions": {"ast": a["functions"], "libcst": summary["functions"]},
        "raise_sites": {"ast": a["raise_sites"], "libcst": summary["raise_sites"]},
        "catch_handlers": {"ast": a["catch_handlers"], "libcst": summary["catches"]},
        "warning_sites": {"ast": a["warning_sites"], "libcst": summary["warnings"]},
    }
    for value in fields.values():
        value["match"] = value["ast"] == value["libcst"]
    per_module_match = ast_raise_by_mod == libcst_raise_by_mod
    exception_match = ast_exc == dict(exception_counter)
    cross_check = {
        "fields": fields,
        "raise_by_module_match": per_module_match,
        "raise_by_exception_match": exception_match,
        "all_match": all(v["match"] for v in fields.values()) and per_module_match and exception_match,
    }

    try:
        import requests as _requests

        version = getattr(_requests, "__version__", "")
    except Exception:  # pragma: no cover
        version = ""

    return {
        "requests_version": version,
        "parser": "libcst",
        "libcst_version": getattr(cst, "__version__", ""),
        "summary": summary,
        "exports": exports,
        "public_surface": public_surface,
        "module_api": [
            {
                "module": m["module"],
                "public_functions": m["public_functions"],
                "public_classes": m["public_classes"],
                "public_methods": m["public_methods"],
                "public_items": m["public_items"],
            }
            for m in modules
            if m["public_items"] > 0
        ],
        "raise_sites": raise_sites,
        "cross_check": cross_check,
    }


def save_libcst_analysis(result: dict[str, Any], path: str | Path | None = None) -> Path:
    out = Path(path) if path else RESULTS_DIR / "libcst_analysis.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    res = analyze_with_libcst()
    s = res["summary"]
    cc = res["cross_check"]
    print(f"libcst 静态分析：{s['files_parsed']} 文件 / {s['cst_nodes']} 个 CST 节点 / "
          f"{s['public_functions']} 个公开函数 / {s['public_classes']} 个公开类 / {s['public_methods']} 个公开方法")
    print(f"__all__ 导出 {s['public_api_exported']} 项：function {s['export_functions']} / class {s['export_classes']} / "
          f"variable {s['export_variables']} / module {s['export_modules']}")
    print("与 ast 交叉校验：", {k: v["match"] for k, v in cc["fields"].items()},
          "| per-module:", cc["raise_by_module_match"], "| per-exception:", cc["raise_by_exception_match"])