# Cyber Ranger

个人兴趣助手的 **CLI**：定时或手动跑一条「每日管线」，把天气、GitHub 趋势、摩托资讯等拉下来，按 Skill 格式摘要，写到本地产物目录。

当前阶段：**CLI 优先**，不做 Web 控制台 / 多 Agent 平台。

设计备忘见同级目录 [`cyber-ranger-notes`](../cyber-ranger-notes)。

## 目标场景

| 场景 | 做法 |
| --- | --- |
| 追踪业界动态（GitHub 趋势等） | 工具拉取 → Skill 过滤偏好 → 摘要落盘 |
| 每日天气 | 只读天气工具 + 晨报固定小节 |
| 摩托车相关 | Skill 静态知识 + 可选 RSS / 资讯源 |

## 设计取舍（一句话）

从课程「数字员工平台」里只带走机制：**Skill（静态说明）+ 工具（动态事实）+ 调度与执行分离**；扔掉 SuperAgent、多租户、Connector 管理台等平台壳。

### 核心原则

1. **静态说明 ≠ 动态工具** — Skill 管口味与格式；天气 / trending 走 API，不写进 Skill  
2. **调度 ≠ 执行** — `cron` 只负责到点触发；真正干活是同一个 CLI 命令（手动也能复跑）  
3. **成功要分层** — 进程退出 0 ≠ 简报有用 / 已推送  
4. **最小权限** — 工具默认只读；密钥进 `.env`，不进仓库  

```text
cron / 手动
    │
    ▼
cyber-ranger brief          ← CLI 入口（调度与执行共用）
    │  注入 skills/*.md
    │  调天气 / GitHub / … 工具
    ▼
out/raw/… + out/briefings/YYYY-MM-DD.md
```

## 功能规划

### P0 · 每日管线（当前重点）

先跑通一条晨报。

- [x] 目录：`skills/`、`out/{raw,briefings}/`、`.env`
- [x] Skill：`persona.md`、`briefing-format.md`
- [x] 内嵌 MCP：天气 / 搜索 / 邮件（自 rog `my-mcp` 迁入）
- [ ] 晨报 Job 调用天气 + 搜索（或 GitHub）写 `out/raw/`
- [ ] 模型：按 Skill 生成 `out/briefings/日期.md`
- [ ] 定时：本机 `cron` / `systemd timer` 调 `cyber-ranger brief`

**验收**：连续 3 天不用手敲命令，固定路径能看到晨报。

### P1 · 工具化增强

- [x] Streamable HTTP MCP：`/weather/mcp`、`/search/mcp`、`/mail/mcp`
- [ ] GitHub trending 工具（可挂进同一进程或独立服务）
- [ ] Skill：`github-watch.md`（关注主题、黑名单）
- [ ] 客户端配置示例 / 本机 `mcp.json`（密钥 gitignore）

**验收**：只改 Skill、不改业务代码，能改变摘要口味。

### P2 · 摩托与推送

- [ ] `skills/motorcycle.md` + RSS / 固定资讯源
- [ ] 推送：邮件 MCP（Resend）或 Telegram / 打开本地 `out/`
- [ ] 失败通知：「今日简报未生成」

### P3 · 需要时再平台化

仅当你开始需要网页看历史、取消/重跑、Chat 与 Cron 共用同一 Job 时，再按需抄 Task/Automation 机制——**不要 fork 整份教学仓**。

### 明确不做（现阶段）

- SuperAgent / 多数字员工  
- FastAPI 控制面、Connector CRUD 管理台  
- Docker 隔离 Runtime、企业登录 / 多租户  

## 仓库形态（目标）

```text
cyber-ranger/
├── README.md
├── pyproject.toml
├── .env.example
├── skills/                 # 给模型看的领域说明（可版本管理）
│   ├── persona.md
│   ├── briefing-format.md
│   ├── github-watch.md
│   └── motorcycle.md
├── out/                    # 产物（默认 gitignore 内容）
│   ├── raw/                # 原始拉取，便于核对模型是否胡说
│   └── briefings/          # 成品 md
└── src/cyber_ranger/
    ├── __main__.py         # python -m cyber_ranger
    ├── cli.py              # CLI 入口
    ├── skills/             # 加载 / 列举 Skill
    ├── mcp/                # 天气 / 搜索 / 邮件 MCP（自 my-mcp 迁入）
    ├── tools/              # 供 brief 直连调用的封装（后续）
    └── jobs/
        └── brief.py        # 晨报管线
```

## 快速开始

```bash
uv sync

# 交互主界面（启动时自动拉起模块 + 校验 LLM）
uv run cyber-ranger
# ❯ 北京明天天气如何

# 非交互控制
uv run cyber-ranger start
uv run cyber-ranger status
uv run cyber-ranger status weather
uv run cyber-ranger restart
uv run cyber-ranger stop
```

配置放 `.env`（参考 `.env.example`）。密钥不提交。默认 MCP 端口 **8765**。

LLM：**优先 Strata**（`STRATA_*`），探活或对话失败则自动切 **DeepSeek**。

### 内嵌 MCP

由 rog 上 `Documents/my-mcp` 迁入，协议 **Streamable HTTP `2026-07-28`**。`start` 会后台拉起进程，状态写入 `.cyber-ranger/`。

| 端点 | 能力 |
| --- | --- |
| `/weather/mcp` | `search_locations` / `get_weather` / 预报等（和风） |
| `/search/mcp` | `web_search` / `extract_urls`（Tavily） |
| `/mail/mcp` | `send_email`（Resend） |

前台调试仍可用 `cyber-ranger mcp`。客户端接入见 [docs/mcp-client.md](docs/mcp-client.md)。

## 命令规划

| 命令 | 作用 | 阶段 |
| --- | --- | --- |
| `cyber-ranger` | 交互控制台：start/stop/restart/status… | P0 |
| `cyber-ranger start` / `stop` / `restart` | 后台拉起 / 终止 / 重启全部模块 | P0 |
| `cyber-ranger status [module]` | 检查 mcp / weather / search / mail | P0 |
| `cyber-ranger brief` | 跑一轮晨报管线 | P0 |
| `cyber-ranger skills list` | 列出 `skills/` | P0 |
| `cyber-ranger mcp` | 前台启动 MCP（调试用） | P0/P1 |
| `cyber-ranger push` | 推送已生成简报 | P2 |

定时示例（本机）：

```cron
0 8 * * * cd /path/to/cyber-ranger && uv run cyber-ranger brief
```

## 相关仓库

| 路径 | 关系 |
| --- | --- |
| [`cyber-ranger-notes`](../cyber-ranger-notes) | 设计笔记（Skill / MCP / 调度原则与清单） |
| [`superagent-python`](../superagent-python) | 课程控制面；只对照机制，不照搬产品 |
| [`deepseek-harness`](../deepseek-harness) | 内层 model↔tools 运行时参考 |

## 状态

CLI + 内嵌 MCP 已就位；晨报管线仍为占位，下一步把 brief 接到天气/搜索工具。

## 来源

MCP 实现迁自局域网 rog：`~/Documents/my-mcp`（天气 / Tavily / Resend + Streamable HTTP）。
