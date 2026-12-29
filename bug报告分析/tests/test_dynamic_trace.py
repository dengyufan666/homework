"""动态追踪模块单元测试（sys.settrace 调用聚合 + pysnooper 逐行日志，使用本机回环 HTTP 服务）。"""
import unittest
from pathlib import Path

from src.config import PROJECT_ROOT
from src.dynamic_trace import _PathMapper, parse_pysnooper_log, trace_requests_scenarios


class TestDynamicTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = trace_requests_scenarios()
        cls.by_name = {s["name"]: s for s in cls.result["scenarios"]}

    def test_path_mapper(self):
        pkg = Path("/tmp/fake/requests").resolve()
        if not str(pkg).startswith("/"):
            # Windows 下用真实临时路径测试
            pkg = Path.cwd()
        mapper = _PathMapper(pkg)
        self.assertEqual(mapper.rel(str(pkg / "models.py")), "models.py")
        self.assertIsNone(mapper.rel(str(pkg.parent / "requests_other" / "models.py")))

    def test_scenario_count_and_calls(self):
        self.assertEqual(self.result["summary"]["scenario_count"], 4)
        for s in self.result["scenarios"]:
            self.assertGreater(s["calls"], 10, msg=s["name"])
            self.assertGreater(s["unique_function_count"], 5, msg=s["name"])
            self.assertIn("sessions", s["module_calls"])

    def test_success_and_invalid_url(self):
        ok = self.by_name["成功请求（GET /ok）"]
        self.assertIsNone(ok["outcome_exception"])
        self.assertIn("HTTP 200", ok["output"])

        bad = self.by_name["缺少协议的非法 URL"]
        self.assertEqual(bad["outcome_exception"], "MissingSchema")
        self.assertTrue(any(e["exception"] == "MissingSchema" for e in bad["exception_events"]))

    def test_404_and_refused(self):
        s404 = self.by_name["404 响应并调用 raise_for_status"]
        self.assertEqual(s404["outcome_exception"], "HTTPError")
        self.assertTrue(any(e["exception"] == "HTTPError" for e in s404["exception_events"]))

        refused = self.by_name["连接被拒绝（本机空闲端口）"]
        self.assertIn(refused["outcome_exception"], ("ConnectionError", "ConnectTimeout"))
        self.assertGreater(len(refused["exception_events"]), 0)

    def test_parse_pysnooper_log(self):
        text = (
            "    Source path:... C:\\pkg\\models.py\n"
            "    Starting var:.. url = 'example.com/api'\n"
            "    10:00:00.000100 call       481     def prepare_url(\n"
            "    10:00:00.000200 line       492         if isinstance(url, bytes):\n"
            "    10:00:00.000300 line       514             raise MissingSchema(\n"
            "    10:00:00.000400 exception  514             raise MissingSchema(\n"
            "    Exception:..... requests.exceptions.MissingSchema...: No scheme supplied.\n"
            "    Call ended by exception\n"
            "    Elapsed time: 00:00:00.015817\n"
        )
        parsed = parse_pysnooper_log(text)
        self.assertEqual(parsed["events"], {"call": 1, "line": 2, "return": 0, "exception": 1})
        self.assertEqual(parsed["total_events"], 4)
        self.assertEqual(parsed["exception_type"], "MissingSchema")
        self.assertTrue(parsed["call_ended_by_exception"])
        self.assertEqual(parsed["exception_events"][0]["line"], 514)
        self.assertEqual(parsed["elapsed"], "00:00:00.015817")

    def test_pysnooper_section(self):
        p = self.result["pysnooper"]
        self.assertEqual(p["summary"]["scenarios"], 4)
        self.assertGreaterEqual(p["summary"]["logs_written"], 9)
        self.assertGreater(p["summary"]["total_events"], 100)
        self.assertGreaterEqual(p["summary"]["total_exception_events"], 3)
        self.assertEqual(p["targets"], [
            "sessions.Session.request",
            "models.PreparedRequest.prepare_url",
            "models.Response.raise_for_status",
        ])

        by_name = {s["name"]: s for s in p["scenarios"]}
        bad_targets = {t["target"]: t for t in by_name["缺少协议的非法 URL"]["targets"]}
        prep = bad_targets["models.PreparedRequest.prepare_url"]
        self.assertTrue(prep["executed"])
        self.assertEqual(prep["exception_type"], "MissingSchema")
        self.assertEqual(prep["events"]["exception"], 1)
        self.assertGreater(prep["events"]["line"], 5)
        self.assertTrue(any(e["line"] == 514 for e in prep["exception_events"]))
        self.assertTrue(prep["log_file"].startswith("data/results/pysnooper_logs/"))
        self.assertTrue((PROJECT_ROOT / prep["log_file"]).is_file())

        s404_targets = {t["target"]: t for t in by_name["404 响应并调用 raise_for_status"]["targets"]}
        self.assertEqual(s404_targets["models.Response.raise_for_status"]["exception_type"], "HTTPError")

        ok_targets = {t["target"]: t for t in by_name["成功请求（GET /ok）"]["targets"]}
        self.assertEqual(ok_targets["sessions.Session.request"]["events"]["return"], 1)
        self.assertFalse(ok_targets["models.Response.raise_for_status"]["executed"])


if __name__ == "__main__":
    unittest.main()