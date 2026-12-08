import unittest

from starlette.testclient import TestClient

from cyber_ranger.mcp.config import Settings
from cyber_ranger.mcp.http_app import build_http_app, build_project_app, pattern_match
from cyber_ranger.mcp.search.server import mcp as search_mcp
from cyber_ranger.mcp.weather.server import mcp

PROTOCOL = "2026-07-28"


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "qweather_api_key": "test-key",
        "qweather_api_host": "example.qweatherapi.com",
        "tavily_api_key": "tvly-test-key",
        "mcp_host": "0.0.0.0",
        "mcp_port": 8000,
        "mcp_auth_token": "",
    }
    values.update(overrides)
    return Settings(**values)


def _discover_body() -> dict[str, object]:
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "server/discover",
        "params": {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": PROTOCOL,
                "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "0"},
                "io.modelcontextprotocol/clientCapabilities": {},
            }
        },
    }


def _headers(**extra: str) -> dict[str, str]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "MCP-Protocol-Version": PROTOCOL,
        "Mcp-Method": "server/discover",
    }
    headers.update(extra)
    return headers


class PatternTests(unittest.TestCase):
    def test_wildcard_port_and_exact_base(self) -> None:
        patterns = ["http://127.0.0.1:*"]
        self.assertTrue(pattern_match("http://127.0.0.1:8000", patterns))
        self.assertTrue(pattern_match("http://127.0.0.1", patterns))
        self.assertFalse(pattern_match("http://127.0.0.1.evil.test", patterns))
        self.assertFalse(pattern_match("https://evil.example", patterns))


class StreamableHttpTests(unittest.TestCase):
    def test_discover_is_stateless_json_post(self) -> None:
        app = build_http_app(mcp, _settings())
        with TestClient(app) as client:
            response = client.post("/mcp", headers=_headers(), json=_discover_body())

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("application/json"))
        self.assertNotIn("mcp-session-id", {name.lower() for name in response.headers})
        payload = response.json()
        self.assertEqual(payload["jsonrpc"], "2.0")
        self.assertEqual(payload["id"], 1)
        self.assertIn(PROTOCOL, payload["result"]["supportedVersions"])
        self.assertEqual(payload["result"]["resultType"], "complete")

    def test_tools_list(self) -> None:
        body = _discover_body()
        body["method"] = "tools/list"
        app = build_http_app(mcp, _settings())
        with TestClient(app) as client:
            response = client.post(
                "/mcp",
                headers=_headers(**{"Mcp-Method": "tools/list"}),
                json=body,
            )
        self.assertEqual(response.status_code, 200)
        names = {tool["name"] for tool in response.json()["result"]["tools"]}
        self.assertIn("get_weather", names)
        self.assertIn("search_locations", names)

    def test_get_is_rejected(self) -> None:
        app = build_http_app(mcp, _settings())
        with TestClient(app) as client:
            response = client.get("/mcp", headers=_headers())
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.headers["allow"], "POST")

    def test_browser_origin_is_forbidden(self) -> None:
        app = build_http_app(mcp, _settings())
        with TestClient(app) as client:
            rejected = client.post(
                "/mcp",
                headers=_headers(Origin="https://evil.example"),
                json=_discover_body(),
            )
            allowed = client.post(
                "/mcp",
                headers=_headers(Origin="http://127.0.0.1:8000"),
                json=_discover_body(),
            )
        self.assertEqual(rejected.status_code, 403)
        self.assertIsNone(rejected.json()["id"])
        self.assertEqual(allowed.status_code, 200)

    def test_bearer_token(self) -> None:
        app = build_http_app(mcp, _settings(mcp_auth_token="secret-token"))
        with TestClient(app) as client:
            missing = client.post("/mcp", headers=_headers(), json=_discover_body())
            wrong = client.post(
                "/mcp",
                headers=_headers(Authorization="Bearer other"),
                json=_discover_body(),
            )
            ok = client.post(
                "/mcp",
                headers=_headers(Authorization="Bearer secret-token"),
                json=_discover_body(),
            )
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(missing.headers["www-authenticate"], "Bearer")
        self.assertEqual(ok.status_code, 200)
        self.assertNotIn("mcp-session-id", {name.lower() for name in ok.headers})


class ProjectMountTests(unittest.TestCase):
    def test_multi_server_paths(self) -> None:
        app = build_project_app(
            {"search": search_mcp, "weather": mcp},
            _settings(),
        )
        with TestClient(app) as client:
            weather = client.post("/weather/mcp", headers=_headers(), json=_discover_body())
            search_body = _discover_body()
            search_body["method"] = "tools/list"
            search = client.post(
                "/search/mcp",
                headers=_headers(**{"Mcp-Method": "tools/list"}),
                json=search_body,
            )

        self.assertEqual(weather.status_code, 200)
        self.assertEqual(search.status_code, 200)
        names = {tool["name"] for tool in search.json()["result"]["tools"]}
        self.assertIn("web_search", names)
        self.assertIn("extract_urls", names)
