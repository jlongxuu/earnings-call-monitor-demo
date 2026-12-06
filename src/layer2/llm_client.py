"""
LLM Client Abstraction

Provides a unified interface for calling different LLM providers (OpenAI, Anthropic).
Handles API key loading, retries, and structured output parsing.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class LLMProvider(Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"


@dataclass
class LLMConfig:
    provider: LLMProvider = LLMProvider.OPENAI
    model: str = "gpt-5-nano"
    temperature: float = 0.1
    max_tokens: int = 500
    timeout: int = 10
    max_retries: int = 2


def _extract_json(text: str) -> dict:
    """Parse JSON from raw text, stripping markdown code fences if present.

    Falls back to finding the first '{' ... last '}' substring if initial
    parse fails (handles preamble text from models that ignore json-only instructions).
    """
    text = text.strip()
    # Strip ```json ... ``` or ``` ... ``` wrappers
    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", text)
    if match:
        text = match.group(1).strip()
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        # Fallback: extract substring between first '{' and last '}'
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start:end + 1])
        raise


class LLMClient:
    def __init__(self, config: Optional[LLMConfig] = None) -> None:
        self.config = config or LLMConfig()
        self._client = None

    def _init_openai(self) -> None:
        """Lazy-init OpenAI client. Reads OPENAI_API_KEY from env."""
        from openai import OpenAI  # type: ignore[import]
        self._client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    def _init_anthropic(self) -> None:
        """Lazy-init Anthropic client. Reads ANTHROPIC_API_KEY from env."""
        from anthropic import Anthropic  # type: ignore[import]
        self._client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    def call_sync(self, system_prompt: str, user_prompt: str) -> dict:
        """Call the configured LLM and return a parsed JSON dict.

        Returns {"error": "..."} on total failure — never raises.
        """
        cfg = self.config
        last_error: Optional[str] = None

        for attempt in range(cfg.max_retries + 1):
            try:
                print(f"LLM CALL: provider={cfg.provider.value}, model={cfg.model}", flush=True)
                is_gpt5 = cfg.model.startswith("gpt-5")
                if cfg.provider == LLMProvider.OPENAI:
                    if self._client is None:
                        self._init_openai()
                    if is_gpt5:
                        response = self._client.responses.create(
                            model=cfg.model,
                            instructions=system_prompt,
                            input=user_prompt,
                            store=False,
                        )
                        raw = response.output_text or ""
                    else:
                        response = self._client.chat.completions.create(
                            model=cfg.model,
                            messages=[
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                            timeout=cfg.timeout,
                            max_tokens=cfg.max_tokens,
                            temperature=cfg.temperature,
                            response_format={"type": "json_object"},
                        )
                        raw = response.choices[0].message.content or ""
                    print(f"LLM RAW RESPONSE ({cfg.model}): {raw[:300]}", flush=True)

                elif cfg.provider == LLMProvider.ANTHROPIC:
                    if self._client is None:
                        self._init_anthropic()
                    # Inject JSON instruction into system prompt for Anthropic
                    anthropic_system = (
                        system_prompt
                        + "\n\nRespond ONLY with valid JSON, no other text."
                    )
                    response = self._client.messages.create(
                        model=cfg.model,
                        system=anthropic_system,
                        messages=[{"role": "user", "content": user_prompt}],
                        temperature=cfg.temperature,
                        max_tokens=cfg.max_tokens,
                        timeout=cfg.timeout,
                    )
                    raw = response.content[0].text if response.content else ""

                else:
                    return {"error": f"Unknown provider: {cfg.provider}"}

                print(f"LLM RESPONSE: {raw[:200]}", flush=True)
                return _extract_json(raw)

            except (json.JSONDecodeError, ValueError) as exc:
                last_error = f"JSON parse error on attempt {attempt + 1}: {exc}"
                print(f"LLM ERROR: {last_error}", flush=True)
            except Exception as exc:  # noqa: BLE001
                last_error = f"LLM call error on attempt {attempt + 1}: {exc}"
                print(f"LLM ERROR: {last_error}", flush=True)

        return {"error": last_error or "Unknown error"}

    async def call(self, system_prompt: str, user_prompt: str) -> dict:
        """Async wrapper around call_sync (runs the sync call directly)."""
        return self.call_sync(system_prompt, user_prompt)
