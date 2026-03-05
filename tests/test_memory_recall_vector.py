"""Tests for memory recall with vector search (mocked)."""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from agent_core.memory.embeddings import EmbeddingService
from agent_core.memory.store import MemoryStore


def _make_memory_row(id, content, embedding, scope="user", owner_id="user-1"):
    return {
        "id": id,
        "scope": scope,
        "owner_id": owner_id,
        "content": content,
        "category": "fact",
        "embedding": json.dumps(embedding),
        "source": "agent",
        "process_id": None,
        "active": True,
        "last_accessed": None,
        "access_count": 0,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }


@pytest.mark.asyncio
async def test_recall_uses_vector_when_embed_fn():
    """recall() uses vector path when embed_fn is provided."""
    fake_embed = EmbeddingService(provider="fake")

    # Create two memories with different embeddings
    emb_hello = fake_embed._fake_embed("hello world")
    emb_unrelated = fake_embed._fake_embed("completely different topic xyz")

    rows = [
        _make_memory_row("m1", "hello world info", emb_hello),
        _make_memory_row("m2", "unrelated stuff", emb_unrelated),
    ]

    mock_conn = AsyncMock()
    mock_conn.fetch.return_value = rows
    mock_conn.execute.return_value = None

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)

    store = MemoryStore(embed_fn=fake_embed.embed)

    import agent_core.memory.store as store_mod
    original_get_conn = store_mod.get_conn

    store_mod.get_conn = lambda: mock_ctx
    try:
        results = await store.recall("hello world", user_id="user-1")
    finally:
        store_mod.get_conn = original_get_conn

    # "hello world" should be most similar to emb_hello
    assert len(results) >= 1
    assert results[0].id == "m1"
    assert results[0].similarity > 0


@pytest.mark.asyncio
async def test_recall_falls_back_to_keyword_without_embed():
    """recall() uses keyword path when no embed_fn."""
    rows = [
        {
            "id": "m1",
            "scope": "user",
            "owner_id": "user-1",
            "content": "hello keyword match",
            "category": "fact",
            "source": "agent",
            "process_id": None,
            "active": True,
            "last_accessed": None,
            "access_count": 0,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }
    ]

    mock_conn = AsyncMock()
    mock_conn.fetch.return_value = rows
    mock_conn.execute.return_value = None

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)

    store = MemoryStore()  # no embed_fn

    import agent_core.memory.store as store_mod
    original_get_conn = store_mod.get_conn

    store_mod.get_conn = lambda: mock_ctx
    try:
        results = await store.recall("hello", user_id="user-1")
    finally:
        store_mod.get_conn = original_get_conn

    assert len(results) == 1
    assert results[0].content == "hello keyword match"


def test_cosine_similarity():
    assert MemoryStore._cosine_similarity([1, 0], [1, 0]) == pytest.approx(1.0)
    assert MemoryStore._cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)
    assert MemoryStore._cosine_similarity([1, 0], [-1, 0]) == pytest.approx(-1.0)
    assert MemoryStore._cosine_similarity([0, 0], [1, 0]) == 0.0


@pytest.mark.asyncio
async def test_recall_with_cache():
    """recall() uses cache when available."""
    from agent_core.memory.models import Memory

    cached_memories = [
        Memory(id="cached-1", content="from cache", scope="user", owner_id="u1", source="agent")
    ]

    mock_cache = MagicMock()
    mock_cache.cache_key.return_value = "test-cache-key"
    mock_cache.get = AsyncMock(return_value=cached_memories)
    mock_cache.set = AsyncMock()

    store = MemoryStore(cache=mock_cache)
    results = await store.recall("anything", user_id="u1")

    assert len(results) == 1
    assert results[0].id == "cached-1"
    mock_cache.get.assert_called_once_with("test-cache-key")
