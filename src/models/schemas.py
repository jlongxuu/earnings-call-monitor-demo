from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class TranscriptChunk(BaseModel):
    """Atomic unit of data flowing through the detection pipeline."""

    stream_id: str
    chunk_index: int
    timestamp: datetime
    speaker_name: str
    speaker_role: Optional[str] = None
    text: str
    is_qa_section: bool = False


class AlertRule(BaseModel):
    """Analyst-defined rule specifying what events to detect in a given stream."""

    rule_id: str
    rule_name: str
    stream_id: str  # Use "*" to match all streams
    priority: str   # "red" | "yellow" | "info"
    rule_type: str  # "keyword" | "speaker_change" | "numeric_threshold" | "topic" | "sentiment_shift"
    keywords: Optional[List[str]] = None
    speaker_filter: Optional[List[str]] = None
    numeric_patterns: Optional[List[str]] = None
    topic_description: Optional[str] = None
    reference_context: Optional[str] = None  # Analyst-provided benchmark numbers, estimates, background
    sentiment_threshold: Optional[float] = None
    enabled: bool = True


class AlertOutput(BaseModel):
    """Alert produced when a detection rule fires; consumed by the UI and notification system."""

    alert_id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: datetime
    stream_id: str
    priority: str   # "red" | "yellow" | "info"
    trigger_layer: int  # 0, 1, or 2
    trigger_rule_id: str
    trigger_rule_name: str
    headline: str
    trigger_text: str
    context_before: List[str]
    context_after: List[str]
    speaker_name: str
    speaker_role: Optional[str] = None
    metadata: Dict = Field(default_factory=dict)


class MonitorConfig(BaseModel):
    """Top-level configuration for monitoring a specific earnings call stream."""

    stream_id: str
    company_name: str
    ticker: str
    event_type: str  # "earnings_call" | "investor_day" | "conference"
    alert_rules: List[AlertRule]
    context_window_size: int = 5
    created_at: datetime
