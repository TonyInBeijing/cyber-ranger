"""LLM providers (Strata first, DeepSeek fallback)."""

from cyber_ranger.llm.provider import ActiveLLM, resolve_llm

__all__ = ["ActiveLLM", "resolve_llm"]
