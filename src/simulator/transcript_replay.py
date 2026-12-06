"""
Transcript Simulator — replays saved transcripts as a real-time stream.

Takes a transcript JSON file and yields TranscriptChunk objects one at a time
with configurable delay between chunks, simulating a live earnings call.
"""
from __future__ import annotations

import asyncio
import json
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncIterator, Iterator, List, Optional

from src.models.schemas import TranscriptChunk

_QA_SECTIONS = {"qa"}


def _stream_id_from_path(filepath: str | Path) -> str:
    return Path(filepath).stem.upper()


def _build_chunks(raw: List[dict], stream_id: str) -> List[TranscriptChunk]:
    base_time = datetime(2025, 1, 30, 21, 0, 0, tzinfo=timezone.utc)
    elapsed = 0.0
    chunks: List[TranscriptChunk] = []

    for index, turn in enumerate(raw):
        elapsed += random.uniform(5, 15)
        timestamp = base_time + timedelta(seconds=elapsed)

        chunk = TranscriptChunk(
            stream_id=stream_id,
            chunk_index=index,
            timestamp=timestamp,
            speaker_name=turn["speaker_name"],
            speaker_role=turn.get("speaker_role"),
            text=turn["text"],
            is_qa_section=turn.get("section", "") in _QA_SECTIONS,
        )
        chunks.append(chunk)

    return chunks


def load_transcript(
    filepath: str | Path,
    stream_id: Optional[str] = None,
) -> List[TranscriptChunk]:
    """Load all chunks from a transcript JSON file and return them as a list."""
    filepath = Path(filepath)
    if stream_id is None:
        stream_id = _stream_id_from_path(filepath)

    with filepath.open("r", encoding="utf-8") as f:
        raw = json.load(f)

    return _build_chunks(raw, stream_id)


def replay_transcript_sync(
    filepath: str | Path,
    stream_id: Optional[str] = None,
    delay_seconds: float = 0,
) -> Iterator[TranscriptChunk]:
    """Sync generator that yields TranscriptChunks with optional sleep between each."""
    chunks = load_transcript(filepath, stream_id)
    for chunk in chunks:
        if delay_seconds > 0:
            time.sleep(delay_seconds)
        yield chunk


async def replay_transcript(
    filepath: str | Path,
    stream_id: Optional[str] = None,
    delay_seconds: float = 2.0,
) -> AsyncIterator[TranscriptChunk]:
    """Async generator that yields TranscriptChunks with a real async delay between each."""
    chunks = load_transcript(filepath, stream_id)
    for chunk in chunks:
        if delay_seconds > 0:
            await asyncio.sleep(delay_seconds)
        yield chunk


if __name__ == "__main__":
    import sys

    filepath = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "data/sample_transcripts/apple_q1_2025_simulated.json"
    )

    print(f"Loading transcript from: {filepath}\n")
    chunks = load_transcript(filepath)
    print(f"Total chunks loaded: {len(chunks)}\n")
    print("First 5 chunks:")
    for chunk in chunks[:5]:
        print(
            f"  [{chunk.chunk_index}] {chunk.timestamp.isoformat()} | "
            f"{chunk.speaker_name} ({chunk.speaker_role}) | "
            f"qa={chunk.is_qa_section} | "
            f"{chunk.text[:80]}..."
        )
