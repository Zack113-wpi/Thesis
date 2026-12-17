"""Fading across sessions (Q13, Q39 (a), Q40; T7): the support a coach session starts with.

Code reads the learner's last `fading_window_sessions` finished coach or assessment sessions that
have at least one turning-point outcome (modeling sessions don't count: the novice isn't solving),
and counts their outcomes:

| Tier | When | Support |
| --- | --- | --- |
| supported | more than `fading_majority` of the outcomes are `missed` | start at hint level 1 (given with the first move after the commit), level-1 hints release data |
| independent | more than `fading_majority` are `reached_unprompted` | `probes_before_hint` + 1, open probes, the novice asked to explain their reasoning |
| default | otherwise, and a learner with no such sessions | the config values |

`reached_with_help` counts toward neither. Each session's tier is set from the window afresh, against
the config values: the tiers don't build up from session to session.
"""

from __future__ import annotations

from dataclasses import dataclass

from tutor.config import TutorConfig
from tutor.schema import FadingTier, Mode, Support, TPOutcome
from tutor.store import TutorStore


@dataclass(frozen=True)
class FadingWindow:
    session_ids: list[str]  # oldest first
    outcomes: list[str]

    def count(self, outcome: TPOutcome) -> int:
        return sum(o == outcome.value for o in self.outcomes)


def fading_window(store: TutorStore, learner_id: str, cfg: TutorConfig) -> FadingWindow:
    """The learner's last finished coach or assessment sessions with at least one outcome."""
    picked: list[tuple[str, list[str]]] = []
    for row in reversed(store.learner_sessions(learner_id)):
        if row["mode"] not in (Mode.coach.value, Mode.assessment.value):
            continue
        if not store.load_state(row["session_id"]).ended:
            continue
        outcomes = [o["outcome"] for o in store.tp_outcomes(row["session_id"])]
        if outcomes:
            picked.append((row["session_id"], outcomes))
        if len(picked) == cfg.fading_window_sessions:
            break
    picked.reverse()
    return FadingWindow([sid for sid, _ in picked], [o for _, outs in picked for o in outs])


def support_for(store: TutorStore, learner_id: str, cfg: TutorConfig) -> Support:
    """The support for the learner's next coach session."""
    w = fading_window(store, learner_id, cfg)
    n = len(w.outcomes)
    missed, unprompted = w.count(TPOutcome.missed), w.count(TPOutcome.reached_unprompted)
    if n == 0:
        basis = "no finished sessions with a turning-point outcome yet"
    else:
        basis = (f"last {len(w.session_ids)} session(s) ({', '.join(w.session_ids)}): {n} turning point(s), "
                 f"{missed} missed, {unprompted} reached unprompted, "
                 f"{w.count(TPOutcome.reached_with_help)} reached with help")
    base = {"start_hint_level": 0, "probes_before_hint": cfg.probes_before_hint, "basis": basis}
    if n and missed / n > cfg.fading_majority:
        return Support(**{**base, "start_hint_level": 1}, data_hints=True, tier=FadingTier.supported)
    if n and unprompted / n > cfg.fading_majority:
        return Support(**{**base, "probes_before_hint": cfg.probes_before_hint + 1}, open_probes=True,
                       explain_reasoning=True, tier=FadingTier.independent)
    return Support(**base, tier=FadingTier.default)
