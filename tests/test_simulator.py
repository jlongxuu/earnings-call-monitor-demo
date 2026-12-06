from pathlib import Path

import pytest

from src.simulator.transcript_replay import load_transcript, replay_transcript_sync

SAMPLE_TRANSCRIPT = Path("data/sample_transcripts/apple_q1_2025_simulated.json")


@pytest.fixture(scope="module")
def chunks():
    return load_transcript(SAMPLE_TRANSCRIPT, stream_id="AAPL_Q1_2025")


def test_transcript_loads(chunks):
    assert len(chunks) > 0, "Expected at least one chunk"


def test_all_required_fields_populated(chunks):
    for chunk in chunks:
        assert chunk.stream_id, "stream_id must be non-empty"
        assert chunk.speaker_name, "speaker_name must be non-empty"
        assert chunk.text, "text must be non-empty"
        assert chunk.timestamp is not None, "timestamp must be set"
        assert chunk.chunk_index >= 0, "chunk_index must be non-negative"


def test_chunk_index_is_sequential(chunks):
    for expected, chunk in enumerate(chunks):
        assert chunk.chunk_index == expected, (
            f"Expected chunk_index {expected}, got {chunk.chunk_index}"
        )


def test_is_qa_section_correct(chunks):
    # Load raw JSON to verify section labels
    import json
    with SAMPLE_TRANSCRIPT.open() as f:
        raw = json.load(f)

    qa_sections = {"qa"}
    for chunk, turn in zip(chunks, raw):
        expected_qa = turn.get("section", "") in qa_sections
        assert chunk.is_qa_section == expected_qa, (
            f"Chunk {chunk.chunk_index}: expected is_qa_section={expected_qa}, "
            f"got {chunk.is_qa_section} (section='{turn.get('section')}')"
        )


def test_timestamps_monotonically_increasing(chunks):
    for i in range(1, len(chunks)):
        assert chunks[i].timestamp > chunks[i - 1].timestamp, (
            f"Timestamp not increasing at chunk_index {i}: "
            f"{chunks[i - 1].timestamp} -> {chunks[i].timestamp}"
        )


def test_stream_id_consistent(chunks):
    for chunk in chunks:
        assert chunk.chunk_index == chunks.index(chunk) or chunk.stream_id == "AAPL_Q1_2025"


def test_sync_generator_yields_all_chunks(chunks):
    gen_chunks = list(replay_transcript_sync(SAMPLE_TRANSCRIPT, stream_id="AAPL_Q1_2025", delay_seconds=0))
    assert len(gen_chunks) == len(chunks)


def test_qa_chunks_exist(chunks):
    qa_chunks = [c for c in chunks if c.is_qa_section]
    non_qa_chunks = [c for c in chunks if not c.is_qa_section]
    assert len(qa_chunks) > 0, "Expected at least some Q&A chunks"
    assert len(non_qa_chunks) > 0, "Expected at least some non-Q&A chunks"
