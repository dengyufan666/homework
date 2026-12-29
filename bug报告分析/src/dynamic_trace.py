"""requests 动态调用追踪（程序动态分析工具：sys.settrace + pysnooper）。

在本地回环地址启动一个临时 HTTP 服务（不访问外网），依次执行 4 个典型请求场景：
成功 GET /ok、404 响应后调用 raise_for_status、缺少协议的非法 URL、连接本机空闲端口。

两种互补的动态分析手段：
1. sys.settrace（标准库）：统计每次场景中进入 requests 包内部的函数调用次数、模块分布、
   唯一函数名首次出现顺序，以及 requests 源码帧上发生的异常事件（含被内部捕获的）；
2. pysnooper（逐行日志追踪）：对 Session.request、PreparedRequest.prepare_url、
   Response.raise_for_status 三个关键函数动态套上 pysnooper.snoop 装饰器，记录逐行
   执行轨迹（call / line / return / exception 事件），日志写入
   data/results/pysnooper_logs/，并解析为结构化事件计数与异常行号。

仅访问 127.0.0.1 回环地址，可脱离外网运行。
"""
from __future__ import annotations

import json
import os
import re
import socket
import sys
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from .config import PROJECT_ROOT, RESULTS_DIR

PYSNOOPER_LOG_DIR = RESULTS_DIR / "pysnooper_logs"

SCENARIO_SLUGS = ("s1_ok", "s2_404", "s3_invalid_url", "s4_refused")

# pysnooper 日志行：21:46:36.956078 call       557     def request(
_PYSNOOPER_EVENT_RE = re.compile(r"^\d{2}:\d{2}:\d{2}\.\d+\s+(call|line|return|exception)\s+(\d+)\s+(.*)$")


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/ok":
            body = b"ok"
            self.send_response(200)
        else:
            body = b"not found"
            self.send_response(404)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


class _PathMapper:
    """把源文件绝对路径映射为 requests 包内的相对路径，非包内文件返回 None。"""

    def __init__(self, pkg_dir: Path) -> None:
        self.prefix = os.path.normcase(str(pkg_dir.resolve())) + os.sep

    def rel(self, filename: str) -> str | None:
        fn = os.path.normcase(os.path.abspath(filename))
        if not fn.startswith(self.prefix):
            return None
        return fn[len(self.prefix):].replace("\\", "/")


def trace_scenario(
    name: str,
    func: Callable[[], dict[str, Any]],
    pkg_dir: Path,
    max_exception_events: int = 30,
) -> dict[str, Any]:
    """在 sys.settrace 下执行一个场景，返回追踪统计。"""
    mapper = _PathMapper(pkg_dir)
    module_calls: Counter[str] = Counter()
    unique_functions: list[str] = []
    seen: set[str] = set()
    exception_events: list[dict[str, Any]] = []
    exc_seen: set[tuple[str | None, int, str]] = set()
    state = {"calls": 0}

    def local_tracer(frame, event, arg):  # type: ignore[no-untyped-def]
        if event == "exception":
            exc_type = arg[0] if arg else None
            exc_name = getattr(exc_type, "__name__", str(exc_type))
            rel = mapper.rel(frame.f_code.co_filename)
            key = (rel, frame.f_lineno, exc_name)
            if rel is not None and key not in exc_seen and len(exception_events) < max_exception_events:
                exc_seen.add(key)
                exception_events.append(
                    {
                        "file": rel,
                        "line": frame.f_lineno,
                        "function": getattr(frame.f_code, "co_qualname", frame.f_code.co_name),
                        "exception": exc_name,
                    }
                )
        return local_tracer

    def global_tracer(frame, event, arg):  # type: ignore[no-untyped-def]
        if event != "call":
            return None
        rel = mapper.rel(frame.f_code.co_filename)
        if rel is None:
            return None
        state["calls"] += 1
        parts = rel.split("/")
        module = parts[0] if len(parts) > 1 else rel[:-3]
        module_calls[module] += 1
        qual = getattr(frame.f_code, "co_qualname", frame.f_code.co_name)
        if qual not in seen:
            seen.add(qual)
            unique_functions.append(qual)
        return local_tracer

    old_trace = sys.gettrace()
    sys.settrace(global_tracer)
    try:
        outcome = func()
    finally:
        sys.settrace(old_trace)

    return {
        "name": name,
        "output": outcome.get("output", ""),
        "outcome_exception": outcome.get("exception"),
        "calls": state["calls"],
        "unique_function_count": len(unique_functions),
        "unique_functions": unique_functions,
        "module_calls": dict(sorted(module_calls.items(), key=lambda kv: kv[1], reverse=True)),
        "modules_involved": len(module_calls),
        "exception_events": exception_events,
    }


def _start_local_server() -> tuple[ThreadingHTTPServer, threading.Thread]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _build_scenarios(base: str) -> list[tuple[str, Callable[[], dict[str, Any]]]]:
    """构造 4 个本地请求场景（闭包共享局部 HTTP 服务地址 base）。"""
    import requests

    def scenario_ok() -> dict[str, Any]:
        r = requests.get(base + "/ok", timeout=5)
        return {"output": f"HTTP {r.status_code}，正文 {len(r.content)} 字节", "exception": None}

    def scenario_404() -> dict[str, Any]:
        r = requests.get(base + "/missing", timeout=5)
        try:
            r.raise_for_status()
        except requests.HTTPError as exc:
            return {"output": f"HTTP {r.status_code}，raise_for_status 抛出 {type(exc).__name__}", "exception": type(exc).__name__}
        return {"output": f"HTTP {r.status_code}，未抛出异常", "exception": None}

    def scenario_invalid_url() -> dict[str, Any]:
        try:
            requests.get("example.com/api", timeout=5)
        except requests.exceptions.RequestException as exc:
            return {"output": f"抛出 {type(exc).__name__}", "exception": type(exc).__name__}
        return {"output": "未抛出异常", "exception": None}

    def scenario_refused() -> dict[str, Any]:
        port = _free_port()
        try:
            requests.get(f"http://127.0.0.1:{port}/", timeout=5)
        except requests.exceptions.RequestException as exc:
            return {"output": f"抛出 {type(exc).__name__}", "exception": type(exc).__name__}
        return {"output": "未抛出异常", "exception": None}

    return [
        ("成功请求（GET /ok）", scenario_ok),
        ("404 响应并调用 raise_for_status", scenario_404),
        ("缺少协议的非法 URL", scenario_invalid_url),
        ("连接被拒绝（本机空闲端口）", scenario_refused),
    ]


# ---------------------------------------------------------------------------
# pysnooper 逐行日志追踪
# ---------------------------------------------------------------------------


def _pysnooper_targets() -> list[tuple[str, type, str]]:
    """返回 (标签, 所属类, 方法名) 列表，import 延迟到调用时。"""
    from requests.models import PreparedRequest, Response
    from requests.sessions import Session

    return [
        ("sessions.Session.request", Session, "request"),
        ("models.PreparedRequest.prepare_url", PreparedRequest, "prepare_url"),
        ("models.Response.raise_for_status", Response, "raise_for_status"),
    ]


def parse_pysnooper_log(text: str) -> dict[str, Any]:
    """解析 pysnooper 日志文本，统计 call/line/return/exception 事件与异常行号。"""
    events: Counter[str] = Counter()
    exception_lines: list[dict[str, Any]] = []
    source_path = ""
    return_value = ""
    elapsed = ""
    exception_type = ""
    call_ended_by_exception = False

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("Source path:"):
            source_path = line.split(":", 1)[1].strip()
        elif line.startswith("Return value:"):
            return_value = line.split(":", 1)[1].strip()[:160]
        elif line.startswith("Elapsed time:"):
            elapsed = line.split(":", 1)[1].strip()
        elif line.startswith("Exception:"):
            raw = line.split(":", 1)[1].strip().lstrip(". ")
            head = raw.split(":", 1)[0].split("...", 1)[0].strip()
            exception_type = head.rsplit(".", 1)[-1]
        elif line.strip() == "Call ended by exception":
            call_ended_by_exception = True
        else:
            match = _PYSNOOPER_EVENT_RE.match(line)
            if not match:
                continue
            kind, lineno, source = match.group(1), int(match.group(2)), match.group(3).strip()
            events[kind] += 1
            if kind == "exception":
                exception_lines.append({"line": lineno, "source": source[:120]})

    return {
        "events": {k: int(events.get(k, 0)) for k in ("call", "line", "return", "exception")},
        "total_events": int(sum(events.values())),
        "exception_events": exception_lines,
        "exception_type": exception_type or None,
        "return_value": return_value,
        "elapsed": elapsed,
        "call_ended_by_exception": call_ended_by_exception,
        "source_path": source_path,
    }


def _run_pysnooper_scenarios(
    scenarios: list[tuple[str, Callable[[], dict[str, Any]]]],
    log_dir: Path,
) -> dict[str, Any]:
    """对 4 个场景分别套上 pysnooper.snoop 追踪关键函数，解析日志并汇总。"""
    import pysnooper

    log_dir.mkdir(parents=True, exist_ok=True)
    targets = _pysnooper_targets()
    results: list[dict[str, Any]] = []

    for idx, (name, fn) in enumerate(scenarios):
        slug = SCENARIO_SLUGS[idx] if idx < len(SCENARIO_SLUGS) else f"s{idx + 1}"
        saved: list[tuple[type, str, Any]] = []
        log_paths: dict[str, Path] = {}
        for label, cls, attr in targets:
            tslug = label.rsplit(".", 1)[-1]
            log_path = log_dir / f"{slug}__{tslug}.log"
            if log_path.exists():
                log_path.unlink()
            original = getattr(cls, attr)
            wrapped = pysnooper.snoop(output=str(log_path), overwrite=True, max_variable_length=80)(original)
            saved.append((cls, attr, original))
            setattr(cls, attr, wrapped)
            log_paths[label] = log_path
        try:
            fn()
        finally:
            for cls, attr, original in saved:
                setattr(cls, attr, original)

        target_rows: list[dict[str, Any]] = []
        for label, _cls, _attr in targets:
            log_path = log_paths[label]
            if log_path.exists():
                parsed = parse_pysnooper_log(log_path.read_text(encoding="utf-8", errors="replace"))
                executed = True
                rel_log = log_path.relative_to(PROJECT_ROOT).as_posix()
            else:
                parsed = {
                    "events": {"call": 0, "line": 0, "return": 0, "exception": 0},
                    "total_events": 0,
                    "exception_events": [],
                    "exception_type": None,
                    "return_value": "",
                    "elapsed": "",
                    "call_ended_by_exception": False,
                    "source_path": "",
                }
                executed = False
                rel_log = ""
            target_rows.append(
                {
                    "target": label,
                    "executed": executed,
                    "log_file": rel_log,
                    "events": parsed["events"],
                    "total_events": parsed["total_events"],
                    "exception_events": parsed["exception_events"],
                    "exception_type": parsed["exception_type"],
                    "return_value": parsed["return_value"],
                    "elapsed": parsed["elapsed"],
                    "call_ended_by_exception": parsed["call_ended_by_exception"],
                }
            )
        results.append(
            {
                "name": name,
                "targets": target_rows,
                "total_events": sum(t["total_events"] for t in target_rows),
                "exception_count": sum(t["events"]["exception"] for t in target_rows),
            }
        )

    return {
        "version": getattr(pysnooper, "__version__", ""),
        "targets": [label for label, _cls, _attr in targets],
        "log_dir": log_dir.relative_to(PROJECT_ROOT).as_posix(),
        "summary": {
            "scenarios": len(results),
            "logs_written": sum(1 for s in results for t in s["targets"] if t["executed"]),
            "total_events": sum(s["total_events"] for s in results),
            "total_exception_events": sum(s["exception_count"] for s in results),
        },
        "scenarios": results,
    }


def trace_requests_scenarios() -> dict[str, Any]:
    """运行 4 个本地场景，先后做 sys.settrace 调用聚合与 pysnooper 逐行追踪。"""
    import requests

    pkg_dir = Path(requests.__file__).resolve().parent
    server, _thread = _start_local_server()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    # 避免系统代理影响回环地址请求
    old_no_proxy = os.environ.get("NO_PROXY")
    old_no_proxy_lower = os.environ.get("no_proxy")
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    os.environ["no_proxy"] = "127.0.0.1,localhost"
    try:
        scenarios = _build_scenarios(base)
        results = [trace_scenario(name, fn, pkg_dir) for name, fn in scenarios]
        pysnooper_part = _run_pysnooper_scenarios(scenarios, PYSNOOPER_LOG_DIR)
    finally:
        server.shutdown()
        server.server_close()
        if old_no_proxy is None:
            os.environ.pop("NO_PROXY", None)
        else:
            os.environ["NO_PROXY"] = old_no_proxy
        if old_no_proxy_lower is None:
            os.environ.pop("no_proxy", None)
        else:
            os.environ["no_proxy"] = old_no_proxy_lower

    return {
        "requests_version": requests.__version__,
        "tracer": "sys.settrace（调用聚合）+ pysnooper（关键函数逐行日志）",
        "summary": {
            "scenario_count": len(results),
            "total_calls": sum(r["calls"] for r in results),
            "total_exception_events": sum(len(r["exception_events"]) for r in results),
            "modules_seen": sorted({m for r in results for m in r["module_calls"]}),
        },
        "scenarios": results,
        "pysnooper": pysnooper_part,
    }


def save_dynamic_trace(result: dict[str, Any], path: str | Path | None = None) -> Path:
    out = Path(path) if path else RESULTS_DIR / "dynamic_trace.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    res = trace_requests_scenarios()
    for s in res["scenarios"]:
        print(f"{s['name']}: {s['output']} | 调用 {s['calls']} 次 / 唯一函数 {s['unique_function_count']} | "
              f"异常事件 {[e['exception'] for e in s['exception_events']]}")
    print("汇总：", res["summary"])
    p = res["pysnooper"]
    print(f"pysnooper {p['version']}：{p['summary']}")
    for s in p["scenarios"]:
        for t in s["targets"]:
            if t["executed"]:
                print(f"  {s['name']} | {t['target']}: events={t['events']} exception={t['exception_type']}")