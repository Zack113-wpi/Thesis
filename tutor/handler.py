"""Request handler (code): match a novice's check query to the lesson's requestable checks.

Spec: "Match check_query to the stage's requestable checks (and earlier stages' checks): exact
name or alias first, then embedding similarity above a threshold. One match returns result_text
with its source tag. Several close matches return a short menu to pick from. No match returns
'Not recorded in this case' and is logged to unmatched_requests."

Order of matching, for the current stage index k:
1. exact name or alias among the checks of stages 0..k;
2. exact name or alias among the checks of later stages → `not_available` (Q12);
3. with `request_matcher: llm` (Q23, decided 2026-12-16): the request matcher (tutor.request_matcher,
   cheap tier) picks from the `request_matcher_candidates` checks with the highest embedding
   similarity, from every stage, and from the lesson's closing outcomes (Q43, decided 2026-12-17).
   Its first pick gives the reply: a result, or `not_available` for a later stage's check or for an
   outcome, which only the close shows; two or more checks available now give a menu of those; no
   pick gives `not_recorded`. If the call fails twice, steps 4-5 decide;
4. embedding similarity among the checks of stages 0..k;
5. embedding similarity among the checks of later stages → `not_available` (Q12);
6. otherwise `not_recorded`.

Outcomes have no names, so only the request matcher matches them (step 3): with
`request_matcher: embedding`, or when the matcher fails twice, a request for an outcome is
`not_recorded`, as before Q43.

Exact means equal after normalizing: lower case, punctuation removed, hyphens and runs of spaces
read as one space. A check's similarity to a query is the best similarity over its name and
aliases. In steps 4-5 a check matches when that is at least `request_match_threshold`; when several checks
are within `menu_margin` of the best, the reply is a menu. A menu has at most `menu_max_items` names.

The handler only matches. Whether and when a result is released is the policy's decision
(Q11: a result asked for before the first commit is held until the novice commits).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from core.embeddings import Embedder
from tutor.config import TutorConfig
from tutor.lesson import Lesson, RequestableCheck
from tutor.request_matcher import RequestMatcher
from tutor.schema import ReplyKind


def normalize_query(text: str) -> str:
    text = re.sub(r"[\-‐‑‒–—_/]", " ", text.lower())
    text = re.sub(r"[^\w\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class HandlerReply:
    kind: ReplyKind
    # result / not_available: one; menu: two or more; not_recorded: none. For not_available it may be
    # a closing outcome's record ID (Q43).
    check_ids: tuple[str, ...]
    scores: tuple[float, ...]  # similarity per check ID (1.0 for an exact match)
    matched_by: str  # exact | llm | embedding | none
    best_check_id: str  # for not_recorded: the closest check below the threshold, or "none"
    best_score: float
    partial: bool = False  # U1: a result that gives only part of what was asked (request matcher)


@dataclass(frozen=True)
class _Entry:
    check: RequestableCheck
    stage_index: int


class RequestHandler:
    def __init__(self, lesson: Lesson, cfg: TutorConfig, embedder: Embedder | None = None,
                 matcher: RequestMatcher | None = None, outcomes: dict[str, str] | None = None):
        """`outcomes`: the lesson's closing outcomes, record ID → text (Q43), for the request matcher."""
        self.lesson = lesson
        self.cfg = cfg
        self.embedder = embedder
        self.matcher = matcher if cfg.request_matcher == "llm" else None
        self.entries = [_Entry(c, i) for i, s in enumerate(lesson.stages) for c in s.requestable_checks]
        self.by_id = {e.check.check_id: e for e in self.entries}
        self.outcomes = {rid: t for rid, t in (outcomes or {}).items() if rid in lesson.closing.outcome_ids}
        self._texts: list[tuple[str, str]] = [(e.check.check_id, t) for e in self.entries
                                               for t in (e.check.name, *e.check.aliases)]
        self._texts += list(self.outcomes.items())
        self._vectors: np.ndarray | None = None

    # -- public ------------------------------------------------------------------

    def check(self, check_id: str) -> RequestableCheck:
        return self.by_id[check_id].check

    def stage_of(self, check_id: str) -> int:
        return self.by_id[check_id].stage_index

    def is_outcome(self, item_id: str) -> bool:
        return item_id in self.outcomes

    def available(self, stage_index: int) -> list[RequestableCheck]:
        """Checks the novice can get in stage `stage_index`: its own and earlier stages' (Q12)."""
        return [e.check for e in self.entries if e.stage_index <= stage_index]

    def match(self, query: str, stage_index: int, message: str = "", context: dict | None = None) -> HandlerReply:
        """`message` is the novice's whole message (for the request matcher); `context` goes to its
        llm_calls row."""
        now = [e for e in self.entries if e.stage_index <= stage_index]
        later = [e for e in self.entries if e.stage_index > stage_index]
        q = normalize_query(query)

        exact = self._exact(q, now)
        if exact:
            if len(exact) == 1:
                return HandlerReply(ReplyKind.result, (exact[0],), (1.0,), "exact", exact[0], 1.0)
            ids = tuple(exact[: self.cfg.menu_max_items])
            return HandlerReply(ReplyKind.menu, ids, tuple(1.0 for _ in ids), "exact", ids[0], 1.0)
        exact_later = self._exact(q, later)
        if exact_later:
            return HandlerReply(ReplyKind.not_available, (exact_later[0],), (1.0,), "exact", exact_later[0], 1.0)

        if self.embedder is None:
            return HandlerReply(ReplyKind.not_recorded, (), (), "none", "none", 0.0)
        scores = self._scores(query)
        ranked_now = self._ranked(scores, now)
        if self.matcher is not None:
            hit = self._llm_reply(query, message, scores, stage_index, ranked_now, context)
            if hit:
                return hit
        hit = self._embedding_reply(ranked_now, ReplyKind.result)
        if hit:
            return hit
        hit = self._embedding_reply(self._ranked(scores, later), ReplyKind.not_available)
        if hit:
            return hit
        best_id, best = ranked_now[0] if ranked_now else ("none", 0.0)
        return HandlerReply(ReplyKind.not_recorded, (), (), "none", best_id, best)

    # -- matching ------------------------------------------------------------------

    def _exact(self, q: str, entries: list[_Entry]) -> list[str]:
        return [e.check.check_id for e in entries
                if q in {normalize_query(t) for t in (e.check.name, *e.check.aliases)}]

    def _scores(self, query: str) -> dict[str, float]:
        if self._vectors is None:
            self._vectors = self.embedder.embed([t for _, t in self._texts], context={"agent": "tutor.handler"})
        q = self.embedder.embed([query], context={"agent": "tutor.handler"})[0]
        sims = self._vectors @ q
        best: dict[str, float] = {}
        for (check_id, _), s in zip(self._texts, sims):
            best[check_id] = max(best.get(check_id, -1.0), float(s))
        return best

    @staticmethod
    def _ranked(scores: dict[str, float], entries: list[_Entry]) -> list[tuple[str, float]]:
        ranked = [(e.check.check_id, scores[e.check.check_id]) for e in entries]
        return sorted(ranked, key=lambda kv: -kv[1])

    def _llm_reply(self, query: str, message: str, scores: dict[str, float], stage_index: int,
                   ranked_now: list[tuple[str, float]], context: dict | None) -> HandlerReply | None:
        top = self._ranked(scores, self.entries)[: self.cfg.request_matcher_candidates]
        choice = self.matcher.choose(query, message, [self.check(cid) for cid, _ in top], context,
                                     outcomes=self.outcomes)
        if choice is None:  # failed twice: the embedding rule decides
            return None
        chosen = choice.check_ids
        if not chosen:
            best_id, best = ranked_now[0] if ranked_now else ("none", 0.0)
            return HandlerReply(ReplyKind.not_recorded, (), (), "llm", best_id, best)
        now = [cid for cid in chosen if not self.is_outcome(cid) and self.stage_of(cid) <= stage_index]
        if len(now) >= 2:
            ids = tuple(now[: self.cfg.menu_max_items])
            return HandlerReply(ReplyKind.menu, ids, tuple(round(scores[c], 4) for c in ids), "llm", ids[0],
                                scores[ids[0]])
        first = chosen[0]
        available = not self.is_outcome(first) and self.stage_of(first) <= stage_index
        kind = ReplyKind.result if available else ReplyKind.not_available  # Q43: an outcome waits for the close
        return HandlerReply(kind, (first,), (round(scores[first], 4),), "llm", first, scores[first],
                            partial=choice.partial and kind == ReplyKind.result)

    def _embedding_reply(self, ranked: list[tuple[str, float]], kind: ReplyKind) -> HandlerReply | None:
        if not ranked or ranked[0][1] < self.cfg.request_match_threshold:
            return None
        best_id, best = ranked[0]
        close = [(cid, s) for cid, s in ranked
                 if s >= self.cfg.request_match_threshold and s >= best - self.cfg.menu_margin]
        if len(close) == 1 or kind == ReplyKind.not_available:
            return HandlerReply(kind, (best_id,), (round(best, 4),), "embedding", best_id, best)
        close = close[: self.cfg.menu_max_items]
        return HandlerReply(ReplyKind.menu, tuple(c for c, _ in close), tuple(round(s, 4) for _, s in close),
                            "embedding", best_id, best)
