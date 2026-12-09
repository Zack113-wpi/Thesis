"""Prompt files: prompts/<half>/<agent>.md.

Each file has a `## system` section and a `## user` section (those exact
heading lines; other headings inside a section are left alone). Placeholders
are written {{name}}; single braces (e.g. JSON examples) are left alone.
A missing variable is an error, so a renamed placeholder can't silently
produce an empty prompt. The file's SHA-256 is logged with every call.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from core.config import REPO_ROOT

PROMPTS_DIR = REPO_ROOT / "prompts"
_PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


@dataclass(frozen=True)
class Prompt:
    path: Path
    sha: str
    system: str
    user: str

    @property
    def relpath(self) -> str:
        try:
            return self.path.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            return self.path.as_posix()

    def placeholders(self) -> set[str]:
        return set(_PLACEHOLDER.findall(self.system + self.user))

    def render(self, variables: dict[str, object]) -> list[dict]:
        missing = self.placeholders() - set(variables)
        if missing:
            raise KeyError(f"{self.relpath}: missing prompt variables {sorted(missing)}")

        def fill(text: str) -> str:
            return _PLACEHOLDER.sub(lambda m: str(variables[m.group(1)]), text).strip()

        return [{"role": "system", "content": fill(self.system)},
                {"role": "user", "content": fill(self.user)}]


def prompt_path(agent: str) -> Path:
    """"capture.extractor" -> prompts/capture/extractor.md"""
    half, _, name = agent.partition(".")
    if not name:
        raise ValueError(f"agent names look like 'capture.extractor', got {agent!r}")
    return PROMPTS_DIR / half / f"{name}.md"


def load_prompt(agent_or_path: str | Path) -> Prompt:
    path = Path(agent_or_path) if str(agent_or_path).endswith(".md") else prompt_path(str(agent_or_path))
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^## (system|user)[ \t]*$", text, flags=re.MULTILINE)
    sections = dict(zip(parts[1::2], parts[2::2]))
    if set(sections) != {"system", "user"}:
        raise ValueError(f"{path}: needs exactly one '## system' and one '## user' section")
    return Prompt(path=path, sha=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                  system=sections["system"], user=sections["user"])
