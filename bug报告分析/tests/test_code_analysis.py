"""ast 源码静态分析模块单元测试。"""
import tempfile
import unittest
from pathlib import Path

from src.code_analysis import (
    EXCEPTION_TOPIC,
    TOPICS,
    analyze_source,
    parse_dunder_all,
    parse_exception_hierarchy,
)

EXCEPTIONS_SRC = '''
class RequestException(IOError):
    pass

class InvalidURL(RequestException, ValueError):
    pass

class SSLError(RequestException):
    pass

class RequestsWarning(Warning):
    pass
'''

CORE_SRC = '''
import warnings

class Client:
    def fetch(self, url, retries=3):
        for i in range(retries):
            if not url:
                raise InvalidURL("bad url")
        try:
            return self._send(url)
        except ValueError:
            raise

    def _send(self, url):
        raise SSLError("cert failed")

def warn_old():
    warnings.warn("old", RequestsWarning)
'''


class TestCodeAnalysis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "exceptions.py").write_text(EXCEPTIONS_SRC, encoding="utf-8")
        (self.dir / "__init__.py").write_text('__all__ = ["get", "Session"]\n', encoding="utf-8")
        (self.dir / "core.py").write_text(CORE_SRC, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_exception_hierarchy(self):
        classes = parse_exception_hierarchy(EXCEPTIONS_SRC)
        by_name = {c["name"]: c for c in classes}
        self.assertIn("InvalidURL", by_name)
        self.assertIn("RequestException", by_name["InvalidURL"]["ancestors"])
        self.assertIn("ValueError", by_name["InvalidURL"]["ancestors"])
        self.assertTrue(by_name["InvalidURL"]["is_request_exception"])
        self.assertTrue(by_name["RequestsWarning"]["is_warning"])
        self.assertFalse(by_name["RequestsWarning"]["is_request_exception"])

    def test_parse_dunder_all(self):
        self.assertEqual(parse_dunder_all('__all__ = ["get", "Session"]\n'), ["get", "Session"])
        self.assertEqual(parse_dunder_all("x = 1\n"), [])

    def test_analyze_source_synthetic(self):
        res = analyze_source(self.dir)
        s = res["summary"]
        self.assertEqual(s["files"], 3)
        self.assertEqual(s["classes"], 5)  # exceptions.py 4 个 + core.py 1 个
        self.assertEqual(s["functions"], 3)
        self.assertEqual(s["raise_sites"], 3)
        self.assertEqual(s["warning_sites"], 1)

        excs = {r["exception"]: r["count"] for r in res["raise_by_exception"]}
        self.assertEqual(excs["InvalidURL"], 1)
        self.assertEqual(excs["SSLError"], 1)
        self.assertEqual(excs["re-raise"], 1)

        funcs = {f["qualname"]: f for f in res["top_complex_functions"]}
        self.assertEqual(funcs["Client.fetch"]["complexity"], 4)
        self.assertEqual(funcs["Client._send"]["complexity"], 1)

        warn = res["warning_sites"][0]
        self.assertEqual(warn["category"], "RequestsWarning")
        self.assertEqual(warn["function"], "warn_old")

        topics = {r["topic"]: r for r in res["topic_support"]}
        self.assertEqual(topics["URL 与参数"]["raise_sites"], 1)
        self.assertIn("InvalidURL", topics["URL 与参数"]["raise_exception_types"])
        self.assertEqual(topics["SSL/TLS 证书"]["raise_sites"], 1)
        self.assertTrue(topics["SSL/TLS 证书"]["has_source_signal"])
        self.assertFalse(topics["文件上传 Multipart"]["has_source_signal"])

    def test_topic_tables_consistent(self):
        self.assertEqual(len(TOPICS), 16)
        self.assertEqual(len(set(TOPICS)), 16)
        self.assertTrue(set(EXCEPTION_TOPIC.values()).issubset(set(TOPICS)))

    def test_real_requests_source(self):
        res = analyze_source()
        s = res["summary"]
        self.assertGreaterEqual(s["files"], 19)
        self.assertGreaterEqual(s["raise_sites"], 50)
        self.assertGreater(s["functions"], 200)
        self.assertIn("get", res["public_api"])
        self.assertIn("Session", res["public_api"])
        self.assertIn("adapters", [m["module"] for m in res["raise_by_module"]])
        self.assertTrue(res["requests_version"])
        self.assertGreaterEqual(len(res["public_exceptions"]), 15)


if __name__ == "__main__":
    unittest.main()