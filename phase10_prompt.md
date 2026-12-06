# Phase 10: Natural Language Rule Creation + Dynamic Rule Addition

Before starting, press Shift+Tab to enable auto-accept mode.

## Context

This is the core personalization feature that differentiates us from keyword-matching tools like Quartr. Analysts describe what they care about in natural language (often in Chinese or mixed Chinese-English), and the system automatically generates structured alert rules. The rules feed all three detection layers: keywords for Layer 0/1, topic_description + reference_context for Layer 2.

## Task 1: Create the rule generation module

Create `src/pipeline/rule_generator.py`:

```python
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
```

### Core function:

```python
def generate_rules_from_brief(
    brief_text: str,
    company_name: str = "",
    ticker: str = "",
    event_type: str = "earnings_call",
    stream_id: str = "",
    llm_config: LLMConfig = None,
) -> List[AlertRule]:
```

### LLM prompt design:

System prompt:
```
You are an expert financial analyst assistant. Your job is to convert an analyst's 
natural language briefing into structured monitoring rules for an earnings call 
monitoring system.

The analyst may write in Chinese, English, or mixed language. Always generate 
keywords in ENGLISH since the earnings call transcript is in English.

For each distinct focus point the analyst mentions, generate ONE rule object.

Respond ONLY with valid JSON — an array of rule objects:
[
  {
    "rule_name": "short descriptive name in English",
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

3. TOPIC_DESCRIPTION: Write a detailed English description that captures the analyst's 
   full intent. This goes directly to the LLM in Layer 2, so be specific:
   - BAD: "Watch for macro commentary"
   - GOOD: "Management commentary on macroeconomic conditions affecting IT consulting 
     demand — specifically whether enterprise clients are increasing or decreasing 
     discretionary technology spending and large transformation projects"

4. REFERENCE_CONTEXT: Extract ANY numbers, estimates, or background knowledge:
   - "St +15% Q4" → "Street estimate: Q4 exit growth rate +15%"
   - "buyside expecting 2025 revenue growth close to 20%" → preserve exactly
   - "埃森哲很多单子是政府" → "Accenture has significant government/federal contract exposure"
   - "co has already guided on 2026" → "Company has already provided 2026 margin guidance, unlikely to change"
   - If no reference data mentioned, set to null

5. SPEAKER_FILTER: Set to ["CEO", "CFO"] for most financial/strategic topics.
   Set to null for broad monitoring. Set to specific roles if analyst mentions them.

6. MULTIPLE FOCUS POINTS: If the analyst lists several topics (numbered or separated 
   by semicolons/commas), generate a SEPARATE rule for each one.
```

User prompt:
```
Company: {company_name} ({ticker})
Event: {event_type}

Analyst's briefing:
{brief_text}

Generate monitoring rules based on this briefing.
```

### Parse and validate the response:

```python
def _parse_rules_response(response: dict, stream_id: str) -> List[AlertRule]:
    """
    Parse LLM JSON response into AlertRule objects.
    
    - Assign auto-generated rule_ids (e.g., "nl_rule_001")
    - Set stream_id on all rules
    - Set enabled=True
    - Validate required fields, skip malformed rules
    - Handle both single object and array responses
    """
```

### Also create a mock version for testing without API:

```python
def generate_rules_from_brief_mock(brief_text: str, ...) -> List[AlertRule]:
    """
    Simple keyword extraction without LLM.
    Splits text on common delimiters, extracts obvious keywords.
    For testing only.
    """
```

## Task 2: Update Layer 2 prompt to use reference_context

Modify `src/layer2/llm_analysis.py` — update `build_user_prompt()`:

After the "Analyst Alert Rules" section, add a new section:

```
## Reference Context (analyst-provided benchmarks)
{for each rule that has reference_context:}
- {rule_name}: {reference_context}

IMPORTANT: Compare management's statements against these benchmarks. 
If management gives a number, explicitly note whether it is above, below, 
or in-line with the analyst's reference expectations.
```

Also update `build_system_prompt()` — add to the classification guide:

```
When reference context is provided:
- If management's numbers BEAT the analyst's benchmarks → note this as a positive signal
- If management's numbers MISS the analyst's benchmarks → note this as a negative signal  
- If management avoids giving numbers that the analyst specifically asked about → flag as evasive
```

## Task 3: Add reference_context field to AlertRule schema

Modify `src/models/schemas.py`:

Add to AlertRule:
```python
reference_context: Optional[str] = None  # Analyst-provided benchmark numbers, estimates, background
```

## Task 4: Update the dashboard with Quick Rule Creator + Dynamic Rule Addition

Modify `src/ui/dashboard.py`:

### Add Quick Rule Creator in the sidebar:

```python
with st.sidebar:
    # ... existing config ...
    
    st.markdown("---")
    with st.expander("✨ Quick Rule Creator", expanded=False):
        st.caption("Describe what you want to monitor in natural language. Supports Chinese, English, or mixed.")
        
        brief_input = st.text_area(
            "Analyst briefing",
            placeholder="e.g., 重点关注 macro / IT spending 的点评，看市场环境有没有变好。对 GenAI 的点评。如果有提到关键词就立刻和我讲一下。\n\nStreet expects Q4 exit rate +15%, buyside consensus ~20% for 2025.",
            height=150,
            key="brief_input"
        )
        
        brief_company = st.text_input("Company (optional)", placeholder="e.g., Accenture", key="brief_company")
        brief_ticker = st.text_input("Ticker (optional)", placeholder="e.g., ACN", key="brief_ticker")
        
        use_mock_for_rules = st.session_state.get("use_mock_llm_checkbox", True)
        
        if st.button("🔮 Generate Rules", disabled=not brief_input, use_container_width=True):
            with st.spinner("Analyzing briefing..."):
                if use_mock_for_rules:
                    rules = generate_rules_from_brief_mock(brief_input, brief_company, brief_ticker)
                else:
                    rules = generate_rules_from_brief(brief_input, brief_company, brief_ticker)
                st.session_state.generated_rules = rules
        
        # Display generated rules for review
        if "generated_rules" in st.session_state and st.session_state.generated_rules:
            st.markdown("---")
            st.markdown("**Generated Rules:**")
            for i, rule in enumerate(st.session_state.generated_rules):
                priority_emoji = {"red": "🔴", "yellow": "🟡", "info": "🔵"}
                with st.container():
                    st.markdown(f"{priority_emoji.get(rule.priority, '⚪')} **{rule.rule_name}**")
                    st.caption(f"Keywords: {', '.join(rule.keywords or [])}")
                    if rule.topic_description:
                        st.caption(f"Topic: {rule.topic_description[:100]}...")
                    if rule.reference_context:
                        st.caption(f"📊 Reference: {rule.reference_context[:100]}...")
                    
                    # Allow priority override
                    new_priority = st.selectbox(
                        "Priority", ["red", "yellow", "info"],
                        index=["red", "yellow", "info"].index(rule.priority),
                        key=f"priority_{i}"
                    )
                    rule.priority = new_priority
            
            col_add, col_discard = st.columns(2)
            with col_add:
                if st.button("✅ Add to Monitor", use_container_width=True):
                    # If monitoring is running, dynamically add rules
                    if st.session_state.is_running or st.session_state.pipelines:
                        # Add rules to all active pipelines
                        for stream_id, pipeline in st.session_state.pipelines.items():
                            for rule in st.session_state.generated_rules:
                                rule.stream_id = stream_id  # or "*" for all streams
                                rule.enabled = True
                                pipeline.alert_rules.append(rule)
                        st.success(f"Added {len(st.session_state.generated_rules)} rules to active monitoring!")
                    else:
                        # Store for when monitoring starts
                        if "pending_rules" not in st.session_state:
                            st.session_state.pending_rules = []
                        st.session_state.pending_rules.extend(st.session_state.generated_rules)
                        st.success(f"Saved {len(st.session_state.generated_rules)} rules. They'll be active when you start monitoring.")
                    st.session_state.generated_rules = []
                    st.rerun()
            with col_discard:
                if st.button("❌ Discard", use_container_width=True):
                    st.session_state.generated_rules = []
                    st.rerun()
```

### Integrate pending_rules into start_monitoring:

When start_monitoring() is called, merge any pending_rules with the rules from the config file:

```python
def start_monitoring(stream_configs, use_mock, context_window):
    # ... existing code ...
    
    # Add any pending rules from Quick Rule Creator
    pending = st.session_state.get("pending_rules", [])
    if pending:
        for stream_id, pipeline in st.session_state.pipelines.items():
            for rule in pending:
                rule_copy = rule.copy()
                rule_copy.stream_id = stream_id
                pipeline.alert_rules.append(rule_copy)
        st.session_state.pending_rules = []
```

### Show active custom rules count:

In the sidebar, after Stream Status, show:
```python
# Count of custom rules (from Quick Rule Creator)
custom_count = sum(1 for r in pipeline.alert_rules if r.rule_id.startswith("nl_rule_"))
if custom_count > 0:
    st.caption(f"+ {custom_count} custom rules from briefing")
```

## Task 5: Write tests

Create `tests/test_rule_generator.py`:

1. **test_mock_generator_basic**: Input "watch for macro and IT spending" → generates at least 1 rule with relevant keywords
2. **test_mock_generator_multiple**: Input with numbered list → generates multiple rules
3. **test_mock_generator_priority**: Input with "立刻" → rule has priority "red"
4. **test_parse_rules_response**: Valid JSON array → correct AlertRule objects
5. **test_parse_rules_response_malformed**: Partially broken JSON → skips bad rules, returns good ones
6. **test_reference_context_in_prompt**: Build user prompt with rules that have reference_context → verify the reference section appears in the prompt

Run: `python -m pytest tests/test_rule_generator.py -v`

## Task 6: Integration test

Create a quick test script `tests/test_rule_generator_integration.py`:

- Use the REAL LLM (skip if no API key) to test with these real analyst briefs:
  1. "重点是 1. 对 macro / IT spending / discretionary project 的点评，看市场环境对咨询有没有变好；2. 对 GenAI 点评；3. 对 DOGE 点评，埃森哲很多单子是政府。有提到关键词就立刻和我讲一下"
  2. "Focus on any commentary that steers to the 2024e exit growth rate (St +15% Q4) as an initial read for where 2025 guide will ultimately shake out (St +16%). Buyside expecting 2025 revenue growth close to 20%."
  3. "那几个核心点：US Mkt share, NFL, Parlays/Hold, Tax。提到就立刻发给我"

- Print the generated rules for manual inspection
- Verify: correct number of rules, keywords are in English, reference_context extracted where present

Run: `python -m pytest tests/test_rule_generator_integration.py -v -s`

## Task 7: Git commit and push

```bash
git add -A && git commit -m "Phase 10: Natural language rule creation with reference context and dynamic addition"
git push
```
