"""Arranger prompt loader: ``prompts/arrange/Arranger.md`` with the same
frontmatter convention as the specialist / coach prompts (``version:`` and an
optional ``model:`` pin). Read once per process — the file only changes on deploy.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from ..verdict_lib.prompt_loader import parse_model_frontmatter, parse_version_frontmatter

SLUG = "arranger"
FILENAME = "Arranger.md"
_DEFAULT_DIR = Path(__file__).resolve().parents[2] / "prompts" / "arrange"


def prompts_dir() -> Path:
    return Path(os.environ.get("ARRANGE_PROMPTS_DIR") or _DEFAULT_DIR)


@lru_cache(maxsize=4)
def _load(path: str) -> tuple[str, str, str | None]:
    content = Path(path).read_text(encoding="utf-8")
    version, body = parse_version_frontmatter(content)
    return version, body.strip(), parse_model_frontmatter(content)


def load_arranger_prompt() -> tuple[str, str, str | None]:
    """``(version, body, model_or_None)``. Raises ``FileNotFoundError`` when the
    prompt is missing — a deploy bug the actor reports as a failed message."""
    return _load(str(prompts_dir() / FILENAME))
