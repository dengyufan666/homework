"""文本特征提取单元测试。"""
import unittest

from src.text_features import (
    classify_topics,
    count_template_fields,
    detect_template_fields,
    extract_versions,
    normalize_version,
)


class TestTextFeatures(unittest.TestCase):
    def test_template_fields_all(self):
        body = (
            "## Summary\nsomething broken\n"
            "## Expected Result\nworks\n"
            "## Actual Result\nfails\n"
            "## Reproduction Steps\n```python\nrequests.get('x')\n```\n"
            "## System Information\n$ python -m requests.help\n"
        )
        fields = detect_template_fields(body)
        self.assertTrue(all(fields.values()))
        self.assertEqual(count_template_fields(body), 5)

    def test_template_fields_partial(self):
        body = "Expected behavior: should return 200. Actual behavior: returns 500."
        fields = detect_template_fields(body)
        self.assertTrue(fields["Expected Result"])
        self.assertTrue(fields["Actual Result"])
        self.assertFalse(fields["Reproduction Steps"])
        self.assertEqual(count_template_fields(body), 2)

    def test_classify_topics_multi(self):
        topics = classify_topics("SSL error with proxy", "requests fails with certificate verify failed")
        self.assertIn("SSL/TLS 证书", topics)
        self.assertIn("代理 Proxy", topics)

    def test_classify_topics_empty(self):
        self.assertEqual(classify_topics("hello", "world"), [])

    def test_normalize_version(self):
        self.assertEqual(normalize_version("2.31.0"), "2.31")
        self.assertEqual(normalize_version("2.31"), "2.31")

    def test_extract_versions(self):
        text = "I am using requests 2.31.0 on Python 3.11 and requests/2.28.1"
        versions = extract_versions(text)
        self.assertIn("2.31", versions)
        self.assertIn("2.28", versions)

    def test_extract_versions_help_json(self):
        text = '"requests": {"version": "2.32.3"}, "urllib3": {"version": "2.2.1"}'
        self.assertEqual(extract_versions(text), ["2.32"])


if __name__ == "__main__":
    unittest.main()