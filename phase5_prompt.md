# Phase 5: Layer 2 — LLM Deep Analysis

Before starting, press Shift+Tab to enable auto-accept mode so you don't need to confirm every file write.

## Context

Layer 2 is the most powerful and most expensive detection layer. It is ONLY called when Layer 0 or Layer 1 escalates a chunk. The LLM receives the flagged chunk + surrounding context + the analyst's custom alert rules, and performs deep analysis:

- Classify alert priority (red / yellow / info / none)
- Detect subtle signals: management tone shifts, evasive answers, strategic pivots
- Understand context that regex/keyword matching can't: "reading between the lines"
- Provide a short explanation of WHY it flagged something (crucial for analyst trust)

Layer 2 must return structured JSON, not free text. We parse it programmatically.

## Task 1: Create LLM client abstraction

Create `src/layer2/llm_client.py`:

```python
"""
LLM Client Abstraction

Provides a unified interface for calling different LLM providers (OpenAI, Anthropic).
Handles API key loading, retries, and structured output parsing.
"""
```

### Implementation:

```python
from dataclasses import dataclass
from enum import Enum
from typing import Optional
import os
import json

class LLMProvider(Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"

@dataclass  
class LLMConfig:
    provider: LLMProvider = LLMProvider.OPENAI
    model: str = "gpt-4o-mini"           # default: cheap + fast
    temperature: float = 0.1             # low temperature for consistent classification
    max_tokens: int = 500                # we only need short structured responses
    timeout: int = 10                    # seconds — strict timeout for real-time use
    max_retries: int = 2

class LLMClient:
    def __init__(self, config: LLMConfig = None):
        self.config = config or LLMConfig()
        self._client = None
    
    def _init_openai(self):
        """Lazy init OpenAI client. Reads OPENAI_API_KEY from env."""
        from openai import OpenAI
        self._client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    def _init_anthropic(self):
        """Lazy init Anthropic client. Reads ANTHROPIC_API_KEY from env."""
        from anthropic import Anthropic
        self._client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    
    async def call(self, system_prompt: str, user_prompt: str) -> dict:
        """
        Call LLM and return parsed JSON response.
        
        Returns dict on success, or {"error": "..."} on failure.
        Implements retry logic and timeout.
        """
        # Implementation should:
        # 1. Lazy-init the appropriate client
        # 2. Make the API call with retry logic
        # 3. Parse the response text as JSON
        # 4. If JSON parsing fails, try to extract JSON from the response (it might be wrapped in ```json blocks)
        # 5. Return the parsed dict
        # 6. On total failure, return {"error": "description"}
    
    def call_sync(self, system_prompt: str, user_prompt: str) -> dict:
        """Synchronous version of call() for simpler usage."""
```

**Important**: Use synchronous API calls internally (not async SDK methods) wrapped in the async interface. This keeps it simple. The async is just for the pipeline integration later.

Provider-specific details:
- **OpenAI**: Use `client.chat.completions.create()` with `response_format={"type": "json_object"}` (forces JSON output)
- **Anthropic**: Use `client.messages.create()`, include "Respond ONLY with valid JSON, no other text." in system prompt since Anthropic doesn't have native JSON mode

## Task 2: Implement Layer 2 analysis engine

Implement `src/layer2/llm_analysis.py`:

```python
"""
Layer 2: LLM Deep Analysis Engine

Called only when Layer 0/1 escalate a chunk. Uses an LLM to perform
deep contextual analysis that regex and keyword matching cannot achieve.

Input: TranscriptChunk + surrounding context + AlertRules + escalation reasons
Output: Layer2Result with classification, explanation, and optional alerts
"""
```

### Define Layer2Result:

```python
@dataclass
class Layer2Result:
    chunk: TranscriptChunk
    classification: str          # "red" | "yellow" | "info" | "none"
    confidence: float            # 0.0 - 1.0
    headline: str                # Short summary (e.g., "CEO deflecting on China revenue question")
    explanation: str             # 2-3 sentence analysis
    detected_signals: List[str]  # e.g., ["evasive_language", "tone_shift", "strategic_pivot"]
    relevant_rules: List[str]    # rule_ids that this analysis relates to
    alerts: List[AlertOutput]    # alerts to generate (may be empty if classification is "none")
    raw_llm_response: dict       # full LLM response for debugging
```

### System prompt design:

Create a function `build_system_prompt()` that returns the system prompt. The prompt should instruct the LLM:

```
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
```

### User prompt design:

Create a function `build_user_prompt(chunk, context_before, context_after, rules, escalation_reasons)` that constructs:

```
## Current Speaker
{speaker_name} ({speaker_role})

## Section  
{section — "Q&A" or "Prepared Remarks" etc}

## Context (previous statements)
{last 3-5 chunks of text, with speaker labels}

## Flagged Text
{the chunk text that was escalated}

## Why This Was Flagged
{escalation_reasons from Layer 1}

## Analyst Alert Rules (what the analyst cares about)
{for each relevant rule: rule_name, priority, keywords/topic_description}

Analyze the flagged text and respond with your JSON classification.
```

### Main entry point:

```python
class Layer2Analyzer:
    def __init__(self, llm_config: LLMConfig = None):
        self.client = LLMClient(llm_config)
    
    def analyze(
        self,
        chunk: TranscriptChunk,
        context_before: List[TranscriptChunk],
        context_after: List[TranscriptChunk],  
        rules: List[AlertRule],
        escalation_reasons: List[str]
    ) -> Layer2Result:
        """
        Run LLM analysis on an escalated chunk.
        
        Builds prompts, calls LLM, parses response, generates alerts if needed.
        """
    
    async def analyze_async(self, ...same args...) -> Layer2Result:
        """Async version for pipeline integration."""
```

Flow:
1. Build system prompt
2. Build user prompt with context and rules
3. Call LLM via LLMClient
4. Parse response into Layer2Result
5. If classification is "red" or "yellow", create an AlertOutput
6. If LLM call fails, return a Layer2Result with classification="none" and error in explanation (graceful degradation — don't crash the pipeline)

Set `trigger_layer = 2` on all Layer 2 alerts. Put the full LLM reasoning in `metadata["llm_explanation"]` and `metadata["detected_signals"]`.

## Task 3: Create a mock LLM client for testing

Create `src/layer2/mock_llm.py`:

```python
"""
Mock LLM Client for testing Layer 2 without making real API calls.

Returns predefined responses based on simple keyword matching in the prompt.
"""
```

Implement `MockLLMClient` with the same interface as `LLMClient`:
- If the user prompt contains words like "guidance", "revised", "raised", "lowered" → return red classification
- If it contains "evasive", "uncertain", "concern", "China" → return yellow
- If it contains "momentum", "strong", "record" → return info
- Otherwise → return none

This lets us test the full Layer 2 pipeline without spending money on API calls.

## Task 4: Write tests (using mock LLM)

Create `tests/test_layer2.py`:

1. **test_mock_llm_red**: Prompt with "raised guidance" → mock returns red
2. **test_mock_llm_yellow**: Prompt with "China uncertainty" → mock returns yellow  
3. **test_mock_llm_none**: Boring prompt → mock returns none
4. **test_build_system_prompt**: Verify system prompt contains key instructions
5. **test_build_user_prompt**: Verify user prompt includes chunk text, speaker info, context, rules
6. **test_layer2_analyze_red**: Full analyze() with mock → Layer2Result has classification="red" and produces an AlertOutput
7. **test_layer2_analyze_none**: Full analyze() with mock on boring chunk → no alerts generated
8. **test_layer2_graceful_failure**: LLM returns garbage → Layer2Result has classification="none", no crash

Run: `python -m pytest tests/test_layer2.py -v`

## Task 5: Integration test with full pipeline (mock LLM)

Create `tests/test_layer2_integration.py`:

- Load sample Apple transcript
- Load alert rules from config
- Run each chunk through: Layer 0 → Layer 1 → (if escalated) Layer 2 (mock)
- Collect all alerts from all three layers
- Print summary:
  - Total alerts by layer (Layer 0 / Layer 1 / Layer 2)
  - Layer 2 classifications breakdown (red / yellow / info / none)
  - Top 5 red alerts with their headlines and trigger text
  - Pipeline throughput: how many chunks went through each layer

Run: `python -m pytest tests/test_layer2_integration.py -v -s`

## Task 6: Update requirements.txt

Add:
```
openai>=1.0
anthropic>=0.30
```

## Task 7: Update CLAUDE.md

Add a note about:
- LLM API keys: set OPENAI_API_KEY and/or ANTHROPIC_API_KEY as environment variables
- Default LLM: GPT-4o-mini (can be changed in LLMConfig)
- Mock LLM available for testing without API keys

## Task 8: Git commit

```bash
git add -A && git commit -m "Phase 5: Layer 2 LLM analysis with mock client and full pipeline test"
```
