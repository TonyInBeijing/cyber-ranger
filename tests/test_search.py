import unittest

from cyber_ranger.mcp.search.client import clamp_max_results, normalize_domains
from cyber_ranger.mcp.search.errors import TavilyError
from cyber_ranger.mcp.search.formatting import extract_result, web_search_result


class ClientHelperTests(unittest.TestCase):
    def test_clamps_max_results(self) -> None:
        self.assertEqual(clamp_max_results(3), 3)
        self.assertEqual(clamp_max_results(99), 20)
        with self.assertRaises(TavilyError):
            clamp_max_results(0)

    def test_normalize_domains(self) -> None:
        self.assertEqual(
            normalize_domains(["https://Wikipedia.org/", "wikipedia.org", "Example.COM"]),
            ["wikipedia.org", "example.com"],
        )


class FormattingTests(unittest.TestCase):
    def test_web_search_result(self) -> None:
        result = web_search_result(
            {
                "answer": "MCP 是一种让模型调用工具的协议。",
                "response_time": 0.42,
                "results": [
                    {
                        "title": "Model Context Protocol",
                        "url": "https://modelcontextprotocol.io",
                        "content": "MCP connects models to tools and data.",
                        "score": 0.91,
                    },
                    {
                        "title": "缺少 URL 的条目应被忽略",
                        "content": "no url",
                    },
                ],
            },
            query="什么是 MCP",
        )
        self.assertEqual(result.query, "什么是 MCP")
        self.assertEqual(len(result.results), 1)
        self.assertEqual(result.results[0].title, "Model Context Protocol")
        self.assertIn("MCP", result.summary)
        self.assertIn("modelcontextprotocol.io", result.summary)
        self.assertEqual(result.response_time_seconds, 0.42)

    def test_extract_result_partial_failure(self) -> None:
        result = extract_result(
            {
                "results": [
                    {
                        "url": "https://example.com/ok",
                        "raw_content": "# Hello\n\nWorld",
                    }
                ],
                "failed_results": [
                    {"url": "https://example.com/missing", "error": "Failed to retrieve content"}
                ],
                "response_time": 1.2,
            }
        )
        self.assertEqual(len(result.pages), 1)
        self.assertEqual(len(result.failed), 1)
        self.assertIn("成功提取 1 个页面", result.summary)
        self.assertIn("失败 1 个", result.summary)


if __name__ == "__main__":
    unittest.main()
