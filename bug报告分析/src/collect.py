"""GitHub Issue 数据采集器。

功能：
1. 通过 GitHub REST API 分页拉取 psf/requests 仓库全部 issue（含 PR，后续清洗阶段剔除）；
2. 原始响应按页落盘到 data/raw/page_XXXX.json，支持断点续传；
3. 支持并发抓取、失败重试、限流等待；
4. 支持 --proxy-prefix，在无法直连 api.github.com 的网络环境下通过转发代理访问
   （例如 https://gh-proxy.com/https://api.github.com/...）。

用法：
    python -m src.collect --workers 5
    python -m src.collect --workers 5 --proxy-prefix https://gh-proxy.com/
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
import urllib3

from .config import API_BASE, RAW_DIR, REPO

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_print_lock = threading.Lock()


def log(msg: str) -> None:
    with _print_lock:
        print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


class GitHubIssueCollector:
    """按页抓取 GitHub issues 的采集器（断点续传 + 并发 + 重试）。"""

    def __init__(
        self,
        repo: str = REPO,
        api_base: str = API_BASE,
        raw_dir: Path = RAW_DIR,
        proxy_prefix: str = "",
        per_page: int = 100,
        workers: int = 4,
        timeout: int = 120,
        verify: bool = True,
        token: str = "",
        max_pages: int | None = None,
    ) -> None:
        self.repo = repo
        self.api_base = api_base.rstrip("/")
        self.raw_dir = Path(raw_dir)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.proxy_prefix = proxy_prefix.rstrip("/") + "/" if proxy_prefix else ""
        self.per_page = per_page
        self.workers = max(1, workers)
        self.timeout = timeout
        self.verify = verify
        self.token = token
        self.max_pages = max_pages

        self.headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "requests-bug-pattern-analysis/1.0",
        }
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    # ------------------------------------------------------------------ URL
    def page_url(self, page: int) -> str:
        """拼出第 page 页的请求 URL（可带代理前缀）。"""
        target = (
            f"{self.api_base}/repos/{self.repo}/issues"
            f"?state=all&sort=created&direction=asc"
            f"&per_page={self.per_page}&page={page}"
        )
        return self.proxy_prefix + target if self.proxy_prefix else target

    def page_path(self, page: int) -> Path:
        return self.raw_dir / f"page_{page:04d}.json"

    # ---------------------------------------------------------------- fetch
    def fetch_page(self, page: int) -> list[dict]:
        """抓取单页并落盘；若本地已有合法缓存则直接读取。"""
        path = self.page_path(page)
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
            except (json.JSONDecodeError, OSError):
                pass  # 缓存损坏，重新抓取

        url = self.page_url(page)
        last_err: Exception | None = None
        for attempt in range(1, 5):
            try:
                resp = requests.get(
                    url, headers=self.headers, timeout=self.timeout, verify=self.verify
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if not isinstance(data, list):
                        raise ValueError(f"unexpected payload: {str(data)[:120]}")
                    tmp = path.with_suffix(".json.tmp")
                    tmp.write_bytes(resp.content)
                    os.replace(tmp, path)
                    log(f"page {page:03d} 抓取成功，{len(data)} 条")
                    return data
                if resp.status_code in (403, 429):
                    reset = resp.headers.get("X-RateLimit-Reset")
                    wait = 60
                    if reset and reset.isdigit():
                        wait = max(10, min(int(reset) - int(time.time()) + 5, 900))
                    log(f"page {page:03d} 被限流({resp.status_code})，等待 {wait}s")
                    time.sleep(wait)
                    continue
                if resp.status_code == 404:
                    log(f"page {page:03d} 返回 404，视为越界")
                    return []
                last_err = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:120]}")
            except Exception as exc:  # noqa: BLE001
                last_err = exc
            wait = 5 * (2 ** (attempt - 1))
            log(f"page {page:03d} 第 {attempt} 次失败：{last_err}，{wait}s 后重试")
            time.sleep(wait)
        raise RuntimeError(f"page {page} 抓取失败：{last_err}")

    # ------------------------------------------------------------ collect
    def collect_all(self) -> int:
        """并发按批抓取，直到某页返回条数小于 per_page（即最后一页）。"""
        fetched = 0
        page = 1
        done = False
        while not done:
            if self.max_pages and page > self.max_pages:
                break
            batch = list(range(page, page + self.workers))
            if self.max_pages:
                batch = [p for p in batch if p <= self.max_pages]
            with ThreadPoolExecutor(max_workers=len(batch)) as pool:
                futures = {pool.submit(self.fetch_page, p): p for p in batch}
                results: dict[int, list[dict]] = {}
                for fut in as_completed(futures):
                    p = futures[fut]
                    results[p] = fut.result()
            for p in batch:
                items = results.get(p, [])
                fetched += len(items)
                if len(items) < self.per_page:
                    done = True
            page += len(batch)
            log(f"已完成 {page - 1} 页，累计 {fetched} 条")
        return fetched

    def existing_pages(self) -> list[Path]:
        return sorted(self.raw_dir.glob("page_*.json"))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="抓取 psf/requests 全部 issue 原始数据")
    p.add_argument("--repo", default=REPO, help="owner/repo，默认 psf/requests")
    p.add_argument("--workers", type=int, default=4, help="并发页数，默认 4")
    p.add_argument("--per-page", type=int, default=100, help="每页条数，默认 100")
    p.add_argument("--timeout", type=int, default=120, help="单请求超时秒数")
    p.add_argument(
        "--proxy-prefix",
        default=os.environ.get("GITHUB_PROXY_PREFIX", ""),
        help="URL 前缀代理，例如 https://gh-proxy.com/",
    )
    p.add_argument("--insecure", action="store_true", help="跳过 TLS 证书校验")
    p.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""), help="GitHub Token")
    p.add_argument("--max-pages", type=int, default=None, help="最多抓取页数（调试用）")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    collector = GitHubIssueCollector(
        repo=args.repo,
        proxy_prefix=args.proxy_prefix,
        per_page=args.per_page,
        workers=args.workers,
        timeout=args.timeout,
        verify=not args.insecure,
        token=args.token,
        max_pages=args.max_pages,
    )
    total = collector.collect_all()
    log(f"采集完成：共 {total} 条 issue/PR，原始文件位于 {collector.raw_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())