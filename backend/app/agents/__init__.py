"""Agents (FULL_SPEC section 2). Each agent's `run()` returns an `AgentResult`; LLM calls go through `llm.router`,
which logs every call to `agent_runs`. Agents propose; the deterministic engine decides."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AgentResult:
    """data: the validated output, or the fallback's (None if the caller has no fallback).
    source: provider name ('groq', ...), 'mock' (fixture), or 'template' (deterministic fallback).
    rationale: short learner-facing reason, when the output carries one."""
    data: Any
    source: str
    rationale: str = ""

    @property
    def from_llm(self) -> bool:
        return self.source not in ("mock", "template")
