"""z3-solver 符号分析模块单元测试。"""
import unittest

from src.symbolic_analysis import analyze_no_proxy, analyze_prepare_url, analyze_symbolic


class TestSymbolicAnalysis(unittest.TestCase):
    def test_prepare_url_properties(self):
        res = analyze_prepare_url()
        self.assertEqual(res["target"], "requests.models.PreparedRequest.prepare_url")
        self.assertEqual(len(res["variables"]), 7)
        self.assertEqual(res["summary"]["total"], 8)
        self.assertEqual(res["summary"]["verified"], 8)
        checks = {c["id"]: c for c in res["checks"]}
        # 可达性：MissingSchema 可达，witness 中无冒号、无 scheme
        self.assertEqual(checks["P1"]["result"], "sat")
        self.assertTrue(checks["P1"]["verified"])
        self.assertFalse(checks["P1"]["witness"]["colon"])
        self.assertFalse(checks["P1"]["witness"]["scheme"])
        # 不变式：含冒号 URL 永不触发 MissingSchema（unsat 即证明）
        self.assertEqual(checks["P2"]["result"], "unsat")
        self.assertTrue(checks["P2"]["verified"])
        # 划分完备
        self.assertTrue(checks["P8"]["verified"])

    def test_no_proxy_properties(self):
        res = analyze_no_proxy()
        self.assertEqual(res["target"], "requests.utils.should_bypass_proxies")
        self.assertEqual(res["summary"]["total"], 5)
        self.assertEqual(res["summary"]["verified"], 5)
        checks = {c["id"]: c for c in res["checks"]}
        self.assertEqual(checks["S1"]["result"], "unsat")  # '*' 通配不生效被证明
        self.assertEqual(checks["S2"]["result"], "unsat")  # 前导点等价
        self.assertEqual(checks["S3"]["result"], "sat")    # 相似域名存在反例
        self.assertIn("example.com", checks["S3"]["witness"]["host"])
        self.assertEqual(checks["S4"]["result"], "unsat")  # 修复后恒真
        self.assertEqual(checks["S5"]["result"], "sat")    # 修复前有反例

        cases = {(c["host"], c["entry"]): c for c in res["concrete_cases"]}
        self.assertTrue(cases[("sub.example.com", "example.com")]["actual"])
        self.assertTrue(cases[("sub.example.com", ".example.com")]["actual"])
        self.assertFalse(cases[("notexample.com", "example.com")]["actual"])
        self.assertFalse(cases[("example.com", "*")]["actual"])
        self.assertEqual(res["summary"]["concrete_ok"], len(res["concrete_cases"]))

    def test_analyze_symbolic_summary(self):
        res = analyze_symbolic()
        self.assertTrue(res["z3_version"])
        self.assertEqual(res["summary"]["total"], 13)
        self.assertEqual(res["summary"]["verified"], 13)


if __name__ == "__main__":
    unittest.main()