# Phase 3: Layer 0 — Structural Detection Engine

## Context

Layer 0 is the fastest, cheapest detection layer. Pure regex and rule-based logic, no NLP, no LLM calls. It detects structural cues in the transcript that are nearly free to identify but highly informative for analysts:

- Speaker changes (especially CEO → CFO transitions, or when a specific executive starts answering)
- Session transitions (opening → prepared remarks → Q&A → closing)
- Numeric patterns (dollar amounts, percentages, growth figures)
- Formulaic financial phrases ("beat expectations", "raised guidance", "above consensus")

Layer 0 reads `TranscriptChunk` objects and `AlertRule` objects (from our schemas), and produces `AlertOutput` objects when rules match.

## Task 1: Implement Layer 0 detectors

Implement `src/layer0/structural.py` with the following structure:

```python
"""
Layer 0: Structural Detection Engine

Detects structural cues in transcript chunks using regex and rule-based logic.
Zero NLP/ML cost — runs on every chunk with negligible latency.

Input: TranscriptChunk + List[AlertRule]
Output: List[AlertOutput] (may be empty if nothing detected)
"""
```

### Core detector functions:

#### 1. `detect_speaker_change(current_chunk, previous_chunk, rules) -> List[AlertOutput]`
- Compare `speaker_name` and `speaker_role` between current and previous chunk
- Check against rules where `rule_type == "speaker_change"`
- If a rule has `speaker_filter` (e.g., ["CFO"]), trigger when the **current** speaker's role matches
- Generate an alert with headline like "Speaker change: Kevan Parekh (CFO) now speaking"
- If no previous chunk (first chunk), skip

#### 2. `detect_numeric_patterns(chunk, rules) -> List[AlertOutput]`
- For rules where `rule_type == "numeric_threshold"`, apply `numeric_patterns` regexes to chunk text
- Also apply a set of **default** numeric patterns that always run (catch-all for financial figures):
  - Dollar amounts: `$X`, `$X.X billion/million`, `$XX.XX`
  - Percentages: `XX%`, `XX.X%`, `X.X percent`
  - Growth/change expressions: `grew X%`, `up X%`, `down X%`, `declined X%`
- When matched, include all matched numbers in `metadata["matched_numbers"]`
- Headline like "Numeric: $124.3 billion, 46.9%, grew 4%" (list all matches in the chunk)

#### 3. `detect_session_transition(current_chunk, previous_chunk, rules) -> List[AlertOutput]`
- Detect when the call transitions between sections based on textual cues:
  - Q&A start: look for phrases like "open the call to questions", "open it up for questions", "first question", "Q&A"
  - Operator patterns: "Our next question comes from", "We'll take our next question"
  - Closing: "concludes today's call", "thank you for joining", "this concludes"
- These are always-on detections (don't need a specific rule to be defined)
- Priority: "info" for session transitions
- Headline like "Session transition: Q&A section begins"

#### 4. `detect_formulaic_phrases(chunk, rules) -> List[AlertOutput]`
- Match against a built-in dictionary of common financial phrases, grouped by significance:
  - **High significance** (default yellow): "raised guidance", "lowered guidance", "revised upward", "revised downward", "beat expectations", "missed expectations", "above consensus", "below consensus", "profit warning"
  - **Medium significance** (default info): "looking ahead", "going forward", "we expect", "on track", "well positioned", "headwinds", "tailwinds", "macro environment", "foreign exchange", "FX impact"
- Check against keyword-type rules too: match rule's `keywords` list against chunk text (case-insensitive)
- Headline like "Keyword match: 'raised guidance' detected" or "Keywords: guidance, outlook (rule: Revenue guidance alert)"

### Main entry point:

#### `def run_layer0(chunk, previous_chunk, rules) -> List[AlertOutput]`
- Runs all four detectors
- Deduplicates: if two detectors fire on the same text for the same rule, keep the higher-priority alert
- Sets `trigger_layer = 0` on all outputs
- Returns combined list of alerts, sorted by priority (red first, then yellow, then info)

### Helper details:
- Use `uuid.uuid4().hex[:12]` for `alert_id`
- `context_before` and `context_after` should be empty lists for now (the pipeline/alert_manager will fill these later)
- `metadata` dict should include detector-specific data:
  - For numeric: `{"matched_numbers": ["$124.3B", "46.9%"], "detector": "numeric_patterns"}`
  - For speaker: `{"previous_speaker": "Tim Cook", "current_speaker": "Kevan Parekh", "detector": "speaker_change"}`
  - For session: `{"transition_type": "qa_start", "detector": "session_transition"}`
  - For keywords: `{"matched_keywords": ["guidance", "outlook"], "detector": "formulaic_phrases"}`

## Task 2: Write tests

Create `tests/test_layer0.py`:

Test with manually constructed TranscriptChunk objects (don't depend on the sample transcript file).

Tests to write:
1. **test_speaker_change_detection**: Create two chunks with different speakers, verify alert fires when rule matches speaker_filter
2. **test_speaker_change_no_rule_match**: Speaker changes but rule's speaker_filter doesn't match → no alert
3. **test_numeric_detection**: Chunk contains "$124.3 billion" and "46.9%" → verify both numbers captured
4. **test_numeric_no_numbers**: Chunk with no numbers → no alert
5. **test_qa_transition**: Chunk text contains "open the call to questions" → session transition alert fires
6. **test_formulaic_high_significance**: Chunk contains "raised guidance" → yellow alert
7. **test_keyword_rule_match**: Create a keyword rule with ["iPhone", "demand"], chunk contains "iPhone demand was strong" → alert fires with matched keywords
8. **test_run_layer0_integration**: Run the full `run_layer0` on a chunk that triggers multiple detectors, verify deduplication and sorting
9. **test_run_layer0_empty**: Run on a boring chunk with no triggers → empty list

Run: `python -m pytest tests/test_layer0.py -v`

## Task 3: Integration test with simulator

Create `tests/test_layer0_integration.py`:

- Load the sample Apple transcript using `load_transcript()`
- Run every chunk through `run_layer0()` sequentially (passing previous_chunk each time)
- Collect all alerts
- Assert that:
  - Total alerts > 0 (the transcript has plenty of detectable content)
  - At least one "speaker_change" alert exists
  - At least one "numeric_patterns" alert exists  
  - At least one "session_transition" alert exists
  - At least one "formulaic_phrases" alert exists
- Print a summary: total alerts by type and priority (this is useful for us to see)

Run: `python -m pytest tests/test_layer0_integration.py -v -s` (with `-s` to see the print output)

## Task 4: Git commit

```bash
git add -A && git commit -m "Phase 3: Layer 0 structural detection with tests"
```
