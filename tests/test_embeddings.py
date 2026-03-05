"""Tests for embedding service."""

import pytest

from agent_core.memory.embeddings import EmbeddingService


@pytest.mark.asyncio
async def test_fake_embed_returns_vector():
    svc = EmbeddingService(provider="fake")
    vec = await svc.embed("hello world")
    assert isinstance(vec, list)
    assert len(vec) == 128
    assert all(isinstance(v, float) for v in vec)


@pytest.mark.asyncio
async def test_fake_embed_deterministic():
    svc = EmbeddingService(provider="fake")
    v1 = await svc.embed("test input")
    v2 = await svc.embed("test input")
    assert v1 == v2


@pytest.mark.asyncio
async def test_fake_embed_different_inputs():
    svc = EmbeddingService(provider="fake")
    v1 = await svc.embed("hello")
    v2 = await svc.embed("world")
    assert v1 != v2


@pytest.mark.asyncio
async def test_fake_embed_batch():
    svc = EmbeddingService(provider="fake")
    vecs = await svc.embed_batch(["hello", "world", "test"])
    assert len(vecs) == 3
    assert all(len(v) == 128 for v in vecs)
    # Each should be different
    assert vecs[0] != vecs[1]
    assert vecs[1] != vecs[2]


@pytest.mark.asyncio
async def test_fake_embed_values_in_range():
    svc = EmbeddingService(provider="fake")
    vec = await svc.embed("range test")
    assert all(-1.0 <= v <= 1.0 for v in vec)


@pytest.mark.asyncio
async def test_unknown_provider_raises():
    svc = EmbeddingService(provider="unknown")
    with pytest.raises(ValueError, match="Unknown embedding provider"):
        await svc.embed("test")
