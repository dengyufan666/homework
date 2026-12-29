"""libcst 公共 API 静态分析模块单元测试。"""
import tempfile
import unittest
from pathlib import Path

from src.libcst_analysis import (
    analyze_with_libcst,
    parse_dunder_all_libcst,
    parse_reexports_libcst,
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
        """Fetch a url."""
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

INIT_SRC = '''from .core import Client
__all__ = ("Client",)
'''


class TestLibcstAnalysis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "exceptions.py").write_text(EXCEPTIONS_SRC, encoding="utf-8")
        (self.dir / "core.py").write_text(CORE_SRC, encoding="utf-8")
        (self.dir / "__init__.py").write_text(INIT_SRC, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_dunder_all_and_reexports(self):
        self.assertEqual(parse_dunder_all_libcst('__all__ = ("get", "Session")'), ["get", "Session"])
        self.assertEqual(parse_dunder_all_libcst("__all__ = ['a']"), ["a"])
        self.assertEqual(parse_dunder_all_libcst("x = 1\n"), [])
        reexports = parse_reexports_libcst(
            "from .core import Client as C, helper\nfrom . import packages\n"
        )
        self.assertEqual(reexports["C"], {"module": "core", "source_name": "Client"})
        self.assertEqual(reexports["helper"], {"module": "core", "source_name": "helper"})
        self.assertEqual(reexports["packages"]["module"], "")
        self.assertEqual(reexports["packages"]["source_name"], "packages")

    def test_analyze_synthetic(self):
        res = analyze_with_libcst(self.dir)
        s = res["summary"]
        self.assertEqual(s["files_parsed"], 3)
        self.assertEqual(s["classes"], 5)  # exceptions.py 4 个 + core.py 1 个
        self.assertEqual(s["functions"], 3)
        self.assertEqual(s["raise_sites"], 3)
        self.assertEqual(s["catches"], 1)
        self.assertEqual(s["warnings"], 1)
        self.assertEqual(s["public_classes"], 5)  # 4 个异常/警告类 + Client
        self.assertEqual(s["public_methods"], 1)  # _send 为私有方法被排除
        self.assertEqual(s["public_functions"], 1)  # warn_old

        # 与 ast 版逐项交叉校验
        cc = res["cross_check"]
        self.assertTrue(cc["all_match"])
        for field in ("files", "lines", "classes", "functions", "raise_sites", "catch_handlers", "warning_sites"):
            self.assertTrue(cc["fields"][field]["match"], field)
            self.assertEqual(cc["fields"][field]["ast"], cc["fields"][field]["libcst"])

        # 公开 API 导出：Client 应还原到 core.py 的类定义
        self.assertEqual([e["name"] for e in res["exports"]], ["Client"])
        export = res["exports"][0]
        self.assertEqual(export["kind"], "class")
        self.assertEqual(export["from_module"], "core")
        self.assertEqual(export["def_file"], "core.py")
        self.assertGreaterEqual(export["def_line"], 1)

        surface = {item["qualname"]: item for item in res["public_surface"]}
        self.assertIn("Client.fetch", surface)
        self.assertTrue(surface["Client.fetch"]["signature"].startswith("fetch(self, url, retries=3)"))
        self.assertTrue(surface["Client.fetch"]["has_docstring"])
        self.assertEqual(surface["Client.fetch"]["kind"], "method")

    def test_real_requests_source(self):
        res = analyze_with_libcst()
        s = res["summary"]
        self.assertGreaterEqual(s["files_parsed"], 19)
        self.assertGreaterEqual(s["raise_sites"], 50)
        self.assertGreater(s["public_functions"], 40)
        self.assertGreater(s["public_methods"], 50)
        self.assertEqual(s["public_api_exported"], 25)
        self.assertGreater(s["cst_nodes"], 50000)
        self.assertTrue(res["cross_check"]["all_match"])

        by_name = {e["name"]: e for e in res["exports"]}
        self.assertEqual(by_name["get"]["kind"], "function")
        self.assertEqual(by_name["get"]["def_file"], "api.py")
        self.assertEqual(by_name["Session"]["kind"], "class")
        self.assertEqual(by_name["Session"]["from_module"], "sessions")
        self.assertIn("(", by_name["get"]["signature"])
        self.assertIn("Response", by_name["get"]["signature"])


if __name__ == "__main__":
    unittest.main()