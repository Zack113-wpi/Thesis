"""Request matcher (LLM, cheap tier). Q23, decided 2026-12-16: option (c).

When a novice's check query matches no name or alias exactly, the request handler gives this agent
the request and the `request_matcher_candidates` checks with the highest embedding similarity, from
every stage. The agent sees each candidate's ID, name and aliases, never a result. Q43 (decided
2026-12-17): it also sees the lesson's closing outcomes, with their text, since they have no names;
the novice gets an outcome only at the close. It returns the IDs of the candidates and outcomes that
give what the novice asked for, most likely first, or none.

Code checks that every ID is one of the candidates or outcomes and that none repeats (one retry).
The handler turns the IDs into the reply (result, menu, "not available at this point" or "not
recorded"). If the call fails twice, the handler falls back to the embedding threshold.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from core.llm import LLMClient
from tutor.lesson import RequestableCheck

AGENT = "tutor.request_matcher"


class RequestMatchOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_ids: list[str]
    reason: str


NO_OUTCOMES = "(none)"


def candidate_line(check: RequestableCheck) -> str:
    aliases = f" (also asked for as: {'; '.join(check.aliases)})" if check.aliases else ""
    return f"- {check.check_id}: {check.name}{aliases}"


def outcome_line(record_id: str, text: str) -> str:
    return f"- {record_id}: {text}"


class RequestMatcher:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    def choose(self, query: str, message: str, candidates: list[RequestableCheck],
               context: dict | None = None, outcomes: dict[str, str] | None = None) -> list[str] | None:
        """The IDs of the candidates and outcomes (record ID → text) the request asks for, most likely
        first ([] for none), or None if the call failed twice."""
        outcomes = outcomes or {}
        ids = [c.check_id for c in candidates] + list(outcomes)

        def check(v: RequestMatchOutput) -> list[str]:
            problems = []
            unknown = [i for i in v.check_ids if i not in ids]
            if unknown:
                problems.append(f"check_ids {unknown} are not candidates or outcomes; use only {ids}, "
                                "or an empty list")
            if len(set(v.check_ids)) != len(v.check_ids):
                problems.append("check_ids repeats an ID")
            return problems

        result = self.llm.call(AGENT, RequestMatchOutput,
                               {"request": query, "message": message or query,
                                "candidates": "\n".join(candidate_line(c) for c in candidates),
                                "outcomes": "\n".join(outcome_line(r, t) for r, t in outcomes.items())
                                or NO_OUTCOMES},
                               context={**(context or {}), "candidates": ids}, check=check)
        return None if result.value is None else list(result.value.check_ids)
