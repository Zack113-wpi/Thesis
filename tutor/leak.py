"""Leak checker (code, plus an optional cheap-LLM judge).

PLAN §6: runs before each stage's reveal on every responder draft and every classifier text field.
In modeling mode the walkthrough shows held-back records step by step (Q14); a record already shown
stops being a target.

- The text is split into sentences. Each sentence is compared with
  - the lesson's key terms (as `lesson.key_terms_in`: whole words or phrases, ignoring case, hyphens
    and spaces alike, plural "s" or "es" allowed), and
  - by embedding similarity, the held-back records of every stage not yet revealed, each whole and
    sentence by sentence. A turning point also contributes its frame before, frame after and
    behaviour change.
- A match is a hit at `leak_threshold` or above. Once every held-back record is revealed (after the
  last reveal, or the last walkthrough step), nothing is checked: there is nothing left to leak, and
  key terms no longer count either.
- A hit doesn't count (it is "exempt") if it is already in what the novice said or was shown: a key
  term that appears in an allowed text, or a sentence at least `leak_threshold` similar to an allowed
  sentence. Allowed texts are the session's messages (novice and tutor), the released items and
  check results, the current hint text and, for a responder draft, the gate context itself (which by
  construction holds only what the novice may see). Without this the tutor could never repeat the
  novice's own hypothesis back to them.

What happens on a block is up to the caller: the responder regenerates once with `report.note()` and
then falls back to a template; the classifier stores the novice's exact words.

Without an embedder only key terms are checked.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field

import numpy as np
from pydantic import BaseModel, ConfigDict

from core.embeddings import Embedder, normalize
from core.llm import LLMClient
from tutor.gate import LessonData

JUDGE_AGENT = "tutor.leak_judge"
_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


def sentences(text: str) -> list[str]:
    out = []
    for part in _SPLIT.split(text):
        s = _BULLET.sub("", part).strip()
        if s and re.search(r"\w", s):
            out.append(s)
    return out


def _term_pattern(term: str) -> re.Pattern:
    """As `lesson.key_terms_in`: whole words, ignoring case, hyphens and spaces alike ("minimum flow"
    also matches "Minimum-flow"), with an optional plural "s" or "es"."""
    words = [re.escape(w) for w in re.split(r"[\s-]+", term.strip()) if w]
    return re.compile(r"(?<!\w)" + r"[\s-]+".join(words) + r"(?:e?s)?(?!\w)", re.IGNORECASE)


@dataclass(frozen=True)
class Target:
    record_id: str
    stage_id: str
    text: str


@dataclass(frozen=True)
class Hit:
    kind: str        # key_term | held_back | judge
    sentence: str
    target: str      # the key term, or the held-back record ID
    score: float
    exempt_by: str = ""  # for an exempt hit: the allowed text that covers it

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class LeakReport:
    text: str
    hits: list[Hit] = field(default_factory=list)
    exempt: list[Hit] = field(default_factory=list)
    judge: dict | None = None

    @property
    def blocked(self) -> bool:
        return bool(self.hits)

    def note(self) -> str:
        """What leaked, for the regeneration request. Quotes only the draft's own sentences and the key
        terms it used, never the held-back text."""
        lines = [("Your previous draft was blocked because it reveals content the novice has not raised or "
                  "been shown. Write the reply again without it.")]
        for s in dict.fromkeys(h.sentence for h in self.hits):
            lines.append(f'- Blocked sentence: "{s}"')
        terms = sorted({h.target for h in self.hits if h.kind == "key_term"}, key=str.lower)
        if terms:
            lines.append("- Do not use these words: " + ", ".join(terms) + ".")
        if any(h.kind in ("held_back", "judge") for h in self.hits):
            lines.append("- Do not name causes, cues or findings that are not in your context.")
        return "\n".join(lines)


class JudgeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reveals: bool
    explanation: str


class LeakChecker:
    def __init__(self, data: LessonData, embedder: Embedder | None, threshold: float,
                 judge_llm: LLMClient | None = None):
        self.data = data
        self.embedder = embedder
        self.threshold = threshold
        self.judge_llm = judge_llm
        self.terms = [(t, _term_pattern(t)) for t in data.lesson.key_terms]
        self.targets: list[Target] = []
        for stage in data.lesson.stages:
            for rid in stage.held_back_record_ids:
                r = data.records[rid]
                texts = [r.content]
                if r.item_type.value == "turning_point":
                    texts += [r.frame_before, r.frame_after, r.behavior_change]
                texts = [t for t in texts if t not in ("none", "unknown", "n/a")]
                # each text whole and sentence by sentence, so one copied sentence of a longer record counts
                parts = list(dict.fromkeys([*texts, *(x for t in texts for x in sentences(t))]))
                self.targets += [Target(rid, stage.stage_id, t) for t in parts]
        self._target_vectors: np.ndarray | None = None

    # -- checks ------------------------------------------------------------------

    def check(self, text: str, revealed_stages: Iterable[str], allowed: list[str],
              released: Iterable[str] = ()) -> LeakReport:
        return self.check_many([text], revealed_stages, allowed, released)[0]

    def check_many(self, texts: list[str], revealed_stages: Iterable[str], allowed: list[str],
                   released: Iterable[str] = ()) -> list[LeakReport]:
        """`revealed_stages`: stages whose held-back records are all shown (coach and assessment reveals).
        `released`: record IDs shown one by one (modeling mode's steps, Q14); they stop being targets too."""
        revealed = set(revealed_stages)
        shown = set(released)
        reports = [LeakReport(t) for t in texts]
        active = [i for i, t in enumerate(self.targets) if t.stage_id not in revealed and t.record_id not in shown]
        if not active:  # everything is revealed: nothing left to leak, key terms included (T5)
            return reports
        allowed_joined = "\n".join(allowed)
        for report in reports:
            for s in sentences(report.text):
                for term, pattern in self.terms:
                    if pattern.search(s):
                        hit = Hit("key_term", s, term, 1.0)
                        m = pattern.search(allowed_joined)
                        if m:
                            report.exempt.append(_exempt(hit, _line_around(allowed_joined, m.start())))
                        else:
                            report.hits.append(hit)
        if self.embedder is None:
            return reports

        draft_sents = [sentences(r.text) for r in reports]
        flat = [s for ss in draft_sents for s in ss]
        if not flat:
            return reports
        allowed_sents = list(dict.fromkeys(s for a in allowed for s in sentences(a)))
        vectors = normalize(self.embedder.embed(flat + allowed_sents, context={"agent": "tutor.leak_checker"}))
        draft_v, allowed_v = vectors[: len(flat)], vectors[len(flat):]
        target_v = self._targets_matrix()[active]
        sims = draft_v @ target_v.T
        allowed_sims = draft_v @ allowed_v.T if len(allowed_sents) else np.zeros((len(flat), 0))

        k = 0
        for report, ss in zip(reports, draft_sents):
            for s in ss:
                over: dict[str, float] = {}  # every held-back record the sentence is close to, best score
                for i in np.nonzero(sims[k] >= self.threshold)[0]:
                    rid = self.targets[active[i]].record_id
                    over[rid] = max(over.get(rid, 0.0), float(sims[k, i]))
                if over:
                    j = int(np.argmax(allowed_sims[k])) if allowed_sims.shape[1] else -1
                    covered = j >= 0 and allowed_sims[k, j] >= self.threshold
                    for rid, score in sorted(over.items(), key=lambda kv: -kv[1]):
                        hit = Hit("held_back", s, rid, round(score, 4))
                        if covered:
                            report.exempt.append(_exempt(hit, allowed_sents[j], float(allowed_sims[k, j])))
                        else:
                            report.hits.append(hit)
                k += 1
        return reports

    def judge(self, report: LeakReport, revealed_stages: Iterable[str], allowed: list[str],
              context: dict | None = None, released: Iterable[str] = ()) -> tuple[LeakReport, list[int]]:
        """Second opinion from a cheap LLM, for a draft the code check passed. An LLM failure leaves the
        report as it is (the code check stands)."""
        if self.judge_llm is None or report.blocked:
            return report, []
        revealed, shown = set(revealed_stages), set(released)
        held = list(dict.fromkeys(t.text for t in self.targets
                                  if t.stage_id not in revealed and t.record_id not in shown))
        if not held:
            return report, []
        result = self.judge_llm.call(
            JUDGE_AGENT, JudgeOutput,
            {"held_back": "\n".join(f"- {h}" for h in held),
             "shown": "\n".join(f"- {a}" for a in allowed) or "- (nothing)",
             "draft": report.text},
            context=context)
        if result.value is not None:
            report.judge = result.value.model_dump()
            if result.value.reveals:
                report.hits.append(Hit("judge", report.text, "llm_judge", 1.0))
        else:
            report.judge = {"error": "; ".join(result.problems)}
        return report, result.call_ids

    # -- helpers -------------------------------------------------------------------

    def _targets_matrix(self) -> np.ndarray:
        if self._target_vectors is None:
            self._target_vectors = normalize(self.embedder.embed([t.text for t in self.targets],
                                                                 context={"agent": "tutor.leak_checker"}))
        return self._target_vectors


def _exempt(hit: Hit, by: str, score: float | None = None) -> Hit:
    by = by if len(by) <= 160 else by[:157] + "..."
    return Hit(hit.kind, hit.sentence, hit.target, round(score, 4) if score is not None else hit.score, by)


def _line_around(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    return text[start: end if end >= 0 else len(text)]
