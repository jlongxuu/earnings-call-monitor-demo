"""
Alert Manager — Central alert processing and deduplication.

Receives alerts from all three detection layers, deduplicates them,
resolves priority conflicts, fills context windows, and maintains
a unified alert feed.
"""
from __future__ import annotations

from collections import deque
from typing import Dict, List, Optional

from src.models.schemas import AlertOutput, TranscriptChunk

_PRIORITY_ORDER = {"red": 0, "yellow": 1, "info": 2}


def _dedup_key(alert: AlertOutput) -> str:
    return f"{alert.trigger_rule_id}:{hash(alert.trigger_text)}"


def _higher_priority(a: AlertOutput, b: AlertOutput) -> AlertOutput:
    """Return the alert with higher priority; prefer higher trigger_layer on tie."""
    pa = _PRIORITY_ORDER[a.priority]
    pb = _PRIORITY_ORDER[b.priority]
    if pa < pb:
        return a
    if pb < pa:
        return b
    # Same priority — prefer higher layer (more precise analysis)
    return a if a.trigger_layer >= b.trigger_layer else b


class AlertManager:
    def __init__(self, context_window_size: int = 5):
        """
        Args:
            context_window_size: number of chunks before/after to include in alert context
        """
        self._alerts: List[AlertOutput] = []
        self._chunk_buffer: Dict[str, deque] = {}
        self._seen_keys: Dict[str, AlertOutput] = {}
        self.context_window_size = context_window_size

    def add_chunk_to_buffer(self, chunk: TranscriptChunk) -> None:
        """Add chunk to the rolling buffer for context filling."""
        sid = chunk.stream_id
        if sid not in self._chunk_buffer:
            self._chunk_buffer[sid] = deque(maxlen=self.context_window_size)
        self._chunk_buffer[sid].append(chunk)

    def get_context_before(self, stream_id: str, n: Optional[int] = None) -> List[str]:
        """Get the last N chunk texts for a stream (excluding the current chunk which was just added)."""
        if n is None:
            n = self.context_window_size
        buf = self._chunk_buffer.get(stream_id, deque())
        # The current chunk has already been added; context_before = everything before it
        chunks = list(buf)
        # Exclude the last element (the current chunk itself)
        prior = chunks[:-1] if chunks else []
        return [c.text for c in prior[-n:]]

    def fill_context_after(self, chunk: TranscriptChunk) -> None:
        """
        Retroactively fill context_after for recent alerts from the same stream.
        Called when a new chunk arrives — appends the chunk text to alerts that
        still have fewer than context_window_size context_after entries.
        """
        for alert in self._alerts:
            if alert.stream_id != chunk.stream_id:
                continue
            if len(alert.context_after) < self.context_window_size:
                # Don't include the alert's own chunk text as context_after
                if chunk.text != alert.trigger_text:
                    alert.context_after.append(chunk.text)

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
        all_incoming = layer0_alerts + layer1_alerts + layer2_alerts

        # Deduplicate: among incoming alerts first, then vs already-stored alerts
        incoming_best: Dict[str, AlertOutput] = {}
        for alert in all_incoming:
            key = _dedup_key(alert)
            if key not in incoming_best:
                incoming_best[key] = alert
            else:
                incoming_best[key] = _higher_priority(incoming_best[key], alert)

        new_alerts: List[AlertOutput] = []
        for key, alert in incoming_best.items():
            if key in self._seen_keys:
                # Already have this dedup key — keep the better one
                existing = self._seen_keys[key]
                better = _higher_priority(existing, alert)
                if better is not existing:
                    # Replace in stored list
                    idx = self._alerts.index(existing)
                    better.context_before = existing.context_before
                    better.context_after = existing.context_after
                    self._alerts[idx] = better
                    self._seen_keys[key] = better
            else:
                # Fill context_before from buffer (current chunk is already in buffer)
                alert.context_before = self.get_context_before(chunk.stream_id)
                alert.context_after = []
                self._alerts.append(alert)
                self._seen_keys[key] = alert
                new_alerts.append(alert)

        return new_alerts

    def get_all_alerts(self, stream_id: Optional[str] = None) -> List[AlertOutput]:
        """Get all alerts, optionally filtered by stream_id."""
        if stream_id is None:
            return list(self._alerts)
        return [a for a in self._alerts if a.stream_id == stream_id]

    def get_alerts_by_priority(
        self, priority: str, stream_id: Optional[str] = None
    ) -> List[AlertOutput]:
        """Get alerts filtered by priority level."""
        alerts = self.get_all_alerts(stream_id)
        return [a for a in alerts if a.priority == priority]

    def get_recent_alerts(
        self, n: int = 10, stream_id: Optional[str] = None
    ) -> List[AlertOutput]:
        """Get the N most recent alerts."""
        alerts = self.get_all_alerts(stream_id)
        return alerts[-n:]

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
        by_priority: Dict[str, int] = {"red": 0, "yellow": 0, "info": 0}
        by_layer: Dict[int, int] = {0: 0, 1: 0, 2: 0}
        by_stream: Dict[str, int] = {}

        for alert in self._alerts:
            by_priority[alert.priority] = by_priority.get(alert.priority, 0) + 1
            by_layer[alert.trigger_layer] = by_layer.get(alert.trigger_layer, 0) + 1
            by_stream[alert.stream_id] = by_stream.get(alert.stream_id, 0) + 1

        return {
            "total": len(self._alerts),
            "by_priority": by_priority,
            "by_layer": by_layer,
            "by_stream": by_stream,
            "red_alerts": [a for a in self._alerts if a.priority == "red"],
        }
