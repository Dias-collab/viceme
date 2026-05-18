from contextlib import contextmanager
from time import perf_counter

from pydantic import BaseModel


@contextmanager
def trace_span(name: str):
    started = perf_counter()
    yield
    elapsed_ms = round((perf_counter() - started) * 1000, 2)
    print({"span": name, "elapsed_ms": elapsed_ms})


class LLMCallTrace(BaseModel):
    llm_used: bool = False
    provider: str | None = None
    model: str | None = None
    latency_ms: float = 0.0
    prompt_preview: str = ""
    response_preview: str = ""
    success: bool = True
    error: str | None = None
    tokens_estimated: int = 0
    fallback_used: bool = False
