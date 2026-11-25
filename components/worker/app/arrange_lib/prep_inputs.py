"""Phase-1 read for ``prepare_arrangement``: everything the song-map builder
needs, gathered in ONE short tx (which also flips the prep row to processing).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select

from aimusic_shared.models import Analysis, Song, SongVersion
from aimusic_shared.models_arrange import PREP_PENDING, PREP_PROCESSING, PREP_READY, ArrangePrep

from ..genre_hint import phase2_genre
from ..verdict_lib import genre_config
from ..verdict_lib.flatten_analysis import flatten
from .persist import utc_now


@dataclass
class PrepInputs:
    version_id: uuid.UUID
    file_path: str
    capability: str
    stem_count: int
    track_count: int
    key: str | None
    genre: str | None
    user_edits: dict = field(default_factory=dict)
    previous_map: dict | None = None


def stem_count(stem_paths: object) -> int:
    """``stem_paths`` is ``{role: path}`` (old rows) or ``{role: [path, …]}``."""
    if not isinstance(stem_paths, dict):
        return 0
    n = 0
    for v in stem_paths.values():
        n += sum(1 for p in v if p) if isinstance(v, list) else (1 if v else 0)
    return n


def capability(stems: int, als_file_path: str | None) -> str:
    if als_file_path and stems:
        return "als_stems"
    if als_file_path:
        return "als"
    return "stems" if stems else "mix_only"


def key_name(phase1: dict) -> str | None:
    """"A min" from phase1.key_estimate (key + mode), else the bare detected_key."""
    est = phase1.get("key_estimate") if isinstance(phase1, dict) else None
    if isinstance(est, dict) and est.get("key") and float(est.get("confidence") or 0) > 0:
        mode = str(est.get("mode") or "")
        return f"{est['key']} {'min' if mode == 'minor' else 'maj'}" if mode else str(est["key"])
    key = phase1.get("detected_key") if isinstance(phase1, dict) else None
    return str(key) if key else None


def length_range(genre: str | None) -> tuple[float, float] | None:
    rng = genre_config.ppath(genre, "arrangement.typical_length_seconds")
    if isinstance(rng, (list, tuple)) and len(rng) == 2 and all(
            isinstance(x, (int, float)) for x in rng):
        return float(rng[0]), float(rng[1])
    return None


def _analysis_facts(final_json: object) -> tuple[str | None, str | None, float, int]:
    flat = flatten(final_json) if isinstance(final_json, dict) else {}
    phase1 = flat.get("phase1") or {}
    phase2 = flat.get("phase2") or {}
    genre = phase2.get("genre")
    try:
        confidence = float(phase2.get("confidence") or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    tracks = (flat.get("phase8") or {}).get("tracks")
    return key_name(phase1), (str(genre) if genre else None), confidence, (
        len(tracks) if isinstance(tracks, list) else 0)


def choose_genre(detected: str | None, confidence: float, hint: object) -> str | None:
    """A user genre correction (phase 2 at confidence 1.0) wins; then the upload-time hint; then
    phase 2's BPM guess. Analyses made before the hint reached phase 2 read "other" for half-time
    trance — the hint is what lets their Structure card show the trance checks."""
    if detected and confidence >= 1.0:
        return detected
    return phase2_genre(hint) or detected


def load_and_mark_processing(s, version_id: uuid.UUID) -> PrepInputs | None:
    """Inside the caller's tx. ``None`` when the version is gone."""
    version = s.get(SongVersion, version_id)
    if version is None:
        return None
    prep = s.execute(select(ArrangePrep).where(
        ArrangePrep.song_version_id == version_id)).scalars().first()
    if prep is None:
        prep = ArrangePrep(song_version_id=version_id, status=PREP_PENDING, user_edits={},
                           prep_version=0)
        s.add(prep)
    final_json = s.execute(
        select(Analysis.final_json).where(Analysis.version_id == version_id)
        .order_by(Analysis.created_at.desc()).limit(1)).scalar()
    key, detected, confidence, tracks = _analysis_facts(final_json)
    song = s.get(Song, version.song_id)
    genre = choose_genre(detected, confidence, song.genre_hint if song is not None else None)
    previous_map = s.execute(
        select(ArrangePrep.song_map)
        .join(SongVersion, SongVersion.id == ArrangePrep.song_version_id)
        .where(SongVersion.song_id == version.song_id,
               SongVersion.version_number < version.version_number,
               ArrangePrep.status == PREP_READY)
        .order_by(SongVersion.version_number.desc()).limit(1)).scalar()
    stems = stem_count(version.stem_paths)
    prep.status = PREP_PROCESSING
    prep.error = None
    prep.updated_at = utc_now()
    return PrepInputs(
        version_id=version_id, file_path=version.file_path,
        capability=capability(stems, version.als_file_path), stem_count=stems,
        track_count=tracks, key=key, genre=genre,
        user_edits=dict(prep.user_edits or {}),
        previous_map=previous_map if isinstance(previous_map, dict) else None,
    )
