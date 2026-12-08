"""从环境变量和项目 .env 读取配置。"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_env_file() -> Path | None:
    """从当前目录和本包位置向上查找项目 .env。"""
    override = os.environ.get("CYBER_RANGER_ENV_FILE")
    if override:
        path = Path(override).expanduser()
        return path if path.is_file() else None

    starts = [Path.cwd(), Path(__file__).resolve().parent]
    seen: set[Path] = set()
    for start in starts:
        for directory in [start, *start.parents]:
            if directory in seen:
                continue
            seen.add(directory)
            candidate = directory / ".env"
            if candidate.is_file():
                return candidate
            if (directory / "pyproject.toml").is_file() and directory != start:
                break
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", env_file_encoding="utf-8")

    qweather_api_key: str = ""
    qweather_api_host: str = ""
    qweather_lang: str = "zh"

    tavily_api_key: str = ""

    resend_api_key: str = ""
    # 可选。用户未指定发件人且本项非空时，优先于 Resend 默认发件人 onboarding@resend.dev
    resend_default_from: str = ""
    # 用户未指定收件人时使用。单个邮箱，或多个邮箱用逗号分隔
    resend_default_to: str = ""

    # Streamable HTTP（协议 2026-07-28）。默认监听所有网卡，供远程客户端直接连接。
    mcp_host: str = "0.0.0.0"
    # 避开常见 8000 占用；可用 MCP_PORT 覆盖
    mcp_port: int = Field(default=8765, ge=1, le=65535)
    mcp_path: str = "/mcp"
    mcp_auth_token: str = ""
    # 逗号分隔。Host 允许列表留空时不限制 Host；Origin 在默认本地来源之外追加。
    mcp_allowed_hosts: str = ""
    mcp_allowed_origins: str = ""

    # LLM：默认优先 Strata，不可用时回退 DeepSeek
    strata_api_key: str = ""
    strata_api_host_openai: str = ""
    strata_model_name: str = ""
    deepseek_api_key: str = ""
    deepseek_api_host_openai: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    @field_validator("mcp_path")
    @classmethod
    def _normalize_mcp_path(cls, value: str) -> str:
        path = value.strip() or "/mcp"
        if not path.startswith("/"):
            path = f"/{path}"
        return path


def split_csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def load_settings() -> Settings:
    return Settings(_env_file=find_env_file())


def require_qweather(settings: Settings) -> None:
    if not settings.qweather_api_key.strip() or not settings.qweather_api_host.strip():
        raise ValueError(
            "未配置和风天气。请在项目 .env 中设置 QWEATHER_API_KEY 和 QWEATHER_API_HOST。"
        )


def require_tavily(settings: Settings) -> None:
    if not settings.tavily_api_key.strip():
        raise ValueError("未配置 Tavily。请在项目 .env 中设置 TAVILY_API_KEY。")


def require_resend(settings: Settings) -> None:
    if not settings.resend_api_key.strip():
        raise ValueError("未配置 Resend。请在项目 .env 中设置 RESEND_API_KEY。")

