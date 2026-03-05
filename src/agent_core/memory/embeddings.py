"""Pluggable embedding service for semantic memory search."""

import hashlib
import struct
from typing import Any


class EmbeddingService:
    """Generate embeddings via pluggable providers."""

    def __init__(self, provider: str = "voyage", api_key: str = "", model: str = ""):
        self.provider = provider
        self.api_key = api_key
        self.model = model

    async def embed(self, text: str) -> list[float]:
        if self.provider == "fake":
            return self._fake_embed(text)
        elif self.provider == "voyage":
            return await self._voyage_embed(text)
        elif self.provider == "openai":
            return await self._openai_embed(text)
        else:
            raise ValueError(f"Unknown embedding provider: {self.provider}")

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if self.provider == "fake":
            return [self._fake_embed(t) for t in texts]
        elif self.provider == "voyage":
            return await self._voyage_embed_batch(texts)
        elif self.provider == "openai":
            return await self._openai_embed_batch(texts)
        else:
            raise ValueError(f"Unknown embedding provider: {self.provider}")

    def _fake_embed(self, text: str, dim: int = 128) -> list[float]:
        """Deterministic fake embeddings for testing."""
        h = hashlib.sha256(text.encode()).digest()
        # Unpack bytes into floats in [-1, 1] range
        values = []
        for i in range(dim):
            byte_val = h[i % len(h)]
            values.append((byte_val / 127.5) - 1.0)
        return values

    async def _voyage_embed(self, text: str) -> list[float]:
        import voyageai

        client = voyageai.AsyncClient(api_key=self.api_key)
        result = await client.embed([text], model=self.model or "voyage-3-lite")
        return result.embeddings[0]

    async def _voyage_embed_batch(self, texts: list[str]) -> list[list[float]]:
        import voyageai

        client = voyageai.AsyncClient(api_key=self.api_key)
        result = await client.embed(texts, model=self.model or "voyage-3-lite")
        return result.embeddings

    async def _openai_embed(self, text: str) -> list[float]:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.api_key)
        result = await client.embeddings.create(
            input=[text], model=self.model or "text-embedding-3-small"
        )
        return result.data[0].embedding

    async def _openai_embed_batch(self, texts: list[str]) -> list[list[float]]:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.api_key)
        result = await client.embeddings.create(
            input=texts, model=self.model or "text-embedding-3-small"
        )
        return [d.embedding for d in result.data]
