"""Frame-classifier replay (P3, Q52): send a run's logged classifier calls again, unchanged, to another
tier, and compare the labels with the ones the run used.

    turns = logged_turns("data/db/e2e/<run>/tutor.db")
    replay_turns(turns, llm, run=1)             # llm maps tutor.frame_classifier to the other tier
    rows = compare(turns, replayed(llm_db, run=1))

What the comparison can and can't say. Every replayed call gets exactly the inputs the logged call
got, so the per-turn labels compare like for like. The turning-point outcome is recomputed with the
session's own rule (`learner_merge.counts_as_reframe`, `tp_outcome`) over the logged turns, with the
hint level each turn had in the run. In a real session on the other tier, the labels would change
what the tutor did next, so later inputs would differ. The recomputed outcome is therefore "what
these labels say about the same conversation", not a rerun.

Reads the run DB read-only; the replay's own llm_calls go to a separate DB.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from core.llm import LLMClient
from tutor.classifier import AGENT
from tutor.learner_merge import counts_as_reframe, tp_outcome
from tutor.schema import (
    ChangeType,
    ClassifierOutput,
    MoveType,
    Phase,
    SurvivalResponse,
    TPOutcome,
)

_PHASE = re.compile(r"^Phase: (\w+) \(stage (\S+)\)", re.MULTILINE)


@dataclass
class LoggedTurn:
    """One classified novice turn, as the run logged it."""

    call_id: int            # the first attempt; its messages are what the replay sends
    used_call_id: int       # the attempt whose output the session used
    session_id: str
    lesson_version: int
    stage_id: str
    turn: int
    phase: Phase            # before the turn, as the prompt showed it
    hint_level: int         # in force when the turn was classified
    messages: list[dict]
    output: ClassifierOutput
    model: str
    attempts: int
    latency_ms: int


@dataclass
class ReplayedTurn:
    replay_of: int
    output: ClassifierOutput | None   # None: no valid output after the retry
    model: str
    attempts: int
    first_attempt_ok: bool
    latency_ms: int
    input_tokens: int
    cached_tokens: int
    output_tokens: int


def _connect_ro(db: str | Path) -> sqlite3.Connection:
    path = Path(db)
    if not path.exists():
        raise FileNotFoundError(f"No database at {db}")
    conn = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _hint_levels(conn: sqlite3.Connection) -> dict[str, list[tuple[int, dict]]]:
    out: dict[str, list[tuple[int, dict]]] = {}
    for r in conn.execute("SELECT session_id, turn, new_value FROM learner_state_log WHERE field = 'hint_level' "
                          "ORDER BY log_id"):
        out.setdefault(r["session_id"], []).append((r["turn"], json.loads(r["new_value"]) or {}))
    return out


def level_at(changes: list[tuple[int, dict]], turn: int, stage_id: str) -> int:
    """The hint level the merge of `turn` saw: the last value set before this turn (the policy sets
    levels after the merge, so a change logged at turn t applies from turn t + 1)."""
    level = 0
    for t, levels in changes:
        if t < turn:
            level = levels.get(stage_id, level)
    return level


def logged_turns(db: str | Path, agent: str = AGENT) -> list[LoggedTurn]:
    """The classified turns of every session in a tutor DB, in call order. A turn the classifier failed
    on (the novice was asked to resend) is left out; a resent turn is taken from its last chain."""
    conn = _connect_ro(db)
    versions = {r["session_id"]: r["lesson_version"] for r in conn.execute("SELECT * FROM sessions")}
    hints = _hint_levels(conn)
    chains: list[list[sqlite3.Row]] = []
    for row in conn.execute("SELECT * FROM llm_calls WHERE agent = ? ORDER BY call_id", (agent,)):
        if row["attempt"] == 1 or not chains:
            chains.append([])
        chains[-1].append(row)
    by_turn: dict[tuple[str, int], list[sqlite3.Row]] = {}
    for chain in chains:
        if chain[-1]["status"] == "ok":
            ctx = json.loads(chain[0]["context"])
            by_turn[(ctx["session_id"], ctx["turn"])] = chain   # a later chain for the same turn wins
    turns = []
    for (session_id, turn), chain in sorted(by_turn.items(), key=lambda kv: kv[1][0]["call_id"]):
        first, used = chain[0], chain[-1]
        messages = json.loads(first["messages"])
        m = _PHASE.search(messages[-1]["content"])
        if m is None:
            raise ValueError(f"call {first['call_id']}: no 'Phase: ... (stage ...)' line in the prompt")
        phase, stage_id = Phase(m.group(1)), m.group(2)
        turns.append(LoggedTurn(
            call_id=first["call_id"], used_call_id=used["call_id"], session_id=session_id,
            lesson_version=versions.get(session_id, 0), stage_id=stage_id, turn=turn, phase=phase,
            hint_level=level_at(hints.get(session_id, []), turn, stage_id), messages=messages,
            output=ClassifierOutput.model_validate_json(used["parsed_output"]), model=used["model"],
            attempts=len(chain), latency_ms=sum(r["latency_ms"] for r in chain)))
    conn.close()
    return turns


def prompt_shas(db: str | Path, agent: str = AGENT) -> set[str]:
    conn = _connect_ro(db)
    shas = {r[0] for r in conn.execute("SELECT DISTINCT prompt_sha FROM llm_calls WHERE agent = ?", (agent,))}
    conn.close()
    return shas


# ---------------------------------------------------------------------------
# Replay
# ---------------------------------------------------------------------------


def replay_turns(turns: list[LoggedTurn], llm: LLMClient, run: int = 1, limit: int | None = None,
                 progress=None) -> int:
    """Send each turn's logged messages again through `llm` (whose models config decides the tier).
    Turns already replayed in this run (same `replay_of` and `run` in the replay DB) are skipped, so an
    interrupted replay can be started again. Returns the number of turns sent."""
    done = {(c["replay_of"], c["run"]) for c in (json.loads(r["context"]) for r in llm.call_log.rows(AGENT))
            if "replay_of" in c}
    sent = 0
    for t in turns:
        if (t.call_id, run) in done:
            continue
        if limit is not None and sent >= limit:
            break
        llm.replay(AGENT, ClassifierOutput, t.messages,
                   context={"replay_of": t.call_id, "run": run, "session_id": t.session_id, "turn": t.turn,
                            "stage_id": t.stage_id})
        sent += 1
        if progress:
            progress(sent, t)
    return sent


def replayed(db: str | Path, run: int = 1, agent: str = AGENT) -> dict[int, ReplayedTurn]:
    """The replay's results by the logged call they replayed."""
    conn = _connect_ro(db)
    chains: dict[int, list[sqlite3.Row]] = {}
    for row in conn.execute("SELECT * FROM llm_calls WHERE agent = ? ORDER BY call_id", (agent,)):
        ctx = json.loads(row["context"])
        if ctx.get("run") == run and "replay_of" in ctx:
            chains.setdefault(ctx["replay_of"], []).append(row)
    conn.close()
    out = {}
    for call_id, chain in chains.items():
        last = chain[-1]
        output = ClassifierOutput.model_validate_json(last["parsed_output"]) if last["status"] == "ok" else None
        out[call_id] = ReplayedTurn(
            replay_of=call_id, output=output, model=last["model"], attempts=len(chain),
            first_attempt_ok=chain[0]["status"] == "ok", latency_ms=sum(r["latency_ms"] for r in chain),
            input_tokens=sum(r["input_tokens"] for r in chain), cached_tokens=sum(r["cached_tokens"] for r in chain),
            output_tokens=sum(r["output_tokens"] for r in chain))
    return out


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------


def change_types(output: ClassifierOutput | None) -> list[str]:
    return sorted(c.change_type.value for c in output.changes) if output else []


@dataclass
class TurnRow:
    """One turn's labels from the run (a) and the replay (b)."""

    turn: LoggedTurn
    b: ReplayedTurn | None

    @property
    def a_out(self) -> ClassifierOutput:
        return self.turn.output

    @property
    def b_out(self) -> ClassifierOutput | None:
        return self.b.output if self.b else None

    def labels(self, which: str) -> dict[str, str]:
        out = self.a_out if which == "a" else self.b_out
        if out is None:
            return {k: "(failed)" for k in LABELS}
        tp = out.tp_comparison
        return {"move_type": out.move_type.value, "frame_match": tp.frame_match.value,
                "accounts_for_trigger": tp.accounts_for_trigger.value,
                "survival_response": tp.survival_response.value,
                "reflection_quality": out.reflection_quality.value,
                "change_types": "+".join(change_types(out)) or "(none)",
                "reframe": "yes" if counts_as_reframe(self.turn.phase, tp) else "no"}


LABELS = ["move_type", "frame_match", "accounts_for_trigger", "survival_response", "reflection_quality",
          "change_types", "reframe"]


def compare(turns: list[LoggedTurn], results: dict[int, ReplayedTurn]) -> list[TurnRow]:
    return [TurnRow(t, results.get(t.call_id)) for t in turns]


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa for two raters' labels; None if it is undefined (one label only)."""
    n = len(pairs)
    if n == 0:
        return None
    observed = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    expected = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return None if expected == 1 else (observed - expected) / (1 - expected)


@dataclass
class Agreement:
    label: str
    n: int
    same: int
    kappa: float | None
    pairs: Counter = field(default_factory=Counter)   # (a, b) -> count, for the disagreements table

    @property
    def share(self) -> float:
        return self.same / self.n if self.n else 0.0


def agreement(rows: list[TurnRow], label: str, only=None) -> Agreement:
    """Agreement on one label over the turns both tiers labelled (and that pass `only`)."""
    pairs = [(r.labels("a")[label], r.labels("b")[label]) for r in rows
             if r.b_out is not None and (only is None or only(r))]
    return Agreement(label, len(pairs), sum(a == b for a, b in pairs), kappa(pairs), Counter(pairs))


def change_counts(rows: list[TurnRow]) -> dict[str, tuple[int, int, int]]:
    """Per change type: (in the run's labels, in the replay's, in both on the same turn)."""
    out: dict[str, list[int]] = {}
    for r in rows:
        if r.b_out is None:
            continue
        a, b = Counter(change_types(r.a_out)), Counter(change_types(r.b_out))
        for k in set(a) | set(b):
            c = out.setdefault(k, [0, 0, 0])
            c[0] += a[k]
            c[1] += b[k]
            c[2] += min(a[k], b[k])
    return {k: (v[0], v[1], v[2]) for k, v in sorted(out.items())}


# What the merge and the policy read from a classifier output (learner_merge.apply_changes, policy.py);
# a fact is None on turns where the merge doesn't use it.
_POLICY_MOVES = {MoveType.off_task, MoveType.ask_answer, MoveType.ask_help, MoveType.question}
_PRODUCTIVE = {ChangeType.new_hypothesis, ChangeType.revise_hypothesis, ChangeType.drop_hypothesis,
               ChangeType.check_request}
POLICY_FACTS = ["move (as the policy reads it)", "check requests", "commitment counted", "productive",
                "question", "survival answered", "reflection given", "reframe"]


def policy_facts(rows: list[TurnRow], which: str) -> list[dict[str, object] | None]:
    """Per turn, the facts the session derives from one set of labels. "productive" follows the merge:
    a new, revised or dropped hypothesis, a check request, or citing a released item not cited before
    in the session under the same labels. The released IDs are not re-validated here."""
    cited: dict[str, set[str]] = {}
    out: list[dict[str, object] | None] = []
    for r in rows:
        o = r.a_out if which == "a" else r.b_out
        if o is None:
            out.append(None)
            continue
        t, kinds = r.turn, [c.change_type for c in o.changes]
        seen = cited.setdefault(t.session_id, set())
        new = {i for c in o.changes for i in c.released_item_ids} - seen
        seen |= new
        investigate = t.phase == Phase.investigate and o.move_type != MoveType.off_task
        out.append({
            "move (as the policy reads it)": o.move_type.value if o.move_type in _POLICY_MOVES else "other",
            "check requests": kinds.count(ChangeType.check_request),
            "commitment counted": (ChangeType.commitment in kinds) if t.phase in (Phase.frame, Phase.survival)
            else None,
            "productive": (bool(_PRODUCTIVE & set(kinds)) or bool(new)) if investigate else None,
            "question": (o.move_type == MoveType.question or ChangeType.question in kinds
                         or ChangeType.concept_question in kinds),
            "survival answered": (o.tp_comparison.survival_response != SurvivalResponse.not_applicable)
            if t.phase == Phase.survival else None,
            "reflection given": (o.move_type == MoveType.reflect or ChangeType.reflection in kinds)
            if t.phase == Phase.reflect else None,
            "reframe": counts_as_reframe(t.phase, o.tp_comparison),
        })
    return out


def fact_agreement(rows: list[TurnRow]) -> dict[str, tuple[int, int, Counter]]:
    """Per fact: (turns where both label sets give it, turns where they agree, (a, b) disagreement counts).
    Rows must be in turn order within each session, as `compare` returns them."""
    a, b = policy_facts(rows, "a"), policy_facts(rows, "b")
    out = {}
    for fact in POLICY_FACTS:
        pairs = [(fa[fact], fb[fact]) for fa, fb in zip(a, b)
                 if fa is not None and fb is not None and fa[fact] is not None and fb[fact] is not None]
        out[fact] = (len(pairs), sum(x == y for x, y in pairs), Counter((x, y) for x, y in pairs if x != y))
    return out


@dataclass
class SessionOutcome:
    session_id: str
    lesson_version: int
    stage_id: str
    turns: int
    a_reframe: tuple[int, int] | None     # (turn, hint level) under the run's labels
    b_reframe: tuple[int, int] | None     # under the replay's labels
    b_failed_turns: int                   # turns with no replay label (failed, or not replayed yet)

    @property
    def a_outcome(self) -> TPOutcome:
        return tp_outcome(*(self.a_reframe or (None, None)))

    @property
    def b_outcome(self) -> TPOutcome:
        return tp_outcome(*(self.b_reframe or (None, None)))


def first_reframe(rows: list[TurnRow], which: str) -> tuple[int, int] | None:
    for r in rows:
        out = r.a_out if which == "a" else r.b_out
        if out is not None and counts_as_reframe(r.turn.phase, out.tp_comparison):
            return r.turn.turn, r.turn.hint_level
    return None


def session_outcomes(rows: list[TurnRow]) -> list[SessionOutcome]:
    """Per session and stage: the first reframe under each set of labels, by the session's own rule."""
    groups: dict[tuple[str, str], list[TurnRow]] = {}
    for r in rows:
        groups.setdefault((r.turn.session_id, r.turn.stage_id), []).append(r)
    out = []
    for (sid, stage), rs in groups.items():
        rs.sort(key=lambda r: r.turn.turn)
        out.append(SessionOutcome(sid, rs[0].turn.lesson_version, stage, len(rs), first_reframe(rs, "a"),
                                  first_reframe(rs, "b"), sum(r.b_out is None for r in rs)))
    return sorted(out, key=lambda s: (s.lesson_version, int(re.sub(r"\D", "", s.session_id) or 0), s.stage_id))


def logged_outcomes(db: str | Path) -> dict[tuple[str, str], tuple[str, int, int]]:
    """What the run stored: (session, stage) -> (outcome, reframe turn, hint level at reframe)."""
    conn = _connect_ro(db)
    out = {(r["session_id"], r["stage_id"]): (r["outcome"], r["reframe_turn"], r["hint_level_at_reframe"])
           for r in conn.execute("SELECT * FROM tp_outcomes")}
    conn.close()
    return out
