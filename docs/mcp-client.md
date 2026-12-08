# MCP Client 接入说明

本文说明如何让 **支持协议版本 `2026-07-28`** 的 MCP 客户端接入本仓库的服务。传输方式是 [Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)：无协议会话、无独立 GET 流，每个 JSON-RPC 请求单独一次 `POST`。

> 只支持 `2025-11-25` 及更早修订（依赖 `initialize` / `Mcp-Session-Id` / GET SSE）的客户端，不属于本文档目标范围。本服务虽可能对旧握手作出应答，但不保证兼容。

## 1. 先启动服务

```bash
uv sync
uv run cyber-ranger mcp
# 或只启天气：uv run cyber-ranger mcp -s weather
```

当前注册了天气、联网搜索与邮件发送，端点为：

```text
http://<主机>:8765/weather/mcp
http://<主机>:8765/search/mcp
http://<主机>:8765/mail/mcp
```

只有一个服务时，端点才是 `http://<主机>:8765/mcp`。默认端口为 `8765`（`MCP_PORT` 可改）。

`<主机>` 为本机 IP 或域名。服务从项目根目录 `.env` 读取上游 API 密钥与监听配置，客户端**不需要**持有和风、Tavily 或 Resend 凭据。

可选环境变量见根目录 `.env.example`（`MCP_HOST` / `MCP_PORT` / `MCP_PATH` / `MCP_AUTH_TOKEN` 等）。

## 2. 客户端需要满足的协议能力

| 要求 | 说明 |
| --- | --- |
| 协议版本 | 请求使用 `2026-07-28` |
| 传输 | Streamable HTTP：对 MCP 端点只发 `POST` |
| 无会话 | 不要依赖 `Mcp-Session-Id`；服务端不会下发会话 ID |
| 无 GET 流 | 对端点发 `GET` / `DELETE` 会得到 `405`，`Allow: POST` |
| 请求自描述 | 每条请求在 `params._meta` 中携带协议版本、客户端信息与能力 |
| 路由头 | 每条 `POST` 带 `MCP-Protocol-Version`、`Mcp-Method`；`tools/call` / `prompts/get` 等还需 `Mcp-Name` |

推荐使用官方 Tier 1 SDK（Python / TypeScript / Go / C#）中已支持 `2026-07-28` 的版本，由 SDK 自动补齐头与 `_meta`。

## 3. 配置客户端

客户端侧通常只需三项：

1. **URL**：例如 `http://<主机>:8000/weather/mcp` 或 `http://<主机>:8000/search/mcp`
2. **传输类型**：Streamable HTTP / HTTP（名称因客户端而异）
3. **鉴权头**（仅当服务端设置了 `MCP_AUTH_TOKEN`）：

```http
Authorization: Bearer <与 MCP_AUTH_TOKEN 相同的值>
```

不要把 token 写进会提交到版本库的配置文件。

示例（概念配置，字段名按你用的客户端调整）：

```json
{
  "mcpServers": {
    "weather": {
      "url": "http://192.168.1.10:8000/weather/mcp",
      "headers": {
        "Authorization": "Bearer <token>"
      }
    },
    "search": {
      "url": "http://192.168.1.10:8000/search/mcp",
      "headers": {
        "Authorization": "Bearer <token>"
      }
    },
    "mail": {
      "url": "http://192.168.1.10:8000/mail/mcp",
      "headers": {
        "Authorization": "Bearer <token>"
      }
    }
  }
}
```

若客户端支持「协议版本」选项，选 `2026-07-28`。若没有该选项且它只会发旧版 `initialize`，请换用支持新规范的客户端或 SDK。

## 4. 握手与调用顺序

新规范**不要求**先 `initialize`。可选先发现能力，再列工具、再调用：

1. （可选）`server/discover`
2. `tools/list` / `prompts/list`
3. `tools/call`（或 `prompts/get`）

每次都是独立 `POST`，可打到任意服务实例；服务端不维护协议层会话。

### 4.1 通用请求头

所有 JSON-RPC **请求**的 `POST` 至少包含：

```http
POST /mcp HTTP/1.1
Host: <主机>:8000
Content-Type: application/json
Accept: application/json, text/event-stream
MCP-Protocol-Version: 2026-07-28
Mcp-Method: <与 body.method 完全一致>
```

- `Accept` 必须同时声明 `application/json` 与 `text/event-stream`。
- `MCP-Protocol-Version` 必须与 body 里 `_meta["io.modelcontextprotocol/protocolVersion"]` 一致，否则 `400` + `HeaderMismatch`（`-32020`）。
- `tools/call`、`resources/read`、`prompts/get` 还必须带 `Mcp-Name`，且与 body 中的 `params.name` 或 `params.uri` 一致。

设置了 `MCP_AUTH_TOKEN` 时追加：

```http
Authorization: Bearer <token>
```

浏览器发起的请求若带 `Origin`，该 Origin 须为本机来源，或列在服务端 `MCP_ALLOWED_ORIGINS` 中，否则 `403`。普通非浏览器 MCP 客户端通常不发 `Origin`，不受影响。

### 4.2 `_meta` 信封

每个请求的 `params`（或按方法约定的位置）应带：

```json
{
  "_meta": {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientInfo": {
      "name": "your-client",
      "version": "1.0.0"
    },
    "io.modelcontextprotocol/clientCapabilities": {}
  }
}
```

### 4.3 示例：`server/discover`

```http
POST /mcp HTTP/1.1
Content-Type: application/json
Accept: application/json, text/event-stream
MCP-Protocol-Version: 2026-07-28
Mcp-Method: server/discover
```

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "server/discover",
  "params": {
    "_meta": {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientInfo": { "name": "example", "version": "0.1.0" },
      "io.modelcontextprotocol/clientCapabilities": {}
    }
  }
}
```

成功时一般为 `200` + `application/json`（或与该请求相关的 SSE）。结果中会列出 `supportedVersions` 等；`resultType` 应为 `complete`。响应中**没有** `Mcp-Session-Id`。

### 4.4 示例：`tools/list`

把上一节的 `Mcp-Method` / `method` 换成 `tools/list` 即可。结果里的 `tools` 含本服务注册的工具；同时带有缓存提示字段 `ttlMs`、`cacheScope`。

### 4.5 示例：`tools/call`

```http
POST /mcp HTTP/1.1
Content-Type: application/json
Accept: application/json, text/event-stream
MCP-Protocol-Version: 2026-07-28
Mcp-Method: tools/call
Mcp-Name: get_weather
```

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/call",
  "params": {
    "name": "get_weather",
    "arguments": {
      "location": "杭州",
      "days": 3
    },
    "_meta": {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientInfo": { "name": "example", "version": "0.1.0" },
      "io.modelcontextprotocol/clientCapabilities": {}
    }
  }
}
```

缺少 `Mcp-Name` 或与 body 不一致时，服务返回 `400` 与 `-32020`。

## 5. 本服务暴露的能力

### 天气（端点 `/weather/mcp`）

| 名称 | 作用 | 常用参数 |
| --- | --- | --- |
| `search_locations` | 按名称或经纬度搜地点 | `location`，可选 `adm`、`range_code`、`limit` |
| `get_weather` | 实况 + 未来几天（默认优先用这个） | `location`，可选 `days`（1–10，默认 3）、`adm`、`range_code` |
| `get_current_weather` | 仅实况 | `location`，可选 `adm`、`range_code` |
| `get_daily_forecast` | 每日预报 | `location`，可选 `days`（默认 7）、`adm`、`range_code` |
| `get_hourly_forecast` | 逐小时预报 | `location`，可选 `hours`（1–48，默认 12）、`adm`、`range_code` |

`location`：中文地名，或 `经度,纬度`（如 `116.41,39.92`）。重名加 `adm`。默认 `range_code=cn`；海外用 `all`。

### 提示词

| 名称 | 作用 |
| --- | --- |
| `weather_briefing` | 参数 `location`，生成查询并讲解天气的提示 |

### 联网搜索（端点 `/search/mcp`）

| 工具 | 作用 | 主要参数 |
| --- | --- | --- |
| `web_search` | 搜索网页 | `query`，可选 `max_results`、`search_depth`、`topic`、`time_range`、`include_answer`、`country`、`language` |
| `extract_urls` | 提取页面正文 | `urls`，可选 `query`、`extract_depth` |

| 名称 | 作用 |
| --- | --- |
| `research_brief` | 参数 `topic`，生成联网调研提示 |

### 邮件发送（端点 `/mail/mcp`）

| 工具 | 作用 | 主要参数 |
| --- | --- | --- |
| `send_email` | 经 Resend 发信 | `subject`；`text` 与 `html` 至少其一；用户指定时才传 `to`、`from_address`；可选 `cc`、`bcc`、`reply_to` |

| 名称 | 作用 |
| --- | --- |
| `compose_email` | 参数 `purpose`，可选 `recipient`，生成撰写并确认后再发送的提示 |

用户明确指定的收件人、发件人优先。省略 `to` 时使用服务端 `RESEND_DEFAULT_TO`；省略 `from_address` 时使用 Resend 默认发件人 `onboarding@resend.dev`（若配置了 `RESEND_DEFAULT_FROM` 则用该地址）。发件域名须已在 Resend 验证。

## 6. 用 curl 自检

把 `HOST` 换成实际地址；若启用了 token，取消注释 `Authorization` 行。多服务时路径带服务名。

```bash
HOST=http://127.0.0.1:8000

curl -sS -X POST "$HOST/search/mcp" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -H 'MCP-Protocol-Version: 2026-07-28' \
  -H 'Mcp-Method: tools/list' \
  # -H 'Authorization: Bearer <token>' \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/list",
    "params": {
      "_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientInfo": {"name": "curl", "version": "0"},
        "io.modelcontextprotocol/clientCapabilities": {}
      }
    }
  }'
```

预期：`200`，JSON（或 SSE 中的 JSON-RPC）里能看到 `web_search`、`extract_urls`。

调用搜索：

```bash
curl -sS -X POST "$HOST/search/mcp" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -H 'MCP-Protocol-Version: 2026-07-28' \
  -H 'Mcp-Method: tools/call' \
  -H 'Mcp-Name: web_search' \
  -d '{
    "jsonrpc": "2.0",
    "id": 2,
    "method": "tools/call",
    "params": {
      "name": "web_search",
      "arguments": {"query": "Model Context Protocol", "max_results": 3},
      "_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientInfo": {"name": "curl", "version": "0"},
        "io.modelcontextprotocol/clientCapabilities": {}
      }
    }
  }'
```

天气同理，把路径换成 `$HOST/weather/mcp`，工具名换成 `get_weather`。

调用发信（请换成真实收件人与已验证发件地址；确认后再执行）：

```bash
curl -sS -X POST "$HOST/mail/mcp" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -H 'MCP-Protocol-Version: 2026-07-28' \
  -H 'Mcp-Method: tools/call' \
  -H 'Mcp-Name: send_email' \
  -d '{
    "jsonrpc": "2.0",
    "id": 3,
    "method": "tools/call",
    "params": {
      "name": "send_email",
      "arguments": {
        "to": ["you@example.com"],
        "subject": "MCP mail 自检",
        "text": "这是一封来自 mail MCP 的测试邮件。",
        "from_address": "onboarding@resend.dev"
      },
      "_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientInfo": {"name": "curl", "version": "0"},
        "io.modelcontextprotocol/clientCapabilities": {}
      }
    }
  }'
```

## 7. 常见失败

| 现象 | 常见原因 |
| --- | --- |
| 连接失败 / 超时 | 服务未启动，或防火墙未放行 `MCP_PORT` |
| `401` + `WWW-Authenticate: Bearer` | 服务端设置了 `MCP_AUTH_TOKEN`，客户端未带或带错 |
| `403` Origin 不被允许 | 浏览器带了未放行的 `Origin`；追加到 `MCP_ALLOWED_ORIGINS` 或改用非浏览器客户端 |
| `405` | 对端点发了 `GET`/`DELETE`；应只使用 `POST` |
| `-32020` HeaderMismatch | 缺少或错写 `MCP-Protocol-Version` / `Mcp-Method` / `Mcp-Name`，或与 body 不一致 |
| 旧客户端一直 `initialize` 失败或行为异常 | 客户端不支持 `2026-07-28`；请换用支持该版本的 SDK/宿主 |

## 8. 参考

- [Streamable HTTP（2026-07-28）](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)
- [规范总览 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28)
- 本仓库根目录 `README.md`：安装、配置与工具一览
