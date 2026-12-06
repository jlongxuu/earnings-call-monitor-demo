"""
Layer 2: LLM Deep Analysis Engine

Called only when Layer 0/1 escalate a chunk. Uses an LLM to perform
deep contextual analysis that regex and keyword matching cannot achieve.

Input: TranscriptChunk + surrounding context + AlertRules + escalation reasons
Output: Layer2Result with classification, explanation, and optional alerts
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.layer2.llm_client import LLMClient, LLMConfig
from src.models.schemas import AlertOutput, AlertRule, TranscriptChunk

_PRIORITY_ORDER = {"red": 0, "yellow": 1, "info": 2, "none": 3}


# ---------------------------------------------------------------------------
# Layer2Result
# ---------------------------------------------------------------------------

@dataclass
class Layer2Result:
    chunk: TranscriptChunk
    classification: str          # "red" | "yellow" | "info" | "none"
    confidence: float            # 0.0 – 1.0
    headline: str
    explanation: str
    detected_signals: List[str]
    relevant_rules: List[str]    # rule_ids
    alerts: List[AlertOutput]
    raw_llm_response: Dict


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def build_system_prompt() -> str:
    return """\
You are an expert financial analyst assistant monitoring a live earnings call in real-time.
Your job is to analyze transcript excerpts that have been flagged by an automated system
and determine if they contain information that a hedge fund analyst would find important.

You must respond ONLY with valid JSON in this exact format:
{
    "classification": "red" | "yellow" | "info" | "none",
    "confidence": 0.0 to 1.0,
    "headline": "short 5-10 word summary",
    "explanation": "2-3 sentence analysis explaining your classification",
    "detected_signals": ["list", "of", "signal", "types"],
    "relevant_rule_ids": ["rule_ids_that_apply"]
}

Classification guide:
- "red": Material information that could move the stock price. Revenue miss/beat, guidance change, major strategic shift, M&A announcement, regulatory issue.
- "yellow": Notable information worth analyst attention. Tone shift, evasive answer, competitive dynamics, margin pressure signals, uncertainty about key metrics.
- "info": Mildly interesting context. Routine updates, expected confirmations, general market commentary.
- "none": The flagged text is not actually noteworthy. False alarm from the automated system.

Signal types to look for:
- evasive_language: Speaker avoids directly answering, uses deflection phrases
- tone_shift: Notable change in confidence/sentiment compared to earlier remarks
- strategic_pivot: New direction, changed priorities, or abandoned initiatives
- guidance_change: Forward-looking estimates revised up or down
- competitive_threat: Mentions of competitors gaining ground or market share shifts
- regulatory_risk: Legal, regulatory, or compliance concerns
- margin_pressure: Signals of cost increases or pricing pressure
- demand_signal: Indicators of changing customer demand
- management_confidence: Unusually strong or weak confidence from executives
- geographic_risk: Country or region-specific risks (e.g., China, EU regulation)

When reference context is provided:
- If management's numbers BEAT the analyst's benchmarks → note this as a positive signal
- If management's numbers MISS the analyst's benchmarks → note this as a negative signal
- If management avoids giving numbers that the analyst specifically asked about → flag as evasive"""


def build_user_prompt(
    chunk: TranscriptChunk,
    context_before: List[TranscriptChunk],
    context_after: List[TranscriptChunk],
    rules: List[AlertRule],
    escalation_reasons: List[str],
) -> str:
    section_label = "Q&A" if chunk.is_qa_section else "Prepared Remarks"
    lines: List[str] = []

    lines.append(f"## Current Speaker\n{chunk.speaker_name} ({chunk.speaker_role or 'unknown'})")
    lines.append(f"\n## Section\n{section_label}")

    if context_before:
        lines.append("\n## Context (previous statements)")
        for ctx in context_before:
            lines.append(f"[{ctx.speaker_name} ({ctx.speaker_role or ''})]: {ctx.text}")

    lines.append(f"\n## Flagged Text\n{chunk.text}")

    if context_after:
        lines.append("\n## Following Context")
        for ctx in context_after:
            lines.append(f"[{ctx.speaker_name} ({ctx.speaker_role or ''})]: {ctx.text}")

    if escalation_reasons:
        lines.append("\n## Why This Was Flagged")
        for reason in escalation_reasons:
            lines.append(f"- {reason}")

    relevant_rules = [
        r for r in rules
        if r.enabled and (r.stream_id == "*" or r.stream_id == chunk.stream_id)
    ]
    if relevant_rules:
        lines.append("\n## Analyst Alert Rules (what the analyst cares about)")
        for rule in relevant_rules:
            rule_parts = [f"- [{rule.rule_id}] {rule.rule_name} (priority: {rule.priority})"]
            if rule.keywords:
                rule_parts.append(f"  keywords: {', '.join(rule.keywords)}")
            if rule.topic_description:
                rule_parts.append(f"  topic: {rule.topic_description}")
            lines.append("\n".join(rule_parts))

        ref_rules = [r for r in relevant_rules if r.reference_context]
        if ref_rules:
            lines.append("\n## Reference Context (analyst-provided benchmarks)")
            for rule in ref_rules:
                lines.append(f"- {rule.rule_name}: {rule.reference_context}")
            lines.append(
                "\nIMPORTANT: Compare management's statements against these benchmarks. "
                "If management gives a number, explicitly note whether it is above, below, "
                "or in-line with the analyst's reference expectations."
            )

    lines.append("\nAnalyze the flagged text and respond with your JSON classification.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _make_alert(chunk: TranscriptChunk, result_data: Dict) -> AlertOutput:
    return AlertOutput(
        alert_id=uuid.uuid4().hex[:12],
        timestamp=datetime.now(tz=timezone.utc),
        stream_id=chunk.stream_id,
        priority=result_data["classification"],
        trigger_layer=2,
        trigger_rule_id="layer2_llm",
        trigger_rule_name="Layer 2 LLM Analysis",
        headline=result_data.get("headline", "LLM flagged this chunk"),
        trigger_text=chunk.text,
        context_before=[],
        context_after=[],
        speaker_name=chunk.speaker_name,
        speaker_role=chunk.speaker_role,
        metadata={
            "llm_explanation": result_data.get("explanation", ""),
            "detected_signals": result_data.get("detected_signals", []),
            "confidence": result_data.get("confidence", 0.0),
            "relevant_rule_ids": result_data.get("relevant_rule_ids", []),
            "detector": "llm_analysis",
        },
    )


def _parse_llm_response(chunk: TranscriptChunk, raw: Dict) -> Layer2Result:
    if "error" in raw:
        return Layer2Result(
            chunk=chunk,
            classification="none",
            confidence=0.0,
            headline="LLM analysis failed",
            explanation=raw["error"],
            detected_signals=[],
            relevant_rules=[],
            alerts=[],
            raw_llm_response=raw,
        )

    classification = raw.get("classification", "none")
    if classification not in _PRIORITY_ORDER:
        classification = "none"

    alerts: List[AlertOutput] = []
    if classification in ("red", "yellow"):
        raw_for_alert = dict(raw)
        raw_for_alert["classification"] = classification
        alerts.append(_make_alert(chunk, raw_for_alert))

    return Layer2Result(
        chunk=chunk,
        classification=classification,
        confidence=float(raw.get("confidence", 0.0)),
        headline=raw.get("headline", ""),
        explanation=raw.get("explanation", ""),
        detected_signals=raw.get("detected_signals", []),
        relevant_rules=raw.get("relevant_rule_ids", []),
        alerts=alerts,
        raw_llm_response=raw,
    )


# ---------------------------------------------------------------------------
# Main analyzer class
# ---------------------------------------------------------------------------

class Layer2Analyzer:
    def __init__(self, llm_config: Optional[LLMConfig] = None) -> None:
        self.client = LLMClient(llm_config)

    def analyze(
        self,
        chunk: TranscriptChunk,
        context_before: List[TranscriptChunk],
        context_after: List[TranscriptChunk],
        rules: List[AlertRule],
        escalation_reasons: List[str],
    ) -> Layer2Result:
        """Run LLM analysis on an escalated chunk (synchronous)."""
        system_prompt = build_system_prompt()
        user_prompt = build_user_prompt(
            chunk, context_before, context_after, rules, escalation_reasons
        )
        raw = self.client.call_sync(system_prompt, user_prompt)
        return _parse_llm_response(chunk, raw)

    async def analyze_async(
        self,
        chunk: TranscriptChunk,
        context_before: List[TranscriptChunk],
        context_after: List[TranscriptChunk],
        rules: List[AlertRule],
        escalation_reasons: List[str],
    ) -> Layer2Result:
        """Async version for pipeline integration."""
        system_prompt = build_system_prompt()
        user_prompt = build_user_prompt(
            chunk, context_before, context_after, rules, escalation_reasons
        )
        raw = await self.client.call(system_prompt, user_prompt)
        return _parse_llm_response(chunk, raw)
