"""
Mock LLM Client for testing Layer 2 without making real API calls.

Returns predefined responses based on simple keyword matching in the prompt.
"""
from __future__ import annotations

import json
from typing import Optional

from src.layer2.llm_client import LLMConfig

# Keyword → classification mapping (checked in order; first match wins)
_RED_KEYWORDS = ["guidance", "revised", "raised", "lowered", "miss", "beat", "revenue"]
_YELLOW_KEYWORDS = ["evasive", "uncertain", "concern", "china", "risk", "challenge"]
_INFO_KEYWORDS = ["momentum", "strong", "record", "growth", "pleased"]


def _classify(prompt_text: str) -> dict:
    text = prompt_text.lower()

    for kw in _RED_KEYWORDS:
        if kw in text:
            return {
                "classification": "red",
                "confidence": 0.85,
                "headline": f"Mock: '{kw}' detected",
                "explanation": f"Mock LLM detected red-level signal via keyword '{kw}'.",
                "detected_signals": ["guidance_change"],
                "relevant_rule_ids": [],
            }

    for kw in _YELLOW_KEYWORDS:
        if kw in text:
            return {
                "classification": "yellow",
                "confidence": 0.70,
                "headline": f"Mock: '{kw}' detected",
                "explanation": f"Mock LLM detected yellow-level signal via keyword '{kw}'.",
                "detected_signals": ["tone_shift"],
                "relevant_rule_ids": [],
            }

    for kw in _INFO_KEYWORDS:
        if kw in text:
            return {
                "classification": "info",
                "confidence": 0.60,
                "headline": f"Mock: '{kw}' detected",
                "explanation": f"Mock LLM detected info-level signal via keyword '{kw}'.",
                "detected_signals": ["management_confidence"],
                "relevant_rule_ids": [],
            }

    return {
        "classification": "none",
        "confidence": 0.90,
        "headline": "No significant signal detected",
        "explanation": "Mock LLM found no noteworthy content in this excerpt.",
        "detected_signals": [],
        "relevant_rule_ids": [],
    }


class MockLLMClient:
    """Drop-in replacement for LLMClient that uses keyword matching instead of real API calls."""

    def __init__(self, config: Optional[LLMConfig] = None) -> None:
        self.config = config or LLMConfig()

    def call_sync(self, system_prompt: str, user_prompt: str) -> dict:
        return _classify(user_prompt)

    async def call(self, system_prompt: str, user_prompt: str) -> dict:
        return self.call_sync(system_prompt, user_prompt)
