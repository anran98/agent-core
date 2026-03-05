"""Retry logic for transient failures."""

import asyncio
from dataclasses import dataclass
from typing import Any, Callable, Coroutine, Sequence


@dataclass
class RetryConfig:
    max_retries: int = 3
    base_delay: float = 0.1
    max_delay: float = 5.0
    exponential_base: float = 2.0


async def retry_async(
    fn: Callable[..., Coroutine],
    config: RetryConfig | None = None,
    retry_on: tuple[type[Exception], ...] = (Exception,),
    args: tuple = (),
    kwargs: dict[str, Any] | None = None,
) -> Any:
    """Retry an async function with exponential backoff."""
    if config is None:
        config = RetryConfig()
    if kwargs is None:
        kwargs = {}

    last_exc: Exception | None = None

    for attempt in range(config.max_retries):
        try:
            return await fn(*args, **kwargs)
        except retry_on as e:
            last_exc = e
            if attempt + 1 >= config.max_retries:
                raise
            delay = min(
                config.base_delay * (config.exponential_base ** attempt),
                config.max_delay,
            )
            await asyncio.sleep(delay)

    raise last_exc  # pragma: no cover
