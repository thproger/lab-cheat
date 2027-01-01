from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Any, Iterator

logger = logging.getLogger(__name__)

_DISABLED_LOGGED = False


def is_langfuse_enabled() -> bool:
    """Returns True when Langfuse credentials are configured in the environment."""
    return bool(
        os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
        and os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    )


def get_langfuse_client() -> Any | None:
    """Returns the Langfuse client if configured, otherwise None."""
    global _DISABLED_LOGGED
    if not is_langfuse_enabled():
        if not _DISABLED_LOGGED:
            logger.info("Langfuse credentials not set; tracing is disabled.")
            _DISABLED_LOGGED = True
        return None

    # Langfuse v5 accepts LANGFUSE_BASE_URL or LANGFUSE_HOST; mirror if only HOST is set.
    if os.getenv("LANGFUSE_HOST") and not os.getenv("LANGFUSE_BASE_URL"):
        os.environ["LANGFUSE_BASE_URL"] = os.environ["LANGFUSE_HOST"]

    try:
        from langfuse import get_client

        return get_client()
    except Exception as exc:
        logger.warning("Failed to initialize Langfuse client: %s", exc)
        return None


def create_langgraph_callback() -> Any | None:
    """Creates a Langfuse CallbackHandler for LangGraph/LangChain when enabled."""
    if not is_langfuse_enabled():
        return None
    if os.getenv("LANGFUSE_HOST") and not os.getenv("LANGFUSE_BASE_URL"):
        os.environ["LANGFUSE_BASE_URL"] = os.environ["LANGFUSE_HOST"]
    try:
        from langfuse.langchain import CallbackHandler

        return CallbackHandler()
    except Exception as exc:
        logger.warning("Failed to create Langfuse LangGraph CallbackHandler: %s", exc)
        return None


@contextmanager
def trace_context(
    *,
    name: str,
    session_id: str | None = None,
    user_id: str | None = None,
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[Any | None]:
    """Starts a root Langfuse observation and propagates trace attributes if enabled."""
    client = get_langfuse_client()
    if client is None:
        yield None
        return

    from langfuse import propagate_attributes

    safe_meta = {k: str(v) for k, v in (metadata or {}).items() if v is not None}
    with client.start_as_current_observation(as_type="span", name=name) as span:
        with propagate_attributes(
            session_id=session_id,
            user_id=user_id,
            tags=tags or [],
            metadata=safe_meta or None,
            trace_name=name,
        ):
            yield span


@contextmanager
def observe_generation(
    *,
    name: str,
    model: str,
    input_data: Any = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[Any | None]:
    """Records an LLM generation span in Langfuse v5 when enabled."""
    client = get_langfuse_client()
    if client is None:
        yield None
        return

    with client.start_as_current_observation(
        as_type="generation",
        name=name,
        model=model,
        input=input_data,
        metadata=metadata,
    ) as gen:
        yield gen


def record_generation_result(gen: Any | None, *, output: Any = None, usage: dict[str, int] | None = None, model: str | None = None) -> None:
    """Safely updates a Langfuse generation observation with output and token usage."""
    if gen is None:
        return
    try:
        kwargs: dict[str, Any] = {}
        if output is not None:
            kwargs["output"] = output
        if usage:
            kwargs["usage_details"] = usage
        if model:
            kwargs["model"] = model
        if kwargs:
            gen.update(**kwargs)
    except Exception as exc:
        logger.debug("Failed to update Langfuse generation: %s", exc)


def flush_langfuse() -> None:
    """Flushes buffered Langfuse events before process exit."""
    client = get_langfuse_client()
    if client is None:
        return
    try:
        client.flush()
    except Exception as exc:
        logger.debug("Failed to flush Langfuse client: %s", exc)
