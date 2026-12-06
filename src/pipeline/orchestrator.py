"""
Pipeline Orchestrator — Runs the full detection pipeline on transcript streams.

Coordinates Layer 0 → Layer 1 → Layer 2 → Alert Manager for each chunk,
supporting both single-stream and multi-stream monitoring.
"""
from __future__ import annotations

from typing import Callable, List, Optional

from src.layer0.structural import run_layer0
from src.layer1.keyword_sentiment import Layer1Result, SentimentTracker, run_layer1
from src.layer2.llm_analysis import Layer2Analyzer, Layer2Result
from src.layer2.llm_client import LLMConfig
from src.layer2.mock_llm import MockLLMClient
from src.models.schemas import AlertRule, TranscriptChunk
from src.pipeline.alert_manager import AlertManager


class PipelineOrchestrator:
    def __init__(
        self,
        alert_rules: List[AlertRule],
        llm_config: Optional[LLMConfig] = None,
        use_mock_llm: bool = True,
        context_window_size: int = 5,
    ):
        self.alert_rules = alert_rules
        self.alert_manager = AlertManager(context_window_size=context_window_size)
        self.sentiment_tracker = SentimentTracker()

        if use_mock_llm:
            mock_client = MockLLMClient(llm_config)
            self.layer2 = Layer2Analyzer.__new__(Layer2Analyzer)
            self.layer2.client = mock_client
        else:
            self.layer2 = Layer2Analyzer(llm_config)

    def process_chunk(
        self,
        chunk: TranscriptChunk,
        previous_chunk: Optional[TranscriptChunk] = None,
    ) -> dict:
        """
        Process a single chunk through the full pipeline.

        Returns:
        {
            "chunk": TranscriptChunk,
            "layer0_alerts": List[AlertOutput],
            "layer1_result": Layer1Result,
            "layer2_result": Optional[Layer2Result],
            "new_alerts": List[AlertOutput],
            "escalated": bool,
        }
        """
        # 1. Fill context_after for alerts from previous chunks, then add to buffer
        self.alert_manager.fill_context_after(chunk)
        self.alert_manager.add_chunk_to_buffer(chunk)

        # 2. Run Layer 0
        layer0_alerts = run_layer0(chunk, previous_chunk, self.alert_rules)

        # 3. Run Layer 1
        layer1_result: Layer1Result = run_layer1(
            chunk, self.alert_rules, self.sentiment_tracker, layer0_alerts
        )

        # 4. Run Layer 2 if escalated
        layer2_result: Optional[Layer2Result] = None
        escalated = layer1_result.escalate_to_layer2

        if escalated:
            # Build TranscriptChunk context from buffer texts
            context_texts = self.alert_manager.get_context_before(chunk.stream_id)
            # Layer2Analyzer.analyze expects List[TranscriptChunk] for context;
            # we create minimal stub chunks from the buffered texts
            context_chunks = _texts_to_stub_chunks(context_texts, chunk)
            layer2_result = self.layer2.analyze(
                chunk,
                context_before=context_chunks,
                context_after=[],
                rules=self.alert_rules,
                escalation_reasons=layer1_result.escalation_reasons,
            )

        # 5. Collect Layer 2 alerts (empty list if not escalated)
        layer2_alerts = layer2_result.alerts if layer2_result else []

        # 6. Process through alert manager
        new_alerts = self.alert_manager.process_alerts(
            chunk,
            layer0_alerts=layer0_alerts,
            layer1_alerts=layer1_result.alerts,
            layer2_alerts=layer2_alerts,
        )

        return {
            "chunk": chunk,
            "layer0_alerts": layer0_alerts,
            "layer1_result": layer1_result,
            "layer2_result": layer2_result,
            "new_alerts": new_alerts,
            "escalated": escalated,
        }

    def process_stream(self, chunks: List[TranscriptChunk]) -> dict:
        """
        Process an entire stream of chunks sequentially.

        Returns:
        {
            "stream_id": str,
            "total_chunks": int,
            "results": List[dict],
            "alert_summary": dict,
        }
        """
        stream_id = chunks[0].stream_id if chunks else "unknown"
        results = []
        previous_chunk: Optional[TranscriptChunk] = None

        for chunk in chunks:
            result = self.process_chunk(chunk, previous_chunk)
            results.append(result)
            previous_chunk = chunk

        return {
            "stream_id": stream_id,
            "total_chunks": len(chunks),
            "results": results,
            "alert_summary": self.alert_manager.get_alert_summary(),
        }

    async def process_stream_realtime(
        self,
        transcript_path: str,
        stream_id: str,
        delay_seconds: float = 2.0,
        on_chunk: Optional[Callable] = None,
        on_alert: Optional[Callable] = None,
    ) -> None:
        """
        Process a stream in real-time using the transcript simulator.

        on_chunk(result_dict) is called after each chunk is processed.
        on_alert(alert) is called for each new alert.
        """
        from src.simulator.transcript_replay import replay_transcript

        previous_chunk: Optional[TranscriptChunk] = None
        async for chunk in replay_transcript(transcript_path, stream_id, delay_seconds):
            result = self.process_chunk(chunk, previous_chunk)
            previous_chunk = chunk

            if on_chunk:
                on_chunk(result)

            if on_alert:
                for alert in result["new_alerts"]:
                    on_alert(alert)


# ---------------------------------------------------------------------------
# Internal helper
# ---------------------------------------------------------------------------

def _texts_to_stub_chunks(
    texts: List[str], reference_chunk: TranscriptChunk
) -> List[TranscriptChunk]:
    """Create minimal TranscriptChunk objects from plain text strings for LLM context."""
    stubs = []
    for text in texts:
        stubs.append(
            TranscriptChunk(
                stream_id=reference_chunk.stream_id,
                chunk_index=-1,
                timestamp=reference_chunk.timestamp,
                speaker_name="(context)",
                speaker_role=None,
                text=text,
                is_qa_section=reference_chunk.is_qa_section,
            )
        )
    return stubs
