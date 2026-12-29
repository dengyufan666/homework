"""基于 z3-solver 的 requests 关键分支符号分析（程序静态分析工具 · 符号求解版）。

针对 bug 报告中占比最高的两类主题“URL 与参数”“代理 Proxy”，用 Z3 对 requests 的两个
核心判断逻辑做形式化验证：

1. prepare_url（models.py）的前置校验控制流：把 URL 特征抽象为布尔命题（是否含冒号、
   是否 http 前缀、解析出的 scheme/host 是否为空、是否 ASCII、是否 */. 开头、IDNA 是否
   成功），按源码语句顺序编码各条异常路径，用 Z3 判定每条路径的可达性、互斥性与完备性，
   并给出满足查询的反例赋值（witness）；
2. should_bypass_proxies（utils.py）的 no_proxy 主机名匹配规则：用 Z3 字符串理论
   （String / SuffixOf / Contains / ForAll）把 `host == e or host.endswith("." + e)` 的
   匹配谓词编码为公式，证明“前导点写法等价”“`*` 通配符不生效”“点边界不会误匹配相似域名”
   等性质，并验证“显式支持 * 通配符”的修复方案。

输出 data/results/symbolic_analysis.json，可脱离网络运行。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from z3 import (
    And,
    Bool,
    BoolVal,
    Concat,
    Contains,
    ForAll,
    Implies,
    Length,
    Not,
    Or,
    Solver,
    String,
    StringVal,
    SuffixOf,
    sat,
    simplify,
    unsat,
)

from .code_analysis import default_requests_dir
from .config import RESULTS_DIR

# ---------------------------------------------------------------------------
# 一、prepare_url 前置校验的布尔抽象模型
# ---------------------------------------------------------------------------

URL_VARS: list[tuple[str, str]] = [
    ("colon", "URL 字符串中含冒号 ':'"),
    ("http_prefix", "url.lower().startswith('http') 为真"),
    ("scheme", "parse_url(url) 返回的 scheme 非空"),
    ("host", "parse_url(url) 返回的 host 非空"),
    ("ascii_host", "host 全部为 ASCII 字符（unicode_is_ascii）"),
    ("wildcard_label", "host 以 '*' 或 '.' 开头"),
    ("idna_ok", "非 ASCII host 经 IDNA 编码成功（未抛 UnicodeError）"),
]

URL_ASSUMPTIONS: list[tuple[str, str]] = [
    ("scheme → colon", "parse_url 只有在 URL 含 ':' 时才可能解析出 scheme"),
    ("colon ∧ http_prefix → scheme", "含冒号且以 http 开头的 URL，urlparse 一定给出 http/https 等 scheme"),
]


def _url_model() -> dict[str, Any]:
    """构建 7 个布尔变量的 z3 表达式与五条路径公式。"""
    colon = Bool("colon")
    http_prefix = Bool("http_prefix")
    scheme = Bool("scheme")
    host = Bool("host")
    ascii_host = Bool("ascii_host")
    wildcard_label = Bool("wildcard_label")
    idna_ok = Bool("idna_ok")
    env = {
        "colon": colon,
        "http_prefix": http_prefix,
        "scheme": scheme,
        "host": host,
        "ascii_host": ascii_host,
        "wildcard_label": wildcard_label,
        "idna_ok": idna_ok,
    }
    assumptions = [Implies(scheme, colon), Implies(And(colon, http_prefix), scheme)]

    early_return = And(colon, Not(http_prefix))
    reach_parse = Not(early_return)
    missing_schema = And(reach_parse, Not(scheme))
    reach_host = And(reach_parse, scheme)
    invalid_url_host = And(reach_host, Not(host))
    reach_label = And(reach_host, host)
    bad_label = Or(
        And(reach_label, Not(ascii_host), Not(idna_ok)),
        And(reach_label, ascii_host, wildcard_label),
    )
    success = And(reach_label, Not(bad_label))

    outcomes = {
        "early_return": {
            "expr": early_return,
            "formula": "colon ∧ ¬http_prefix",
            "meaning": "非 HTTP scheme 提前返回，不抛异常",
        },
        "missing_schema": {
            "expr": missing_schema,
            "formula": "¬early_return ∧ ¬scheme",
            "meaning": "raise MissingSchema（No scheme supplied）",
        },
        "invalid_url_host": {
            "expr": invalid_url_host,
            "formula": "¬early_return ∧ scheme ∧ ¬host",
            "meaning": "raise InvalidURL（No host supplied）",
        },
        "invalid_url_label": {
            "expr": bad_label,
            "formula": "¬early_return ∧ scheme ∧ host ∧ [（¬ascii ∧ ¬idna_ok）∨（ascii ∧ wildcard）]",
            "meaning": "raise InvalidURL（URL has an invalid label）",
        },
        "success": {
            "expr": success,
            "formula": "¬early_return ∧ scheme ∧ host ∧ ¬bad_label",
            "meaning": "URL 校验通过，继续后续准备流程",
        },
    }
    return {"env": env, "assumptions": assumptions, "outcomes": outcomes}


def _bool_model(solver: Solver, env: dict[str, Any], completion_names: list[str]) -> dict[str, bool]:
    model = solver.model()
    return {name: bool(model.eval(env[name], model_completion=True)) for name in completion_names}


def analyze_prepare_url() -> dict[str, Any]:
    """用 z3 验证 prepare_url 前置校验的五条路径。"""
    m = _url_model()
    env = m["env"]
    assumptions = m["assumptions"]
    outcomes = m["outcomes"]
    all_names = [name for name, _ in URL_VARS]

    # “典型合法 URL”约束：除被查询变量外其余变量取常见值，使 witness 更直观
    typical = [env["host"], env["ascii_host"], Not(env["wildcard_label"]), env["idna_ok"]]

    checks: list[dict[str, Any]] = []

    def run_check(
        cid: str,
        name: str,
        kind: str,
        query: Any,
        expected: str,
        interpretation: str,
        witness_only: list[str] | None = None,
        extra: list[Any] | None = None,
        completion: list[str] | None = None,
    ) -> None:
        solver = Solver()
        solver.add(*assumptions)
        if extra:
            solver.add(*extra)
        solver.add(query)
        result = solver.check()
        status = "sat" if result == sat else ("unsat" if result == unsat else str(result))
        witness: dict[str, bool] | None = None
        if status == "sat":
            names = witness_only or all_names
            witness = _bool_model(solver, env, completion or all_names)
            if witness_only:
                witness = {k: witness[k] for k in witness_only}
        checks.append(
            {
                "id": cid,
                "name": name,
                "kind": kind,
                "expected": expected,
                "result": status,
                "verified": status == expected,
                "witness": witness,
                "interpretation": interpretation,
            }
        )

    # P1 可达性：MissingSchema 是否可达（无冒号的裸域名）
    run_check(
        "P1",
        "MissingSchema 路径可达",
        "reachability",
        outcomes["missing_schema"]["expr"],
        "sat",
        "无冒号的裸域名（如 example.com/api）不会提前返回，scheme 为空，触发 MissingSchema。",
        extra=[Not(env["colon"]), typical[0], typical[1], typical[2], typical[3]],
        completion=["colon", "http_prefix", "scheme", "host", "ascii_host", "wildcard_label", "idna_ok"],
    )

    # P2 不变式：含冒号的 URL 永远不会触发 MissingSchema
    run_check(
        "P2",
        "含冒号的 URL 永不触发 MissingSchema",
        "invariant",
        And(env["colon"], outcomes["missing_schema"]["expr"]),
        "unsat",
        "只要 URL 含 ':'：若是 http 前缀则 scheme 必存在；否则提前返回。因此 MissingSchema 只可能出现在无冒号的 URL 上。",
    )

    # P3 不变式：无冒号的 URL 不会走到 InvalidURL(No host supplied)
    run_check(
        "P3",
        "无冒号 URL 不会命中 InvalidURL（No host）",
        "invariant",
        And(Not(env["colon"]), outcomes["invalid_url_host"]["expr"]),
        "unsat",
        "scheme → colon，所以无冒号时先命中 MissingSchema，轮不到 host 判空；解释了“忘写 https://”时用户看到的总是不带协议的报错。",
    )

    # P4 互斥：MissingSchema 与 InvalidURL 不会同时成立
    run_check(
        "P4",
        "MissingSchema 与 InvalidURL 互斥",
        "mutual_exclusion",
        And(outcomes["missing_schema"]["expr"], Or(outcomes["invalid_url_host"]["expr"], outcomes["invalid_url_label"]["expr"])),
        "unsat",
        "源码按 if 顺序抛出并立即退出，两条异常路径不相交。",
    )

    # P5 提前返回的隔离性：非 HTTP scheme 提前返回后不会抛任何异常
    run_check(
        "P5",
        "非 HTTP scheme 提前返回后不抛异常",
        "invariant",
        And(
            outcomes["early_return"]["expr"],
            Or(
                outcomes["missing_schema"]["expr"],
                outcomes["invalid_url_host"]["expr"],
                outcomes["invalid_url_label"]["expr"],
            ),
        ),
        "unsat",
        "mailto:、data: 等非 HTTP scheme 走 early return，不参与后续校验，也不会抛 URL 相关异常。",
    )

    # P6 可达性：invalid label 路径可达（以 * 或 . 开头的 ASCII 主机名）
    run_check(
        "P6",
        "InvalidURL（invalid label）路径可达",
        "reachability",
        outcomes["invalid_url_label"]["expr"],
        "sat",
        "ASCII 主机名以 '*' 或 '.' 开头（wildcard_label）即触发 InvalidURL；非 ASCII 主机名 IDNA 失败同样触发。",
        witness_only=["colon", "http_prefix", "scheme", "host", "ascii_host", "wildcard_label", "idna_ok"],
        completion=["colon", "http_prefix", "scheme", "host", "ascii_host", "wildcard_label", "idna_ok"],
    )

    # P7 可达性：正常 URL 校验通过
    run_check(
        "P7",
        "正常 URL（success）路径可达",
        "reachability",
        outcomes["success"]["expr"],
        "sat",
        "含冒号、http 前缀、scheme/host 非空且主机名合法的 URL 通过前置校验。",
        extra=[env["colon"], env["http_prefix"], env["scheme"], typical[0], typical[1], typical[2], typical[3]],
    )

    # P8 完备性 + 两两互斥：五条路径构成对全部布尔赋值的一个划分
    names = list(outcomes)
    exprs = [outcomes[n]["expr"] for n in names]
    exhaustive_solver = Solver()
    exhaustive_solver.add(*assumptions)
    exhaustive_solver.add(Not(Or(*exprs)))
    exhaustive = exhaustive_solver.check() == unsat

    pairs_ok = True
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            s = Solver()
            s.add(*assumptions)
            s.add(And(exprs[i], exprs[j]))
            if s.check() != unsat:
                pairs_ok = False
    checks.append(
        {
            "id": "P8",
            "name": "五条路径两两互斥且穷尽全部取值",
            "kind": "partition",
            "expected": "unsat",
            "result": "unsat" if (exhaustive and pairs_ok) else "sat",
            "verified": exhaustive and pairs_ok,
            "witness": None,
            "interpretation": "在两条语义假设下，任意布尔赋值恰好落入 early_return / MissingSchema / InvalidURL(host) / InvalidURL(label) / success 之一，说明抽象模型没有遗漏分支。",
        }
    )

    verified = sum(1 for c in checks if c["verified"])
    return {
        "target": "requests.models.PreparedRequest.prepare_url",
        "source_location": "models.py:481",
        "method": "布尔抽象 + Z3 可满足性判定（SAT/UNSAT）",
        "variables": [{"name": n, "meaning": d} for n, d in URL_VARS],
        "assumptions": [{"formula": f, "meaning": d} for f, d in URL_ASSUMPTIONS],
        "outcomes": [
            {"name": k, "formula": v["formula"], "meaning": v["meaning"]} for k, v in outcomes.items()
        ],
        "checks": checks,
        "summary": {
            "total": len(checks),
            "verified": verified,
            "sat_checks": sum(1 for c in checks if c["result"] == "sat"),
            "unsat_checks": sum(1 for c in checks if c["result"] == "unsat"),
        },
    }


# ---------------------------------------------------------------------------
# 二、should_bypass_proxies 的 no_proxy 字符串匹配模型
# ---------------------------------------------------------------------------


def _match_expr(host: Any, entry: str) -> Any:
    """把源码规则翻译为 z3 字符串公式：e = entry.lstrip('.'); host == e or host.endswith('.' + e)。

    注意 z3 的 SuffixOf(suffix, whole) 第一个参数是后缀、第二个参数是整体。
    """
    e = entry.lstrip(".")
    return Or(host == StringVal(e), SuffixOf(Concat(StringVal("."), StringVal(e)), host))


def _match_fixed_expr(host: Any, entry: str) -> Any:
    """修复版规则：entry == '*' 时直接匹配任意主机名。"""
    if entry == "*":
        return BoolVal(True)
    return _match_expr(host, entry)


def analyze_no_proxy() -> dict[str, Any]:
    """用 z3 字符串理论验证 no_proxy 主机名匹配规则的关键性质。"""
    host = String("host")
    nonempty = Length(host) > 0
    checks: list[dict[str, Any]] = []

    def add(
        cid: str,
        name: str,
        kind: str,
        formula_text: str,
        query: Any,
        expected: str,
        interpretation: str,
        witness: dict[str, Any] | None = None,
    ) -> None:
        solver = Solver()
        solver.add(query)
        result = solver.check()
        status = "sat" if result == sat else ("unsat" if result == unsat else str(result))
        witness_value = witness
        if status == "sat" and witness_value is None:
            model = solver.model()
            value = model.eval(host, model_completion=True)
            witness_value = {"host": value.as_string() if hasattr(value, "as_string") else str(value)}
        checks.append(
            {
                "id": cid,
                "name": name,
                "kind": kind,
                "formula": formula_text,
                "expected": expected,
                "result": status,
                "verified": status == expected,
                "witness": witness_value,
                "interpretation": interpretation,
            }
        )

    # S1 证明：no_proxy="*" 对不含 '*' 的任意非空主机名都不匹配（* 通配符未实现）
    add(
        "S1",
        "no_proxy='*' 不匹配任何不含 '*' 的非空主机名",
        "invariant",
        "∀host: Length(host) > 0 ∧ ¬Contains(host, '*') → ¬match(host, '*')",
        Not(
            ForAll(
                [host],
                Implies(And(nonempty, Not(Contains(host, StringVal("*")))), Not(_match_expr(host, "*"))),
            )
        ),
        "unsat",
        "源码没有实现 '*' 通配语义：e='*' 时只有 host 恰为 '*' 或以 '.*' 结尾才匹配，普通域名永远不命中。这正是 issue 中“设置 NO_PROXY=* 仍然走代理”的根因。",
    )

    # S2 证明：带前导点与不带前导点的写法完全等价
    add(
        "S2",
        "前导点写法等价：'.example.com' 与 'example.com' 对所有主机名匹配结果相同",
        "equivalence",
        "∀host: match(host, '.example.com') == match(host, 'example.com')",
        Not(
            ForAll(
                [host],
                _match_expr(host, ".example.com") == _match_expr(host, "example.com"),
            )
        ),
        "unsat",
        "由于源码先做 host.lstrip('.')，两种写法被归一化为同一条规则，用户无需纠结前导点。",
    )

    # S3 反例（sat）：子串包含但不构成点边界的域名不会被误放行
    add(
        "S3",
        "仅子串包含 example.com 的相似域名不会被误匹配",
        "counterexample",
        "∃host: Contains(host, 'example.com') ∧ ¬match(host, 'example.com')",
        And(Contains(host, StringVal("example.com")), Not(_match_expr(host, "example.com")), nonempty),
        "sat",
        "点边界保证规则只匹配 example.com 本身或其子域，不会把 notexample.com、example.com.evil.org 之类的相似域名当成子域绕过代理。",
    )

    # S4 证明：修复方案（entry == '*' 直接返回 True）满足“任意非空主机名均匹配”
    add(
        "S4",
        "修复方案验证：显式支持 '*' 后所有非空主机名均匹配",
        "patch_verification",
        "∀host: Length(host) > 0 → match_fixed(host, '*')",
        Not(ForAll([host], Implies(nonempty, _match_fixed_expr(host, "*")))),
        "unsat",
        "若在循环前增加 `if '*' in no_proxy_hosts: return True`，则 'NO_PROXY=*' 的期望语义成立；Z3 证明修复后公式对任意非空主机名恒真。",
    )

    # S5 反例（sat）：修复前该公式不成立
    add(
        "S5",
        "修复前同一公式存在反例",
        "counterexample",
        "∃host: Length(host) > 0 ∧ ¬match(host, '*')",
        And(nonempty, Not(_match_expr(host, "*"))),
        "sat",
        "修复前存在大量反例主机名（求解器给出其中一个），与 S4 形成对照，说明该修复不是空改动。",
    )

    # 具体用例表
    cases = [
        ("example.com", "example.com", True, "完全相等"),
        ("sub.example.com", "example.com", True, "子域后缀匹配"),
        ("sub.example.com", ".example.com", True, "前导点被 lstrip 后等价"),
        ("notexample.com", "example.com", False, "仅字符串包含、无点边界，不匹配"),
        ("example.com.evil.org", "example.com", False, "后缀不是 .example.com，不匹配"),
        ("example.com", "*", False, "通配符未实现，不匹配"),
    ]
    concrete: list[dict[str, Any]] = []
    for h, entry, expected, note in cases:
        val = simplify(_match_expr(StringVal(h), entry))
        actual = bool(val)
        concrete.append(
            {"host": h, "entry": entry, "expected": expected, "actual": actual, "ok": actual == expected, "note": note}
        )

    verified = sum(1 for c in checks if c["verified"])
    return {
        "target": "requests.utils.should_bypass_proxies",
        "source_location": "utils.py:810",
        "method": "Z3 字符串理论（String / SuffixOf / Contains / ForAll）",
        "scope": "仅建模 no_proxy 主机名列表匹配（无端口，忽略 IPv4 CIDR 分支与 proxy_bypass 的系统回退）",
        "rule": "e = entry.lstrip('.'); match(host, entry) = (host == e) ∨ host.endswith('.' + e)",
        "checks": checks,
        "concrete_cases": concrete,
        "summary": {
            "total": len(checks),
            "verified": verified,
            "sat_checks": sum(1 for c in checks if c["result"] == "sat"),
            "unsat_checks": sum(1 for c in checks if c["result"] == "unsat"),
            "concrete_cases": len(concrete),
            "concrete_ok": sum(1 for c in concrete if c["ok"]),
        },
    }


def analyze_symbolic(source_dir: str | Path | None = None) -> dict[str, Any]:
    """运行两组 z3 符号分析并汇总。"""
    pkg_dir = Path(source_dir).resolve() if source_dir else default_requests_dir()
    if not pkg_dir.is_dir():
        raise FileNotFoundError(f"源码目录不存在：{pkg_dir}")
    try:
        import requests as _requests

        version = getattr(_requests, "__version__", "")
    except Exception:  # pragma: no cover
        version = ""
    url_part = analyze_prepare_url()
    proxy_part = analyze_no_proxy()
    total = url_part["summary"]["total"] + proxy_part["summary"]["total"]
    verified = url_part["summary"]["verified"] + proxy_part["summary"]["verified"]
    return {
        "requests_version": version,
        "engine": "z3-solver",
        "z3_version": _z3_version(),
        "summary": {"total": total, "verified": verified},
        "prepare_url": url_part,
        "no_proxy": proxy_part,
    }


def _z3_version() -> str:
    try:
        import z3

        return z3.get_version_string()
    except Exception:  # pragma: no cover
        return ""


def save_symbolic_analysis(result: dict[str, Any], path: str | Path | None = None) -> Path:
    out = Path(path) if path else RESULTS_DIR / "symbolic_analysis.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def _fmt_check(c: dict[str, Any]) -> str:
    witness = ""
    if c.get("witness"):
        witness = " witness=" + ",".join(f"{k}={v}" for k, v in c["witness"].items())
    return f"{c['id']} {c['name']}：{c['result']}（期望 {c['expected']}）{witness}"


if __name__ == "__main__":
    res = analyze_symbolic()
    print(f"z3 {res['z3_version']} 符号分析：{res['summary']['verified']}/{res['summary']['total']} 条性质验证通过")
    print("[prepare_url]")
    for item in res["prepare_url"]["checks"]:
        print("  " + _fmt_check(item))
    print("[no_proxy]")
    for item in res["no_proxy"]["checks"]:
        print("  " + _fmt_check(item))
    print("  具体用例：", [(c["host"], c["entry"], c["actual"]) for c in res["no_proxy"]["concrete_cases"]])