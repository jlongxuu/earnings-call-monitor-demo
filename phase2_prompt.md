# Phase 2: Transcript Simulator & Sample Data

## Context

We need a way to test the detection pipeline before connecting real audio. The simulator replays transcript data chunk-by-chunk with realistic timing, simulating a live earnings call stream. This is our dev/test harness for all subsequent phases.

## Task 1: Create sample transcript data

Create `data/sample_transcripts/apple_q1_2025_simulated.json` — a **simulated** (not real) Apple Q1 2025 earnings call transcript. This is fictional but structurally realistic.

The JSON should be a list of objects, each representing one speaking turn, with these fields:
- `speaker_name`: str (e.g., "Suhasini Chandramouli", "Tim Cook", "Kevan Parekh", "Operator", analyst names)
- `speaker_role`: str (e.g., "Investor Relations", "CEO", "CFO", "Operator", "Analyst - Morgan Stanley")
- `text`: str (the spoken content — make it realistic financial language, 1-4 sentences per turn)
- `section`: str ("opening", "prepared_remarks_ceo", "prepared_remarks_cfo", "qa", "closing")

Requirements for the content (make it realistic enough to test all detection layers):
- **~60-80 turns total** covering the full call structure
- Opening: IR director introduces call, forward-looking disclaimers
- CEO prepared remarks (~10 turns): revenue highlights, product updates, mention iPhone growth, services revenue, China market commentary, Apple Intelligence mention, mention some partnerships
- CFO prepared remarks (~10 turns): financial details with specific numbers (revenue $124.3B, gross margin 46.9%, services revenue $26.3B, etc.), guidance language ("we expect", "looking ahead"), mention of FX headwinds, capital return program, dividend
- Q&A section (~30-40 turns): alternating Operator → Analyst question → CEO/CFO answer. Include:
  - Questions about iPhone demand and AI features
  - A question where CEO gives an evasive/non-committal answer (for tone detection testing)
  - A question about China/geopolitical risk where management sounds cautious
  - A question about margins where CFO gives specific numbers
  - A question about competitive landscape mentioning Samsung/Google
  - At least one moment where sentiment shifts notably negative then recovers
- Closing: thank you and wrap up

The text should contain elements that our 3-layer pipeline can detect:
- **Layer 0 targets**: specific dollar amounts, percentages, speaker changes, Q&A transition
- **Layer 1 targets**: keywords like "guidance", "outlook", "headwind", "uncertainty", sentiment-heavy language
- **Layer 2 targets**: subtle tone shifts, evasive language, strategic implications that need LLM understanding

## Task 2: Implement the transcript simulator

Implement `src/simulator/transcript_replay.py`:

```python
"""
Transcript Simulator — replays saved transcripts as a real-time stream.

Takes a transcript JSON file and yields TranscriptChunk objects one at a time
with configurable delay between chunks, simulating a live earnings call.
"""
```

Requirements:
- Load transcript from JSON file
- Convert each turn into a `TranscriptChunk` object (from src.models.schemas)
- `stream_id` should be configurable (default derived from filename)
- Auto-detect `is_qa_section` based on the `section` field
- Assign sequential `chunk_index` starting from 0
- Assign realistic timestamps (start from a base time, increment by 5-15 seconds randomly per chunk)

Provide two interfaces:
1. **Async generator** `async def replay_transcript(filepath, stream_id, delay_seconds=2.0)` — yields chunks with real delay (for simulating real-time)
2. **Sync generator** `def replay_transcript_sync(filepath, stream_id, delay_seconds=0)` — yields all chunks immediately (for testing/debugging)
3. **Batch loader** `def load_transcript(filepath, stream_id)` — returns List[TranscriptChunk] all at once

Also create a simple CLI entry point at the bottom:
```python
if __name__ == "__main__":
    # Quick test: load and print first 5 chunks
```

## Task 3: Write a basic test

Create `tests/test_simulator.py`:
- Test that sample transcript loads correctly
- Test that all chunks have required fields populated
- Test that chunk_index is sequential
- Test that is_qa_section is True only for Q&A section chunks
- Test that timestamps are monotonically increasing

Run the tests with: `python -m pytest tests/test_simulator.py -v`

## Task 4: Update requirements.txt

Add:
```
pytest>=7.0
```

## Task 5: Git commit

```bash
git add -A && git commit -m "Phase 2: transcript simulator with sample data and tests"
```
