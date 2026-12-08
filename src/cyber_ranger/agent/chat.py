"""Chat agent loop with native tools or JSON tool protocol."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from cyber_ranger.agent.tools import OPENAI_TOOLS, run_tool
from cyber_ranger.llm.provider import ActiveLLM, chat_completion
from cyber_ranger.skills.loader import load_skills_text

_TOOL_JSON = re.compile(
    r"\{[^{}]*\"tool\"\s*:\s*\"(?P<name>[a-zA-Z0-9_]+)\"[^{}]*\}",
    re.DOTALL,
)


def _system_prompt(llm: ActiveLLM) -> str:
    skills = load_skills_text(["persona"]) or (
        "你是 Cyber Ranger，个人兴趣助手。用中文回答；先结论后细节；不编造数据。"
    )
    tools_help = (
        "可用工具：\n"
        "- get_weather(location, days=3)：查天气\n"
        "- web_search(query, max_results=5)：联网搜索\n"
    )
    if llm.native_tools:
        mode = "需要事实时请调用 tools，不要编造天气或新闻数字。"
    else:
        mode = (
            "你当前的接口不支持原生 function call。"
            "若需要工具，请只输出一行 JSON（不要其它文字），例如：\n"
            '{"tool":"get_weather","arguments":{"location":"北京","days":3}}\n'
            "或 {\"tool\":\"web_search\",\"arguments\":{\"query\":\"...\"}}\n"
            "拿到工具结果后，再用中文回答用户。"
        )
    return f"{skills}\n\n{tools_help}\n{mode}"


def _extract_json_tool(text: str) -> tuple[str, dict[str, Any]] | None:
    text = text.strip()
    # fenced json
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidates = [fence.group(1)] if fence else []
    candidates.append(text)
    match = _TOOL_JSON.search(text)
    if match:
        candidates.insert(0, match.group(0))

    for raw in candidates:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        name = data.get("tool") or data.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        args = data.get("arguments") or data.get("args") or data.get("parameters") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        if not isinstance(args, dict):
            args = {}
        return name.strip(), args
    return None


@dataclass
class ChatSession:
    llm: ActiveLLM
    messages: list[dict[str, Any]] = field(default_factory=list)
    on_status: Callable[[str], None] | None = None
    on_provider_switch: Callable[[ActiveLLM], None] | None = None

    def __post_init__(self) -> None:
        if not self.messages:
            self.messages = [{"role": "system", "content": _system_prompt(self.llm)}]

    def _status(self, text: str) -> None:
        if self.on_status:
            self.on_status(text)

    def switch_llm(self, llm: ActiveLLM) -> None:
        self.llm = llm
        # keep history but refresh system prompt for tool mode
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0] = {"role": "system", "content": _system_prompt(llm)}
        else:
            self.messages.insert(0, {"role": "system", "content": _system_prompt(llm)})
        if self.on_provider_switch:
            self.on_provider_switch(llm)

    def ask(self, user_text: str, *, max_rounds: int = 4) -> str:
        self.messages.append({"role": "user", "content": user_text})
        try:
            if self.llm.native_tools:
                return self._ask_native(max_rounds=max_rounds)
            return self._ask_json_protocol(max_rounds=max_rounds)
        except RuntimeError as exc:
            if self.llm.name != "strata":
                raise
            # Strata 中途挂了：切 DeepSeek 重试本轮
            from cyber_ranger.llm.provider import build_deepseek
            from cyber_ranger.mcp.config import load_settings

            fallback = build_deepseek(load_settings(), require_chat=True)
            if fallback is None:
                raise
            short = str(exc)
            if len(short) > 120:
                short = short[:117] + "…"
            fallback.note = f"Strata 对话失败（{short}）→ 已切换 {fallback.note}"
            self._status(fallback.note)
            self.switch_llm(fallback)
            # last message is the user turn already appended
            if self.llm.native_tools:
                return self._ask_native(max_rounds=max_rounds)
            return self._ask_json_protocol(max_rounds=max_rounds)

    def _ask_native(self, *, max_rounds: int) -> str:
        for _ in range(max_rounds):
            self._status(f"thinking · {self.llm.name}")
            data = chat_completion(
                self.llm,
                self.messages,
                tools=OPENAI_TOOLS,
                tool_choice="auto",
            )
            choice = (data.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            tool_calls = message.get("tool_calls") or []
            content = (message.get("content") or "").strip()

            if tool_calls:
                # keep assistant tool_calls message
                self.messages.append(
                    {
                        "role": "assistant",
                        "content": message.get("content") or "",
                        "tool_calls": tool_calls,
                    }
                )
                for call in tool_calls:
                    fn = call.get("function") or {}
                    name = fn.get("name") or ""
                    args = fn.get("arguments") or "{}"
                    self._status(f"tool · {name}")
                    result = run_tool(name, args)
                    self.messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id") or name,
                            "content": result,
                        }
                    )
                continue

            if content:
                self.messages.append({"role": "assistant", "content": content})
                return content
            return "（模型没有返回内容）"

        return "（工具调用轮次过多，已停止）"

    def _ask_json_protocol(self, *, max_rounds: int) -> str:
        for _ in range(max_rounds):
            self._status(f"thinking · {self.llm.name}")
            data = chat_completion(self.llm, self.messages)
            choice = (data.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            content = (message.get("content") or "").strip()
            # some models put reasoning separately
            if not content and message.get("reasoning_content"):
                content = str(message.get("reasoning_content")).strip()

            tool = _extract_json_tool(content) if content else None
            if tool:
                name, args = tool
                self.messages.append({"role": "assistant", "content": content})
                self._status(f"tool · {name}")
                result = run_tool(name, args)
                self.messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"工具 {name} 返回：\n{result}\n\n"
                            "请根据以上结果用中文回答我之前的问题；不要再输出 JSON，除非还需要其它工具。"
                        ),
                    }
                )
                continue

            if content:
                self.messages.append({"role": "assistant", "content": content})
                return content
            return "（模型没有返回内容）"

        return "（工具调用轮次过多，已停止）"
