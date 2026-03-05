import threading

from langfuse import Langfuse

from agent_core.config import settings

_langfuse: Langfuse | None = None
_lock = threading.Lock()


def get_langfuse() -> Langfuse:
    global _langfuse
    if _langfuse is None:
        with _lock:
            if _langfuse is None:
                _langfuse = Langfuse(
                    public_key=settings.langfuse_public_key,
                    secret_key=settings.langfuse_secret_key,
                    host=settings.langfuse_host,
                )
    return _langfuse


def shutdown_langfuse():
    global _langfuse
    if _langfuse:
        _langfuse.flush()
        _langfuse.shutdown()
        _langfuse = None
