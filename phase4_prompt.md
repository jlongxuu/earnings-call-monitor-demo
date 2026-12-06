# Phase 4: Layer 1 — Keyword Matching + Sentiment Scoring

## Context

Layer 1 adds lightweight NLP on top of Layer 0's structural detection. It runs on every chunk (like Layer 0) but uses:

1. **Loughran-McDonald financial sentiment dictionary** — a well-established word list specifically designed for financial text (unlike generic sentiment tools that misclassify words like "liability" or "risk" which are neutral in finance)
2. **Sliding window sentiment tracking** — monitors sentiment trend over the last N chunks to detect sudden shifts
3. **Escalation logic** — decides whether a chunk should be sent to Layer 2 (LLM) for deeper analysis

Layer 1's job is NOT to produce final alerts for the user (Layer 0 already does that for structural events). Layer 1's primary job is to **enrich chunks with sentiment data** and **decide what gets escalated to Layer 2**.

However, Layer 1 also produces alerts for:
- Keyword matches from analyst-defined rules (rule_type == "keyword")  
- Significant sentiment shifts (rule_type == "sentiment_shift")

## Task 1: Implement Loughran-McDonald sentiment scorer

Create `src/layer1/lm_dictionary.py`:

```python
"""
Loughran-McDonald Financial Sentiment Dictionary

A curated subset of the Loughran-McDonald word lists commonly used in financial
text analysis. Contains positive, negative, uncertain, and litigious word categories.

Reference: Loughran & McDonald (2011), "When Is a Liability Not a Liability?"
"""
```

We don't need the full 80,000-word LM dictionary. Create a **curated subset** of ~200-300 words that are most relevant to earnings calls. Organize into these categories:

### NEGATIVE words (~100 words):
Include words like: loss, decline, deteriorate, adverse, downturn, impairment, restructuring, litigation, penalty, weakness, shortfall, miss, disappoint, headwind, challenge, concern, risk, threat, slowdown, contraction, pressure, deficit, default, bankruptcy, layoff, closure, writeoff, depreciation, unfavorable, negative, poor, difficult, uncertain, volatility, disruption, constraint, limitation, obstacle, setback, damage, harm, expose, vulnerable, downgrade, underperform, below, worse, worsen, fell, dropped, decreased, reduced, diminished, eroded, squeezed, compressed, impacted, suffered, struggled, warned, cautioned... (fill to ~100)

### POSITIVE words (~80 words):
Include: growth, increase, improve, strong, record, exceed, beat, momentum, opportunity, innovation, expand, gain, profit, outperform, robust, resilient, accelerate, strength, favorable, optimistic, confident, pleased, excited, proud, milestone, breakthrough, transform, efficiency, enhance, upgrade, diversify, premium, leading, best, outstanding, exceptional, remarkable, impressive, surpass, thrive, flourish, solid, healthy, above, higher, upside, raised, upgraded, positive, successful, achieve... (fill to ~80)

### UNCERTAINTY words (~40 words):
Include: may, might, could, possibly, approximately, uncertain, unclear, unpredictable, contingent, variable, fluctuate, tentative, depend, conditional, subject to, risk, exposure, potential, prospect, assume, estimate, preliminary, volatile, indeterminate, undetermined, unresolved, pending, speculative... (fill to ~40)

### LITIGIOUS words (~30 words):
Include: litigation, lawsuit, regulatory, compliance, investigation, subpoena, settlement, enforcement, violation, penalty, fine, sanction, claim, alleged, defendant, plaintiff, court, tribunal, injunction, arbitration, antitrust, indictment, cease, prohibit, mandate, statute, decree, injunctive... (fill to ~30)

Provide a function:
```python
def score_sentiment(text: str) -> dict:
    """
    Score a text using Loughran-McDonald word lists.
    
    Returns:
        {
            "positive_count": int,
            "negative_count": int, 
            "uncertainty_count": int,
            "litigious_count": int,
            "positive_words": List[str],   # actual words found
            "negative_words": List[str],
            "uncertainty_words": List[str],
            "litigious_words": List[str],
            "net_score": float,  # (positive - negative) / total_words, 0.0 if no matches
            "total_sentiment_words": int,
            "word_count": int  # total words in text
        }
    """
```

- Tokenize by splitting on whitespace and stripping punctuation
- Case-insensitive matching
- Return the matched words for transparency/debugging

## Task 2: Implement Layer 1 engine

Implement `src/layer1/keyword_sentiment.py`:

```python
"""
Layer 1: Keyword Matching + Sentiment Analysis Engine

Runs on every transcript chunk. Provides:
1. Sentiment scoring via Loughran-McDonald dictionary
2. Sliding window sentiment trend tracking
3. Keyword matching against analyst-defined rules
4. Escalation decisions for Layer 2

Input: TranscriptChunk + List[AlertRule] + sentiment history
Output: Layer1Result (enrichment data + alerts + escalation flag)
"""
```

### Define a Layer1Result dataclass (not Pydantic, just a simple dataclass):

```python
@dataclass
class Layer1Result:
    chunk: TranscriptChunk
    sentiment: dict                    # output of score_sentiment()
    alerts: List[AlertOutput]          # alerts generated by Layer 1
    escalate_to_layer2: bool           # should this chunk go to LLM?
    escalation_reasons: List[str]      # why it should be escalated (for logging)
```

### Core components:

#### 1. `SentimentTracker` class
Maintains a sliding window of sentiment scores across chunks for a given stream.

```python
class SentimentTracker:
    def __init__(self, window_size: int = 10):
        # Stores last N sentiment scores per stream_id
    
    def update(self, stream_id: str, sentiment: dict) -> dict:
        """
        Add new sentiment score, return trend analysis:
        {
            "current_score": float,
            "window_avg": float,
            "window_std": float,
            "score_change": float,      # current - previous
            "trend": str,               # "improving" | "declining" | "stable"
            "is_anomaly": bool,         # current score deviates > 2 std from window avg
            "window_scores": List[float] # last N scores for debugging
        }
        """
    
    def reset(self, stream_id: str):
        """Clear history for a stream."""
```

- "stable" if abs(score_change) < 0.05
- "improving" if score_change >= 0.05  
- "declining" if score_change <= -0.05
- "is_anomaly" if abs(current - window_avg) > 2 * window_std (and window has at least 3 scores)

#### 2. `detect_keywords(chunk, rules) -> List[AlertOutput]`
- For rules where `rule_type == "keyword"`:
  - Check if any of the rule's `keywords` appear in the chunk text (case-insensitive)
  - Support simple phrase matching (not just single words — "raised guidance" should match)
  - Apply `speaker_filter` if defined in the rule
  - Generate alert with matched keywords in metadata

#### 3. `detect_sentiment_shift(chunk, sentiment, trend, rules) -> List[AlertOutput]`
- For rules where `rule_type == "sentiment_shift"`:
  - Check if the trend shows `is_anomaly == True` or if `net_score` < rule's `sentiment_threshold`
  - Generate alert with sentiment data in metadata
- Also generate an alert (priority: yellow) if `is_anomaly` is True even without a specific rule (this is a built-in safety net)

#### 4. `decide_escalation(chunk, sentiment, trend, layer0_alerts, layer1_alerts, rules) -> Tuple[bool, List[str]]`
Decides whether this chunk should be escalated to Layer 2 (LLM).

Escalate if ANY of these conditions are true:
- Layer 0 generated a **red** priority alert for this chunk
- Sentiment is_anomaly is True
- Sentiment net_score < -0.3 (strongly negative)
- A keyword rule with a `topic_description` field was triggered (meaning the analyst wants LLM-level analysis on this topic)  
- Chunk is in Q&A section AND speaker_role is CEO or CFO AND sentiment is declining
- Any rule with `rule_type == "topic"` exists AND the chunk's text contains at least 2 of the rule's keywords (partial topic match → let LLM confirm)

Return (should_escalate: bool, reasons: List[str])

#### 5. Main entry point:

```python
def run_layer1(
    chunk: TranscriptChunk,
    rules: List[AlertRule],
    sentiment_tracker: SentimentTracker,
    layer0_alerts: List[AlertOutput] = None
) -> Layer1Result:
    """
    Run Layer 1 analysis on a single chunk.
    
    Args:
        chunk: the transcript chunk to analyze
        rules: analyst-defined alert rules
        sentiment_tracker: shared sentiment tracker (maintains state across chunks)
        layer0_alerts: alerts from Layer 0 for this same chunk (used for escalation logic)
    
    Returns:
        Layer1Result with sentiment data, alerts, and escalation decision
    """
```

Flow:
1. Score sentiment using LM dictionary
2. Update sentiment tracker, get trend
3. Run keyword detection
4. Run sentiment shift detection
5. Run escalation decision
6. Return Layer1Result

Set `trigger_layer = 1` on all Layer 1 alerts.

## Task 3: Write unit tests

Create `tests/test_layer1.py`:

1. **test_lm_sentiment_positive**: Text with clearly positive financial language → positive net_score
2. **test_lm_sentiment_negative**: Text with clearly negative language → negative net_score
3. **test_lm_sentiment_neutral**: Generic text with no financial sentiment words → net_score of 0.0
4. **test_lm_matched_words**: Verify that matched words are correctly returned
5. **test_sentiment_tracker_trend**: Feed 5 stable scores then one very negative → is_anomaly should be True
6. **test_sentiment_tracker_stable**: Feed consistent scores → trend is "stable"
7. **test_keyword_detection**: Rule with keywords ["iPhone", "demand"], chunk mentions both → alert fires
8. **test_keyword_phrase_match**: Rule with keyword "raised guidance", chunk contains "we raised guidance" → match
9. **test_keyword_speaker_filter**: Rule with speaker_filter ["CFO"], chunk speaker is CEO → no alert
10. **test_escalation_red_alert**: Layer 0 produced a red alert → escalation is True
11. **test_escalation_anomaly**: Sentiment anomaly detected → escalation is True
12. **test_escalation_no_trigger**: Normal chunk, no red alerts, no anomaly → escalation is False
13. **test_run_layer1_integration**: Run full layer1 on a chunk with a keyword match, verify Layer1Result fields

Run: `python -m pytest tests/test_layer1.py -v`

## Task 4: Integration test with simulator

Create `tests/test_layer1_integration.py`:

- Load sample Apple transcript
- Create alert rules from the example config (load config/example_alert_rules.json)
- Run every chunk through Layer 0 first, then Layer 1 (passing Layer 0 alerts)
- Track: total Layer 1 alerts, escalation count, sentiment trend across the call
- Print summary:
  - Total Layer 1 alerts by type
  - How many chunks escalated to Layer 2
  - Average sentiment by section (prepared_remarks vs Q&A)
  - Chunks with the most negative sentiment (top 3)

Run: `python -m pytest tests/test_layer1_integration.py -v -s`

## Task 5: Git commit

```bash
git add -A && git commit -m "Phase 4: Layer 1 keyword + sentiment detection with LM dictionary"
```
