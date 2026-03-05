"""Enhanced health check with dependency status."""

from dataclasses import dataclass


@dataclass
class HealthStatus:
    status: str  # "ok", "degraded", "down"
    version: str
    postgres: bool
    redis: bool
    langfuse: bool = False

    @property
    def is_healthy(self) -> bool:
        return self.status == "ok"


async def check_health(pool=None, redis=None, langfuse=None) -> HealthStatus:
    """Check all service dependencies."""
    pg_ok = False
    redis_ok = False
    langfuse_ok = False

    # Check Postgres
    if pool:
        try:
            async with pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            pg_ok = True
        except Exception:
            pass

    # Check Redis
    if redis:
        try:
            await redis.ping()
            redis_ok = True
        except Exception:
            pass

    # Check Langfuse
    if langfuse:
        try:
            langfuse_ok = langfuse.auth_check()
        except Exception:
            pass

    # Determine overall status
    if not pg_ok:
        status = "down"
    elif not redis_ok:
        status = "degraded"
    else:
        status = "ok"

    return HealthStatus(
        status=status,
        version="1.0.0",
        postgres=pg_ok,
        redis=redis_ok,
        langfuse=langfuse_ok,
    )
