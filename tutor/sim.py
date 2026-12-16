"""Simulated novices (T5): an LLM plays the novice, the real tutor answers.

Spec, T5: "LLM personas: anchors on the first hypothesis, demands the answer, passive/minimal
answers, and a reasonable novice. Run each through the mock lesson."

- The simulated novice (`tutor.sim_novice`, cheap tier) sees only what a real novice sees: the
  conversation so far (the tutor's replies and its own messages) and its persona. Nothing from the
  lesson or the capture database reaches it except through the tutor's replies.
- Each of its messages goes through `TutorSession.step`, exactly like a typed message in `tutor run`.
- A run stops when the session ends, after `sim_max_turns` novice turns (the session is left open
  and its unfinished stage reads "cut off" in the report), when the simulated novice fails twice in a
  row (its call and the retry), or when the classifier fails twice on the same message (`tutor run`
  would ask the novice to send it again; the simulation resends it once).
- One `sim_runs` row per run, written when it stops. Its call-ID range bounds the run's
  `llm_calls` rows, so runs in one database must not overlap in time.

Personas are the `## name` sections of `prompts/tutor/sim_personas.md`.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from core.config import REPO_ROOT
from core.llm import LLMClient
from tutor.classifier import ClassifierFailed
from tutor.lesson import Lesson
from tutor.runtime import TutorApp
from tutor.schema import Mode

AGENT = "tutor.sim_novice"
PERSONAS_FILE = REPO_ROOT / "prompts" / "tutor" / "sim_personas.md"
MAX_MESSAGE_CHARS = 800
_SECTION = re.compile(r"^## (\w+)\s*$", re.MULTILINE)
_SPEAKER = re.compile(r"^\s*(tutor|novice|you|me)\s*:", re.IGNORECASE)


def load_personas(path=PERSONAS_FILE) -> dict[str, str]:
    """Persona name → description, from the file's `## name` sections."""
    text = path.read_text(encoding="utf-8")
    parts = _SECTION.split(text)
    personas = {name: body.strip() for name, body in zip(parts[1::2], parts[2::2], strict=True)}
    if not personas:
        raise ValueError(f"{path}: no '## name' persona sections")
    return personas


class SimNoviceOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1)


def _check(out: SimNoviceOutput) -> list[str]:
    msg = out.message.strip()
    problems = []
    if not msg:
        problems.append("the message is empty")
    if len(msg) > MAX_MESSAGE_CHARS:
        problems.append(f"the message is {len(msg)} characters; keep it under {MAX_MESSAGE_CHARS}")
    if _SPEAKER.match(msg):
        problems.append("write only the novice's message, without a speaker label")
    return problems


def transcript(turns) -> str:
    """The conversation as the novice saw it: the tutor's replies and the novice's own messages."""
    lines = [f"{'Tutor' if t['role'] == 'tutor' else 'You'}: {t['text']}" for t in turns]
    return "\n\n".join(lines) if lines else "(nothing yet)"


class SimNovice:
    def __init__(self, llm: LLMClient, persona: str, description: str):
        self.llm = llm
        self.persona = persona
        self.description = description

    def next_message(self, turns, context: dict) -> str | None:
        """The novice's next message, or None if the model failed twice."""
        result = self.llm.call(AGENT, SimNoviceOutput,
                               {"persona": self.description, "transcript": transcript(turns)},
                               context={**context, "persona": self.persona}, check=_check)
        return result.value.message.strip() if result.value is not None else None


@dataclass(frozen=True)
class SimRun:
    run_id: int
    session_id: str
    persona: str
    run_index: int
    mode: str
    stop_reason: str
    novice_turns: int
    classifier_failures: int


def run_sim(app: TutorApp, lesson: Lesson, persona: str, run_index: int, mode: Mode = Mode.coach,
            max_turns: int | None = None, personas: dict[str, str] | None = None,
            on_message: Callable[[str, str], None] | None = None) -> SimRun:
    """One simulated session. `on_message(role, text)` sees each message as it happens."""
    personas = personas or load_personas()
    if persona not in personas:
        raise ValueError(f"unknown persona {persona!r}; known: {', '.join(personas)}")
    max_turns = max_turns or app.config.sim_max_turns
    say = on_message or (lambda role, text: None)
    novice = SimNovice(app.llm, persona, personas[persona])
    store = app.store
    first_call = store.last_call_id()

    session, result = app.start(lesson, f"sim-{persona}-{run_index}", mode)
    sid = session.session_id
    say("tutor", result.text or "")
    stop, turns, failures = "max_turns", 0, 0
    while turns < max_turns:
        if session.state.ended:
            stop = "ended"
            break
        message = novice.next_message(store.turns(sid), {"session_id": sid, "turn": session.state.turn + 1})
        if message is None:
            stop = "sim_failed"
            break
        say("novice", message)
        try:
            result = session.step(message)
        except ClassifierFailed:
            failures += 1
            try:
                result = session.step(message)  # `tutor run` asks the novice to send it again
            except ClassifierFailed:
                failures += 1
                stop = "classifier_failed"
                break
        turns += 1
        say("tutor", result.text or "")
    if session.state.ended:
        stop = "ended"

    run_id = store.add_sim_run(session_id=sid, persona=persona, run_index=run_index, mode=mode.value,
                               max_turns=max_turns, stop_reason=stop, novice_turns=turns,
                               classifier_failures=failures, first_call_id=first_call,
                               last_call_id=store.last_call_id())
    return SimRun(run_id, sid, persona, run_index, mode.value, stop, turns, failures)
