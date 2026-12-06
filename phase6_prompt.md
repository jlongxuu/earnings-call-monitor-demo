# Phase 6: Alert Manager + Pipeline Orchestration

Before starting, press Shift+Tab to enable auto-accept mode.

## Context

We now have all three detection layers working independently. Phase 6 wires them together into a single pipeline and adds the Alert Manager — the central component that:

1. Orchestrates the flow: chunk → Layer 0 → Layer 1 → (conditional) Layer 2
2. Deduplicates alerts across layers (same chunk might trigger alerts in multiple layers)
3. Resolves priority conflicts (Layer 0 says yellow, Layer 2 says red → red wins)
4. Fills in context_before and context_after on all alerts
5. Maintains a unified alert feed sorted by priority and time

## Task 1: Implement the Alert Manager

Create `src/pipeline/alert_manager.py`:

```python
"""
Alert Manager — Central alert processing and deduplication.

Receives alerts from all three detection layers, deduplicates them,
resolves priority conflicts, fills context windows, and maintains
a unified alert feed.
"""
```

### AlertManager class:

```python
class AlertManager:
    def __init__(self, context_window_size: int = 5):
        """
        Args:
            context_window_size: number of chunks before/after to include in alert context
        """
        self._alerts: List[AlertOutput] = []          # all alerts, ordered by time
        self._chunk_buffer: Dict[str, deque] = {}     # recent chunks per stream for context
        self._seen_keys: set = set()                   # for deduplication
    
    def process_alerts(
        self,
        chunk: TranscriptChunk,
        layer0_alerts: List[AlertOutput],
        layer1_alerts: List[AlertOutput],
        layer2_alerts: List[AlertOutput],
    ) -> List[AlertOutput]:
        """
        Process alerts from all layers for a single chunk.
        
        1. Merge all alerts
        2. Deduplicate (same rule + same chunk text = duplicate)
        3. Resolve priority (keep highest priority per rule)
        4. Fill context_before from chunk buffer
        5. Store and return new alerts
        
        Returns: list of new, deduplicated alerts for this chunk
        """
    
    def add_chunk_to_buffer(self, chunk: TranscriptChunk):
        """Add chunk to the rolling buffer for context filling."""
        # Buffer per stream_id, keep last context_window_size chunks
    
    def get_context_before(self, stream_id: str, n: int = None) -> List[str]:
        """Get the last N chunk texts for a stream."""
    
    def fill_context_after(self, chunk: TranscriptChunk):
        """
        Retroactively fill context_after for recent alerts.
        Called when a new chunk arrives — check if any recent alerts
        from the same stream still need context_after filled.
        """
    
    def get_all_alerts(self, stream_id: str = None) -> List[AlertOutput]:
        """Get all alerts, optionally filtered by stream_id."""
    
    def get_alerts_by_priority(self, priority: str, stream_id: str = None) -> List[AlertOutput]:
        """Get alerts filtered by priority level."""
    
    def get_recent_alerts(self, n: int = 10, stream_id: str = None) -> List[AlertOutput]:
        """Get the N most recent alerts."""
    
    def get_alert_summary(self) -> dict:
        """
        Return a summary of all alerts:
        {
            "total": int,
            "by_priority": {"red": int, "yellow": int, "info": int},
            "by_layer": {0: int, 1: int, 2: int},
            "by_stream": {"stream_id": int, ...},
            "red_alerts": [list of red alert objects]  
        }
        """
```

### Deduplication logic:

Generate a dedup key for each alert: `f"{alert.trigger_rule_id}:{hash(alert.trigger_text)[:20]}"`

If two alerts have the same dedup key (same rule triggered on same text), keep only the one with:
1. Higher priority (red > yellow > info)
2. Higher trigger_layer (Layer 2 > Layer 1 > Layer 0, since higher layers are more precise)

### Context filling:

When `process_alerts()` is called:
- `context_before` is filled immediately from the chunk buffer
- `context_after` can't be filled yet (future chunks haven't arrived)

When `fill_context_after()` is called with a new chunk:
- Look at recent alerts from the same stream
- For any alert where `len(context_after) < context_window_size`, append the new chunk's text

This means context_after is filled gradually as new chunks arrive.

## Task 2: Implement the Pipeline Orchestrator

Create `src/pipeline/orchestrator.py`:

```python
"""
Pipeline Orchestrator — Runs the full detection pipeline on transcript streams.

Coordinates Layer 0 → Layer 1 → Layer 2 → Alert Manager for each chunk,
supporting both single-stream and multi-stream monitoring.
"""
```

### PipelineOrchestrator class:

```python
class PipelineOrchestrator:
    def __init__(
        self,
        alert_rules: List[AlertRule],
        llm_config: LLMConfig = None,
        use_mock_llm: bool = True,        # default to mock for safety
        context_window_size: int = 5,
    ):
        self.alert_rules = alert_rules
        self.alert_manager = AlertManager(context_window_size=context_window_size)
        self.sentiment_tracker = SentimentTracker()
        
        # Layer 2 setup
        if use_mock_llm:
            # use MockLLMClient
        else:
            # use real LLMClient with llm_config
        self.layer2 = Layer2Analyzer(...)
    
    def process_chunk(self, chunk: TranscriptChunk, previous_chunk: TranscriptChunk = None) -> dict:
        """
        Process a single chunk through the full pipeline.
        
        Returns:
        {
            "chunk": TranscriptChunk,
            "layer0_alerts": List[AlertOutput],
            "layer1_result": Layer1Result,
            "layer2_result": Optional[Layer2Result],   # None if not escalated
            "new_alerts": List[AlertOutput],            # deduplicated alerts from alert_manager
            "escalated": bool,
        }
        """
        # 1. Add chunk to alert manager buffer (for context)
        # 2. Fill context_after for previous alerts
        # 3. Run Layer 0
        # 4. Run Layer 1 (pass layer0_alerts for escalation decision)
        # 5. If escalated, run Layer 2 (pass context from buffer)
        # 6. Process all alerts through alert manager
        # 7. Return results dict
    
    def process_stream(self, chunks: List[TranscriptChunk]) -> dict:
        """
        Process an entire stream of chunks sequentially.
        
        Returns:
        {
            "stream_id": str,
            "total_chunks": int,
            "results": List[dict],         # list of process_chunk results
            "alert_summary": dict,          # from alert_manager.get_alert_summary()
        }
        """
        # Loop through chunks, tracking previous_chunk
    
    async def process_stream_realtime(
        self, 
        transcript_path: str,
        stream_id: str,
        delay_seconds: float = 2.0,
        on_chunk: callable = None,         # callback for each chunk result
        on_alert: callable = None,         # callback for each new alert
    ):
        """
        Process a stream in real-time using the transcript simulator.
        
        on_chunk(result_dict) is called after each chunk is processed.
        on_alert(alert) is called for each new alert — this is what the UI will hook into.
        """
        # Use replay_transcript async generator
        # Process each chunk through process_chunk
        # Call callbacks
```

## Task 3: Create a CLI demo runner

Create `src/demo_runner.py`:

```python
"""
Demo Runner — Command-line demo of the full pipeline.

Loads a sample transcript and alert config, runs the pipeline,
and prints results in a readable format.
"""
```

When run with `python -m src.demo_runner`:

1. Load the sample Apple transcript
2. Load alert rules from config/example_alert_rules.json
3. Create PipelineOrchestrator with mock LLM
4. Process all chunks through the pipeline
5. Print a formatted output showing:
   - For each chunk: speaker, text preview (first 80 chars), number of alerts, escalation status
   - Highlight red alerts in the output (use ANSI colors: \033[91m for red, \033[93m for yellow, \033[0m for reset)
   - At the end: full alert summary (total, by priority, by layer)
   - List all red and yellow alerts with their details

Make sure this is runnable from the project root: `python -m src.demo_runner`

## Task 4: Write tests

Create `tests/test_alert_manager.py`:

1. **test_deduplication**: Two alerts with same rule_id and trigger_text → only one kept
2. **test_priority_resolution**: Same dedup key, one yellow one red → red kept
3. **test_layer_resolution**: Same dedup key and priority, Layer 0 vs Layer 2 → Layer 2 kept
4. **test_context_before**: Process 3 chunks, alert on chunk 3 → context_before has chunk 1 and 2 text
5. **test_context_after_filling**: Alert on chunk 2, then process chunks 3,4,5 → context_after filled
6. **test_get_alerts_by_priority**: Add mixed alerts → filter by "red" returns only red
7. **test_get_alert_summary**: Verify summary counts are correct
8. **test_multi_stream_isolation**: Alerts from stream A don't get stream B's context

Create `tests/test_orchestrator.py`:

1. **test_process_chunk_basic**: Process one chunk → returns valid result dict with all keys
2. **test_process_chunk_no_escalation**: Boring chunk → layer2_result is None, escalated is False
3. **test_process_stream**: Process full sample transcript → returns valid stream result with alert_summary
4. **test_process_stream_alert_count**: Total alerts should be less than sum of Layer 0+1+2 alerts (because of deduplication)
5. **test_pipeline_end_to_end**: Load sample transcript and config, run process_stream, verify:
   - At least one red alert exists
   - Alert summary totals are consistent
   - All alerts have context_before filled (except possibly the first few chunks)

Run: `python -m pytest tests/test_alert_manager.py tests/test_orchestrator.py -v`

## Task 5: Run the demo

Run: `python -m src.demo_runner`

Capture the output — this is our first end-to-end pipeline run with formatted output.

## Task 6: Git commit

```bash
git add -A && git commit -m "Phase 6: Alert Manager, Pipeline Orchestrator, and CLI demo runner"
git push
```
