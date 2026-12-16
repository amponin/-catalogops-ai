"""Provider-agnostic LLM client with strict JSON validation."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LLMUnavailable(RuntimeError):
    """Raised when no provider is configured or the provider call fails."""


class LLMInvalidResponse(RuntimeError):
    """Raised when the provider does not return valid schema JSON."""


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    api_key: str
    base_url: str | None


def get_llm_config() -> LLMConfig | None:
    """Read provider configuration from the environment."""
    provider = os.getenv("LLM_PROVIDER", "deepseek").strip().lower()

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        base_url = os.getenv("LLM_BASE_URL")
    elif provider == "deepseek":
        api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("LLM_API_KEY")
        model = os.getenv("LLM_MODEL", "deepseek-chat")
        base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    else:
        api_key = os.getenv("LLM_API_KEY")
        model = os.getenv("LLM_MODEL", "")
        base_url = os.getenv("LLM_BASE_URL")

    if not api_key or not model:
        return None

    return LLMConfig(
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
    )


def get_llm_mode() -> str:
    """Return a short status label for the UI."""
    config = get_llm_config()
    if config is None:
        return "Local Fallback Mode (Deterministic)"
    return f"Production Mode ({config.provider}: {config.model})"


def generate_json(
    prompt: str,
    schema: type[SchemaT],
    *,
    system_prompt: str | None = None,
    usage_out: dict[str, int | None] | None = None,
) -> SchemaT:
    """Call the configured provider, retrying once on invalid JSON."""
    config = get_llm_config()
    if config is None:
        raise LLMUnavailable("No LLM provider is configured")

    client = OpenAI(
        api_key=config.api_key,
        base_url=config.base_url,
    )
    messages = [
        {
            "role": "system",
            "content": system_prompt
            or "You are an operations analyst. Reply with JSON only.",
        },
        {"role": "user", "content": prompt},
    ]

    last_error: Exception | None = None
    for _attempt in range(2):
        try:
            response = client.chat.completions.create(
                model=config.model,
                messages=messages,
                temperature=float(os.getenv("LLM_TEMPERATURE", "0.1")),
                max_tokens=int(os.getenv("LLM_MAX_TOKENS", "1200")),
                response_format={"type": "json_object"},
            )
            if usage_out is not None:
                usage = getattr(response, "usage", None)
                usage_out["prompt_tokens"] = getattr(
                    usage,
                    "prompt_tokens",
                    None,
                )
                usage_out["completion_tokens"] = getattr(
                    usage,
                    "completion_tokens",
                    None,
                )
            content = response.choices[0].message.content or ""
            payload = json.loads(_strip_code_fence(content))
            return schema.model_validate(payload)
        except Exception as exc:  # provider errors and invalid payloads
            last_error = exc

    raise LLMInvalidResponse(
        f"LLM did not return valid {schema.__name__} JSON: {last_error}"
    )


def _strip_code_fence(content: str) -> str:
    content = content.strip()
    if content.startswith("```"):
        lines = content.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        content = "\n".join(lines).strip()
    return content
