from dataclasses import dataclass

from app.llm.base import LLMProvider
from app.observability.tracing import LLMCallTrace


@dataclass
class AgentResult:
    name: str
    output: str
    llm_trace: dict | None = None
    cache_hit: bool = False
    cache_miss: bool = False


class BaseAgent:
    name = "base"

    def __init__(self, llm: LLMProvider):
        self.llm = llm

    def run(self, context: dict) -> AgentResult:
        prompt = f"{self.name}: {context}"
        return AgentResult(name=self.name, output=self.llm.complete(prompt))
