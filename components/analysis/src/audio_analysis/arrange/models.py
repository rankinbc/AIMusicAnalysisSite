"""Plain data for the arrange package: a bar grid, sections, the chord cycle, cut-list pieces, join settings
and rule findings. Dataclasses + dicts only (the analysis package has no pydantic); the worker validates
LLM output on its own side. Every dict shape here is the frozen wire contract in PRPs/archive/2026-11-25_arrange-m1-m3.md."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Optional

SectionKind = Literal["intro", "groove", "build", "breakdown", "drop", "outro"]
FindingKind = Literal["hard", "soft"]


def mmss(seconds: float) -> str:
    """m:ss, truncated like every on-screen time (frontend fmtTime floors): 528.97 s is 8:48, so the
    Structure card's Length row agrees with its own header and the player."""
    s = max(0, int(float(seconds)))
    return f"{s // 60}:{s % 60:02d}"


class OrderError(ValueError):
    """An order the cut list cannot play. str() is a user-facing reason that names the allowed values."""


@dataclass(frozen=True)
class Grid:
    """Bar 0 starts at downbeat_s; every bar is 240 / tempo seconds long. The tempo may be non-integer."""

    tempo: float
    downbeat_s: float
    bars: int
    kick_agreement: float = 0.0  # share of beats where a kick confirmed the grid

    @property
    def beat_s(self) -> float:
        return 60.0 / self.tempo

    @property
    def bar_s(self) -> float:
        return 240.0 / self.tempo

    def bar_time(self, bar: float) -> float:
        return self.downbeat_s + bar * self.bar_s

    @classmethod
    def from_song(cls, song: dict) -> "Grid":
        return cls(tempo=float(song["tempo"]), downbeat_s=float(song["downbeat_s"]), bars=int(song["bars"]),
                   kick_agreement=float(song.get("kick_agreement", 0.0)))


@dataclass
class Cycle:
    bars: int
    similarity: dict[int, float] = field(default_factory=dict)  # candidate period -> mean bass similarity
    source: str = "detected"  # detected | fallback | user


@dataclass
class Section:
    id: str
    kind_guess: str
    start_bar: int
    bars: int
    energy: float = 0.0
    drums: float = 0.0
    lufs: Optional[float] = None
    label: str = ""
    alike: list[str] = field(default_factory=list)
    best: bool = False
    locked: bool = False

    def to_dict(self) -> dict:
        return {"id": self.id, "label": self.label or self.id, "kind_guess": self.kind_guess,
                "start_bar": self.start_bar, "bars": self.bars, "energy": self.energy, "drums": self.drums,
                "lufs": self.lufs, "alike": list(self.alike), "best": self.best, "locked": self.locked}

    @classmethod
    def from_dict(cls, d: dict) -> "Section":
        return cls(id=str(d["id"]), kind_guess=str(d.get("kind_guess", "groove")), start_bar=int(d["start_bar"]),
                   bars=int(d["bars"]), energy=float(d.get("energy", 0.0)), drums=float(d.get("drums", 0.0)),
                   lufs=d.get("lufs"), label=str(d.get("label") or d["id"]), alike=list(d.get("alike", [])),
                   best=bool(d.get("best", False)), locked=bool(d.get("locked", False)))


@dataclass(frozen=True)
class Piece:
    section: str
    src_bar: int
    bars: int
    dst_bar: int

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Piece":
        return cls(section=str(d["section"]), src_bar=int(d["src_bar"]), bars=int(d["bars"]),
                   dst_bar=int(d["dst_bar"]))


@dataclass
class JoinSettings:
    crossfade_ms: float = 20.0
    tail_beats: float = 0.0
    tail_gain_db: float = -3.0
    reverse_swell: bool = False

    def to_dict(self, at_dst_bar: int) -> dict:
        return {"at_dst_bar": at_dst_bar, "crossfade_ms": self.crossfade_ms, "tail_beats": self.tail_beats,
                "tail_gain_db": self.tail_gain_db, "reverse_swell": self.reverse_swell}

    @classmethod
    def from_dict(cls, d: dict) -> "JoinSettings":
        return cls(crossfade_ms=float(d.get("crossfade_ms", 20.0)), tail_beats=float(d.get("tail_beats", 0.0)),
                   tail_gain_db=float(d.get("tail_gain_db", -3.0)), reverse_swell=bool(d.get("reverse_swell", False)))


@dataclass
class Finding:
    """trancegen's Finding shape. `tag` is a stable identity for new_breaks — what makes two findings 'the
    same break' across the original and a proposal (e.g. "no lean before drop 2" whichever section that
    drop is). Without a tag the section is the identity. Not serialized."""

    rule: str
    kind: FindingKind
    section: Optional[str]
    message: str
    numbers: dict[str, Any] = field(default_factory=dict)
    tag: str = ""

    @property
    def key(self) -> tuple:
        return (self.rule, self.tag) if self.tag else (self.rule, self.section)

    def to_dict(self) -> dict:
        return {"rule": self.rule, "kind": self.kind, "section": self.section, "message": self.message,
                "numbers": self.numbers}
