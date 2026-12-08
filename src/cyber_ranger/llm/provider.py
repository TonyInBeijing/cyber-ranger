"""Resolve and probe OpenAI-compatible LLM endpoints."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from cyber_ranger.mcp.config import Settings, load_settings


@dataclass
class ActiveLLM:
    name: str  # strata | deepseek
    base_url: str
    api_key: str
    model: str
    # Strata (Qwen) 对 OpenAI tools 不稳定，走 JSON 协议；DeepSeek 走原生 tools
    native_tools: bool
    note: str = ""


def probe_models(base_url: str, api_key: str) -> tuple[bool, str]:
    base = base_url.rstrip("/")
    if not base or not api_key.strip():
        return False, "未配置 host 或 api key"
    try:
        with httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0), trust_env=True) as client:
            response = client.get(
                f"{base}/models",
                headers={"Authorization": f"Bearer {api_key}"},
            )
        if response.status_code >= 400:
            return False, f"HTTP {response.status_code}"
        return True, "ok"
    except httpx.HTTPError as exc:
        return False, f"{exc.__class__.__name__}: {exc}"


def probe_chat(base_url: str, api_key: str, model: str) -> tuple[bool, str]:
    """用一次极短 completion 验证推理服务真正可用。"""
    base = base_url.rstrip("/")
    if not (base and api_key.strip() and model.strip()):
        return False, "未配置 host / key / model"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 8,
        "temperature": 0,
    }
    try:
        with httpx.Client(timeout=httpx.Timeout(45.0, connect=5.0), trust_env=True) as client:
            response = client.post(
                f"{base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if response.status_code >= 400:
            return False, f"HTTP {response.status_code}: {response.text[:160]}"
        data = response.json()
        choices = data.get("choices") if isinstance(data, dict) else None
        if not choices:
            return False, "响应无 choices"
        return True, "ok"
    except httpx.HTTPError as exc:
        return False, f"{exc.__class__.__name__}: {exc}"
    except ValueError as exc:
        return False, f"invalid json: {exc}"


def chat_completion(
    llm: ActiveLLM,
    messages: list[dict],
    *,
    tools: list[dict] | None = None,
    tool_choice: str | dict | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.3,
) -> dict:
    payload: dict = {
        "model": llm.model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if tools and llm.native_tools:
        payload["tools"] = tools
        if tool_choice is not None:
            payload["tool_choice"] = tool_choice

    url = f"{llm.base_url.rstrip('/')}/chat/completions"
    with httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0), trust_env=True) as client:
        response = client.post(
            url,
            headers={
                "Authorization": f"Bearer {llm.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
    if response.status_code >= 400:
        detail = response.text[:300]
        raise RuntimeError(f"{llm.name} chat 失败 HTTP {response.status_code}: {detail}")
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError(f"{llm.name} 返回了无法解析的响应")
    return data


def build_strata(settings: Settings, *, require_chat: bool = True) -> ActiveLLM | None:
    host = settings.strata_api_host_openai.strip()
    key = settings.strata_api_key.strip()
    model = settings.strata_model_name.strip()
    if not (host and key and model):
        return None
    ok, detail = probe_models(host, key)
    if not ok:
        return None
    if require_chat:
        ok, detail = probe_chat(host, key, model)
        if not ok:
            return None
    return ActiveLLM(
        name="strata",
        base_url=host,
        api_key=key,
        model=model,
        native_tools=False,
        note=f"Strata · {model}",
    )


def build_deepseek(settings: Settings, *, require_chat: bool = True) -> ActiveLLM | None:
    host = (settings.deepseek_api_host_openai.strip() or "https://api.deepseek.com").rstrip("/")
    key = settings.deepseek_api_key.strip()
    model = settings.deepseek_model.strip() or "deepseek-chat"
    if not key:
        return None
    ok, detail = probe_models(host, key)
    if not ok:
        return None
    if require_chat:
        ok, detail = probe_chat(host, key, model)
        if not ok:
            return None
    return ActiveLLM(
        name="deepseek",
        base_url=host,
        api_key=key,
        model=model,
        native_tools=True,
        note=f"DeepSeek · {model}",
    )


def resolve_llm(settings: Settings | None = None) -> ActiveLLM:
    """默认 Strata（models + 短 chat 探活）；不可用则切 DeepSeek。"""
    settings = settings or load_settings()

    strata = build_strata(settings, require_chat=True)
    if strata is not None:
        return strata

    if settings.strata_api_host_openai.strip() and settings.strata_api_key.strip() and settings.strata_model_name.strip():
        ok_m, reason_m = probe_models(settings.strata_api_host_openai, settings.strata_api_key)
        if not ok_m:
            strata_reason = reason_m
        else:
            _ok, strata_reason = probe_chat(
                settings.strata_api_host_openai,
                settings.strata_api_key,
                settings.strata_model_name,
            )
    elif not settings.strata_api_key.strip():
        strata_reason = "未配置 STRATA_API_KEY"
    else:
        strata_reason = "未配置 STRATA_API_HOST_OPENAI 或 STRATA_MODEL_NAME"

    deepseek = build_deepseek(settings, require_chat=True)
    if deepseek is not None:
        deepseek.note = f"Strata 不可用（{strata_reason}）→ 已切换 {deepseek.note}"
        return deepseek

    raise RuntimeError(
        "没有可用的 LLM：请检查 STRATA_* 或 DEEPSEEK_* 配置，以及网络 / 代理。"
    )
