"""
Natural Language Rule Generator

Takes an analyst's free-text briefing (in any language) and uses an LLM
to generate structured AlertRule objects. Supports:
- Multi-language input (Chinese, English, mixed)
- Multiple focus points from a single brief
- Automatic keyword expansion with synonyms
- Reference number extraction (street estimates, buyside expectations)
- Company background context extraction
- Priority inference from tone ("立刻告诉我" → red)
"""
from __future__ import annotations

import re
from typing import List, Optional

from src.layer2.llm_client import LLMClient, LLMConfig
from src.models.schemas import AlertRule

_SYSTEM_PROMPT = """\
You are an expert financial analyst assistant. Your job is to convert an analyst's \
natural language briefing into structured monitoring rules for an earnings call \
monitoring system.

The analyst may write in Chinese, English, or mixed language. Always generate \
keywords in ENGLISH since the earnings call transcript is in English.

For each distinct focus point the analyst mentions, generate ONE rule object.

Respond ONLY with valid JSON — an array of rule objects:
[
  {
    "rule_name": "short human-readable English title using spaces not underscores",
    "rule_type": "topic",
    "priority": "red" | "yellow" | "info",
    "keywords": ["keyword1", "keyword2", ...],
    "topic_description": "detailed English description of what to watch for, preserving the analyst's original intent and nuance",
    "reference_context": "any benchmark numbers, street estimates, buyside expectations, or company background the analyst mentioned — preserved exactly as stated",
    "speaker_filter": ["CEO", "CFO"] or null,
    "sentiment_threshold": null or a float like -0.1
  },
  ...
]

Rules for generating:

1. KEYWORDS: Extract explicit keywords AND expand with English synonyms/related terms.
   - If analyst says "macro", also add "macroeconomic", "macro environment", "economic conditions"
   - If analyst says "IT spending", also add "technology spending", "tech budgets", "enterprise IT"
   - If analyst says "DOGE", also add "government efficiency", "federal spending cuts", "government contracts"
   - Industry-specific terms: "parlays" → also "parlay bets", "hold rate", "betting margin"
   - Always include both abbreviated and full forms
   - Generate 5-15 keywords per rule for good coverage

2. PRIORITY: Infer from the analyst's tone:
   - "立刻告诉我" / "immediately" / "critical" / "重点" → "red"
   - "留意" / "watch for" / "keep an eye on" / "look out for" → "yellow"
   - "顺带看看" / "also note" / "if mentioned" → "info"
   - When in doubt, default to "yellow"

3. TOPIC_DESCRIPTION: Write a detailed English description that captures the analyst's \
full intent. This goes directly to the LLM in Layer 2, so be specific:
   - BAD: "Watch for macro commentary"
   - GOOD: "Management commentary on macroeconomic conditions affecting IT consulting \
demand — specifically whether enterprise clients are increasing or decreasing \
discretionary technology spending and large transformation projects"

4. REFERENCE_CONTEXT: Extract ANY numbers, estimates, or background knowledge.
   Always write reference_context in English even if the analyst's input is in Chinese.
   - "St +15% Q4" → "Street estimate: Q4 exit growth rate +15%"
   - "buyside expecting 2025 revenue growth close to 20%" → preserve exactly
   - "埃森哲很多单子是政府" → "Accenture has significant government/federal contract exposure"
   - "co has already guided on 2026" → "Company has already provided 2026 margin guidance, unlikely to change"
   - If no reference data mentioned, set to null

5. SPEAKER_FILTER: Set to ["CEO", "CFO"] for most financial/strategic topics.
   Set to null for broad monitoring. Set to specific roles if analyst mentions them.

6. MULTIPLE FOCUS POINTS: If the analyst lists several topics (numbered or separated \
by semicolons/commas), generate a SEPARATE rule for each one.\
"""

_USER_PROMPT_TEMPLATE = """\
Company: {company_name} ({ticker})
Event: {event_type}

Analyst's briefing:
{brief_text}

Generate monitoring rules based on this briefing.\
"""


def generate_rules_from_brief(
    brief_text: str,
    company_name: str = "",
    ticker: str = "",
    event_type: str = "earnings_call",
    stream_id: str = "",
    llm_config: Optional[LLMConfig] = None,
) -> List[AlertRule]:
    """Use a real LLM to generate AlertRule objects from a natural language briefing."""
    if llm_config is None:
        llm_config = LLMConfig(model="gpt-5-mini")
    client = LLMClient(llm_config)
    user_prompt = _USER_PROMPT_TEMPLATE.format(
        company_name=company_name or "Unknown",
        ticker=ticker or "N/A",
        event_type=event_type,
        brief_text=brief_text,
    )
    response = client.call_sync(_SYSTEM_PROMPT, user_prompt)
    return _parse_rules_response(response, stream_id)


def generate_rules_from_brief_mock(
    brief_text: str,
    company_name: str = "",
    ticker: str = "",
    event_type: str = "earnings_call",
    stream_id: str = "",
    llm_config: Optional[LLMConfig] = None,
) -> List[AlertRule]:
    """
    Simple keyword extraction without LLM.
    Splits text on common delimiters, extracts obvious keywords.
    For testing only.
    """
    # Split into focus points on numbered items or semicolons
    segments = re.split(r"(?:\d+[\.\、]|\；|;|\n)", brief_text)
    segments = [s.strip() for s in segments if s.strip()]
    if not segments:
        segments = [brief_text.strip()]

    # Priority keywords
    red_signals = ["立刻", "immediately", "critical", "重点", "asap", "urgent"]
    info_signals = ["顺带", "also note", "if mentioned", "顺便"]

    rules: List[AlertRule] = []
    for i, segment in enumerate(segments):
        if not segment:
            continue

        # Infer priority
        seg_lower = segment.lower()
        if any(kw in seg_lower for kw in red_signals):
            priority = "red"
        elif any(kw in seg_lower for kw in info_signals):
            priority = "info"
        else:
            priority = "yellow"

        # Extract English-looking words as keywords (2+ chars, alpha/hyphen)
        raw_words = re.findall(r"[A-Za-z][A-Za-z0-9\-]{1,}", segment)
        # Filter out very short stop words
        stop = {"and", "or", "the", "for", "on", "in", "of", "to", "a", "an", "is",
                "are", "was", "be", "as", "by", "at", "it", "if", "we", "us"}
        keywords = [w.lower() for w in raw_words if w.lower() not in stop]
        keywords = list(dict.fromkeys(keywords))[:15]  # deduplicate, cap at 15

        rule_name = f"Rule {i + 1}: {segment[:40].strip()}..." if len(segment) > 40 else f"Rule {i + 1}: {segment.strip()}"

        rule_id = f"nl_rule_{len(rules) + 1:03d}"
        rules.append(
            AlertRule(
                rule_id=rule_id,
                rule_name=rule_name,
                stream_id=stream_id or "*",
                priority=priority,
                rule_type="topic",
                keywords=keywords if keywords else None,
                topic_description=segment,
                enabled=True,
            )
        )

    return rules


def _parse_rules_response(response: dict, stream_id: str) -> List[AlertRule]:
    """
    Parse LLM JSON response into AlertRule objects.

    - Assigns auto-generated rule_ids ("nl_rule_001", ...)
    - Sets stream_id on all rules
    - Sets enabled=True
    - Validates required fields, skips malformed rules
    - Handles both single object and array responses
    """
    if "error" in response:
        return []

    # The response may be the parsed JSON dict directly (already decoded by LLMClient)
    # It could be a list wrapped in a dict key, or a raw list passed as a dict
    raw_list = None

    # LLMClient returns a dict from json.loads. If the JSON root was an array,
    # openai json_object mode wraps it — but Anthropic may return it directly.
    # We handle several shapes:
    if isinstance(response, list):
        raw_list = response
    elif isinstance(response, dict):
        # Try common wrapper keys
        for key in ("rules", "alert_rules", "data", "results"):
            if key in response and isinstance(response[key], list):
                raw_list = response[key]
                break
        # If a single rule object was returned
        if raw_list is None and "rule_name" in response:
            raw_list = [response]
        # openai json_object wraps arrays as {"0": ..., "1": ...} sometimes — skip
        if raw_list is None:
            # Check if all values are dicts (array-as-dict)
            if all(isinstance(v, dict) for v in response.values()):
                raw_list = list(response.values())
            else:
                raw_list = []

    rules: List[AlertRule] = []
    for i, item in enumerate(raw_list):
        if not isinstance(item, dict):
            continue
        rule_name = item.get("rule_name", "").strip()
        if not rule_name:
            continue
        priority = item.get("priority", "yellow")
        if priority not in ("red", "yellow", "info"):
            priority = "yellow"
        rule_type = item.get("rule_type", "topic")
        if rule_type not in ("keyword", "speaker_change", "numeric_threshold", "topic", "sentiment_shift"):
            rule_type = "topic"
        keywords = item.get("keywords")
        if not isinstance(keywords, list):
            keywords = None
        speaker_filter = item.get("speaker_filter")
        if not isinstance(speaker_filter, list):
            speaker_filter = None
        sentiment_threshold = item.get("sentiment_threshold")
        if sentiment_threshold is not None:
            try:
                sentiment_threshold = float(sentiment_threshold)
            except (TypeError, ValueError):
                sentiment_threshold = None
        topic_description = item.get("topic_description") or None
        reference_context = item.get("reference_context") or None

        rule_id = f"nl_rule_{len(rules) + 1:03d}"
        try:
            rules.append(
                AlertRule(
                    rule_id=rule_id,
                    rule_name=rule_name,
                    stream_id=stream_id or "*",
                    priority=priority,
                    rule_type=rule_type,
                    keywords=keywords,
                    speaker_filter=speaker_filter,
                    topic_description=topic_description,
                    reference_context=reference_context,
                    sentiment_threshold=sentiment_threshold,
                    enabled=True,
                )
            )
        except Exception:
            continue

    return rules
