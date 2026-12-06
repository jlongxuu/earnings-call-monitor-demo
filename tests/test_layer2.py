from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.layer2.llm_analysis import (
    Layer2Analyzer,
    Layer2Result,
    build_system_prompt,
    build_user_prompt,
    _parse_llm_response,
)
from src.layer2.mock_llm import MockLLMClient
from src.models.schemas import AlertRule, TranscriptChunk

_TS = datetime(2025, 1, 30, 21, 0, 0, tzinfo=timezone.utc)
_STREAM = "AAPL_Q1_2025"


def _chunk(text: str, speaker: str = "Tim Cook", role: str = "CEO",
           index: int = 0, is_qa: bool = False) -> TranscriptChunk:
    return TranscriptChunk(
        stream_id=_STREAM,
        chunk_index=index,
        timestamp=_TS,
        speaker_name=speaker,
        speaker_role=role,
        text=text,
        is_qa_section=is_qa,
    )


def _analyzer_with_mock() -> Layer2Analyzer:
    analyzer = Layer2Analyzer()
    analyzer.client = MockLLMClient()
    return analyzer


# ---------------------------------------------------------------------------
# 1. Mock LLM — red classification
# ---------------------------------------------------------------------------
def test_mock_llm_red():
    client = MockLLMClient()
    result = client.call_sync("system", "We raised guidance for the quarter.")
    assert result["classification"] == "red"


# ---------------------------------------------------------------------------
# 2. Mock LLM — yellow classification
# ---------------------------------------------------------------------------
def test_mock_llm_yellow():
    client = MockLLMClient()
    result = client.call_sync("system", "Management expressed concern about China uncertainty.")
    assert result["classification"] == "yellow"


# ---------------------------------------------------------------------------
# 3. Mock LLM — none classification
# ---------------------------------------------------------------------------
def test_mock_llm_none():
    client = MockLLMClient()
    result = client.call_sync("system", "The operator introduced the next caller.")
    assert result["classification"] == "none"


# ---------------------------------------------------------------------------
# 4. build_system_prompt — key content present
# ---------------------------------------------------------------------------
def test_build_system_prompt():
    prompt = build_system_prompt()
    assert "red" in prompt
    assert "yellow" in prompt
    assert "evasive_language" in prompt
    assert "guidance_change" in prompt
    assert "JSON" in prompt


# ---------------------------------------------------------------------------
# 5. build_user_prompt — includes speaker, chunk text, context, rules
# ---------------------------------------------------------------------------
def test_build_user_prompt():
    chunk = _chunk("iPhone demand was very strong this quarter.", is_qa=True)
    ctx_before = [_chunk("How did iPhone perform?", speaker="Erik Woodring", role="Analyst - Morgan Stanley")]
    rule = AlertRule(
        rule_id="r1",
        rule_name="Revenue guidance",
        stream_id=_STREAM,
        priority="red",
        rule_type="keyword",
        keywords=["guidance", "iPhone"],
    )

    prompt = build_user_prompt(chunk, ctx_before, [], [rule], ["Layer 0 red alert"])

    assert "Tim Cook" in prompt
    assert "iPhone demand was very strong" in prompt
    assert "Erik Woodring" in prompt
    assert "Revenue guidance" in prompt
    assert "Layer 0 red alert" in prompt
    assert "Q&A" in prompt


# ---------------------------------------------------------------------------
# 6. Full analyze() — red chunk produces AlertOutput
# ---------------------------------------------------------------------------
def test_layer2_analyze_red():
    analyzer = _analyzer_with_mock()
    chunk = _chunk("We raised guidance significantly above consensus.")
    result = analyzer.analyze(chunk, [], [], [], ["Layer 0 red alert"])

    assert isinstance(result, Layer2Result)
    assert result.classification == "red"
    assert len(result.alerts) == 1
    assert result.alerts[0].trigger_layer == 2
    assert result.alerts[0].priority == "red"


# ---------------------------------------------------------------------------
# 7. Full analyze() — boring chunk produces no alerts
# ---------------------------------------------------------------------------
def test_layer2_analyze_none():
    analyzer = _analyzer_with_mock()
    chunk = _chunk("The operator introduced the next speaker on the line.")
    result = analyzer.analyze(chunk, [], [], [], [])

    assert result.classification == "none"
    assert result.alerts == []


# ---------------------------------------------------------------------------
# 8. Graceful failure — garbage LLM response
# ---------------------------------------------------------------------------
def test_layer2_graceful_failure():
    class GarbageLLMClient:
        def call_sync(self, system_prompt, user_prompt):
            return {"error": "Simulated LLM timeout"}
        async def call(self, system_prompt, user_prompt):
            return self.call_sync(system_prompt, user_prompt)

    analyzer = Layer2Analyzer()
    analyzer.client = GarbageLLMClient()
    chunk = _chunk("Something was said.")

    result = analyzer.analyze(chunk, [], [], [], [])
    assert result.classification == "none"
    assert result.alerts == []
    assert "Simulated LLM timeout" in result.explanation
