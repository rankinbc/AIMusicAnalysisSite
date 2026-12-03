name: "Layer map from the Ableton set — what plays where"
description: |
  For a version that has an Ableton set (.als), the report's Structure card shows, under the section strip,
  how many drum/bass tracks and how many melodic parts play in every 16-bar block, with a gentle note where
  a section is much busier than is usual for its kind, where the drums never stop, or where every block is
  equally full. Green/yellow only, no grade. The same per-track activity then lets Arrange's part-count
  rules run for .als versions. Mix-only versions are unchanged.
  Port of C:\claude-workspace\TranceFinisher\tools\als_map.py (+ alslib.py) and the part rules of
  C:\Users\badmin\projects\TranceGen\server\hum2trance\rules.py. Follows
  PRPs/archive/2026-11-25_arrange-m1-m3.md (its `PARTS_RULES_TODO`) and shares `arrange/alsxml.py` with
  PRPs/arrange-als-export.md.

---

Status: DRAFT, written 2026-12-02. Not approved for build.

## Goal

Open the report of a version that has an .als → Track Info → Structure card. Under the sections and the
energy line there is a new strip, **What plays where**: one cell per 16-bar block with two numbers (melodic
parts, drums and bass). Click a cell to see the track names. A "Tracks counted" list shows every track,
what it was counted as, and why. Up to three new check rows say, with the count, where the arrangement is
crowded or never thins out. In Arrange, proposals for that version get notes about parts (a part that is
never heard, a join where many parts change at once).

## Why

- The measured structure today comes only from the mix. The set knows exactly which tracks play where; the
  source project's most useful arrangement findings came from that table ("14 melodic parts in the final
  lift: too busy"; "kick non-stop 17–272, no breakdown").
- `arrange/rules.py` carries `PARTS_RULES_TODO`: the part rules are not evaluated because parts did not
  exist in SPECTR. This PRP supplies them for .als versions.
- Product rules: additive; the .als stays a bonus tier; observations with numbers, no grade, no automatic
  change. Free to run (no AI call, about 1–3 s of CPU).

## What (user-visible behaviour, state by state)

All of this is inside the existing Structure card (`features/results/StructureCard.tsx`).

| State | What the user sees |
|---|---|
| Version has no .als | Nothing new. The card is exactly as today. |
| Prep running | Existing "Detecting sections…" skeleton. No second spinner. |
| Old map (prepared before this feature) and the viewer may prepare | The card as today plus one line "Reading your Ableton set…" while a refresh runs once. |
| Layers ready | Strip heading **What plays where** · meta "from your Ableton set · 28 of 36 tracks counted". One cell per 16 bars, bar-proportional and aligned with the section strip: top number = melodic parts, bottom number = drums and bass. Legend: "melodic parts" / "drums and bass". Footnote: "Read from the clips in your set, not from the audio. A track counts in a block when it plays in at least 4 of its 16 bars." |
| Cell clicked or focused | Popover: "Bars 161–176 · 8 melodic parts, 9 drums and bass" then the track names grouped by role. |
| "Tracks counted" opened (a `<details>`) | Table: Track · Group · Counted as (Drums / Bass / Melodic / Effects / Not sure / Switched off) · Why. Example rows: "Kick 53 · Drums · a sampler playing 1 note", "Bass 2 · Bass · most notes sit at MIDI 52 or lower", "Pad Hi · Melodic · plays 13 different notes", "Vox Chop · Not sure · an audio track; the name doesn't say what it is (not counted)", "Lead 5 · Switched off · its group is switched off (not counted)". |
| Set and bounce may not line up | Strip is shown dimmed with: "This may not line up with your bounce. If your export didn't start at bar 1 of the set, set it here." + field **My bounce starts at bar [1]** (field only when Arrange is enabled for the account; otherwise the sentence ends at "bounce."). No layer check rows are shown. |
| Set can't be used | No strip. One calm line: one of the sentences below. The rest of the card is unchanged. |

Sentences for "can't be used" (exact, tested):
- `The set's tempo (144) doesn't match the mix (138), so the layer map is hidden.`
- `The set has tempo changes, so its bars can't be lined up with the mix yet.`
- `The set isn't in 4/4, so its bars can't be lined up with the mix yet.`
- `This set has no clips on the arrangement timeline.`
- `Couldn't read this Ableton set. The rest of the report is unaffected.`

New check rows (appended to the card's existing rows; `fix_request` is always null because Arrange moves
pieces of the mix and cannot switch a part off):

| id | Shown for | Green | Yellow |
|---|---|---|---|
| `layers_busy` · "Layers" | trance | value `most: 8 melodic parts (bars 161–192)` · note `No block carries many more parts than is usual for its kind of section.` | value `11 melodic parts in E` · note `E (bars 241–256, reads as a drop) has 11 melodic parts at once; about 9 is usual for a drop. Parts can take turns: to add one, switch one off.` (up to 3 sections listed, then "…") |
| `layers_nonstop` · "Drums" | trance, house, techno, dnb | value `longest run 112 bars` · note `The drums drop out at least once, so the next drop has something to land on.` | value `256 bars non-stop` · note `Drums play without a break from bar 17 to 272. A stretch without them gives the next drop something to land on.` |
| `layers_contrast` · "Thin and full" | same four | value `3 to 8 melodic parts` · note `Thin stretches and full ones: the contrast is there.` | value `6 to 8 melodic parts` · note `Every block between the intro and the outro carries 6 to 8 melodic parts. Lean everywhere sounds boring and full everywhere sounds crowded; the goal is contrast.` |

Arrange (existing proposal cards, rendered as the existing "note: …" lines; nothing new to build in the UI):
- `G (track 29) is never heard in this version: it only plays in D, which was left out.`
- `At bar 97, 11 parts change at once (in: Lead 2, Pad Hi, …; out: Arp 1, …); the biggest change in your original is 8.`
- `D now sits mid-song with 11 melodic parts; about 9 is usual for a drop that isn't the last one.`

### Success Criteria

- [ ] Mix-only: `prepare_song_map` output is identical except `prep_version` (2 → 3); `check_rules` /
      `new_breaks` output is identical; the Arranger context text is identical. Existing tests untouched.
- [ ] `run_pipeline` and its golden snapshots are untouched (nothing in `phases/` or `pipeline.py` changes).
- [ ] On the synthetic fixture: per-block counts match hand-computed values; a looped clip is unrolled; a
      disabled clip, a muted note, a switched-off track and a track inside a switched-off group count nothing;
      an audio clip counts by its extent.
- [ ] Every track appears in `layers.tracks` with a role and a `why`; unknown and switched-off tracks are
      never counted in a block or against a budget.
- [ ] Each refusal returns `status: "unavailable"` with the exact sentence; nothing raises out of the prep;
      a failed layer read never fails the song map.
- [ ] `offset_bars` shifts every count by that many bars; a user value in `user_edits.als_offset_bars` wins.
- [ ] Doubtful alignment → strip + notice, no layer check rows, no part rules.
- [ ] Part rules report only what a proposal introduces versus the original order.
- [ ] Uploading a new .als to a prepared version rebuilds the layers (with and without re-analysis).
- [ ] Card renders all states above; the Tracks list shows role + why for every track.
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] **Owner check by eye on the real sets** (task 9). Tests cannot say whether the counts feel right.

## Owner decisions needed

| # | Choice | Recommended default |
|---|---|---|
| O1 | **Which budget scale.** The two source projects disagree: finished-set scale (intro 2–3, groove 6, breakdown 6–8, drop 9, final drop 12) versus sketch scale (intro/breakdown/outro 3, groove 4, drop 5, final drop 7). Why they differ, from the code: the first counts every MIDI/audio track that is not a named drum/bass track and has ≥ 4 notes in the block of a finished 36-track set (`als_map.py:45`), so pads, strings, doubles and layers all count. The second counts only the user's own parts in a generated sketch: "The engine's own bass, pads and drums are not parts and never break a rule" (`rules.py` docstring), so the backing bed is outside the count. Measured on the dev set (table below): the sketch scale would mark about half of the 20 blocks of a song its producer considers finished; the finished-set scale marks none (the intro is 1 over, inside the margin). | `ASSUMED: finished-set scale, upper ends: intro 3, outro 3, groove 6, build 8, breakdown 8, drop 9, final drop 12.` An uploaded .als is a finished set, counted the same way the first project counted. |
| O2 | **How much over is "many more".** | `ASSUMED: yellow only when a block is more than 1 over (LAYER_BUSY_MARGIN = 1).` The logged "too busy" case was 14 against 12. |
| O3 | **"At most 2 parts change per 16 bars"** (sketch scale) cannot hold in a real set: on the dev set at least 7 tracks start at one section boundary (bar 161). | `ASSUMED: flag a join only when more parts change than at the song's own biggest section change (floor 2).` |
| O4 | **Drums non-stop threshold.** | `ASSUMED: 192 bars.` The logged bad case ran 256; the same song after it was fixed has a longest run of 176. Provisional, one song. |
| O5 | **Live versions.** Reading is safe (nothing is written). | `ASSUMED: read any version; Live 11 is the proven one; anything that fails to parse shows the "Couldn't read" line.` Owner checks one Live 10 set in task 9. |
| O6 | **Correcting a wrong role by hand** ("count this as bass"). | `ASSUMED: not in this PRP.` The data shape leaves room (`user_edits.track_roles`). |

## All Needed Context

### Documentation & References

```yaml
# Code being ported (outside this repo: copy, never import)
- file: C:\claude-workspace\TranceFinisher\tools\als_map.py
  why: 54 lines. Block loop (--block 16), "melodic counts at >= 4 notes" (line 45), drums at >= 1 note
       (line 44), stop at the first locator containing "archive" or named "end" (line 28).
       DRUM_NAMES (line 13) is one producer's track names incl. "bass", "sidechain", "misc": NOT ported.
- file: C:\claude-workspace\TranceFinisher\tools\alslib.py
  why: is_on (speaker + every parent group, lines 43-55), group_of, locators, unroll. unroll is already in
       arrange/alsxml.py; is_on / group_of / locators are not.
- file: C:\claude-workspace\TranceFinisher\README.md  (section 4a, line 60-61) and CLAUDE.md line 38
  why: The budgets and the two sentences reused in the notes. songs/46/log.md line 9 and songs/51/log.md
       line 11 are the two real findings.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\rules.py
  why: BUDGET, FINAL_DROP_BUDGET=7, LEAN=3, DOUBLE_ENERGY=0.8, BLOCK_BARS=16, MAX_CHANGES=2; budget_of,
       soft_breaks (budget, one_change, one_per_family), new_breaks (introduced-only). Mirror: web/src/engine/rules.ts.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\ableton\read.py
  why: tempo_range + time_signature from the master envelopes (lines 287-321; MasterTrack OR MainTrack),
       effective_muted through groups (359-365), DrumGroupDevice detection (263), INSTRUMENTS set (199).
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\ableton\importer.py
  why: stand_in_for (37-60): the only role heuristics in either project: median pitch < 52 = bass,
       median length >= 2 beats = pad. "Nothing is guessed: no roles, no families" is that project's rule
       for lead/family, which is why the second-lead rule is NOT ported (Out of scope).

# This repo
- file: components/analysis/src/audio_analysis/arrange/alsxml.py
  why: Already present (uncommitted work of the export session). load (size-capped), tracks, clips,
       is_off, unroll, name, creator, master. Extend additively; never change existing behaviour.
- file: components/analysis/src/audio_analysis/arrange/rules.py        # PARTS_RULES_TODO; soft_breaks is the hook
- file: components/analysis/src/audio_analysis/arrange/checks.py       # _row(...) shape; structure_checks
- file: components/analysis/src/audio_analysis/arrange/check_config.py # ALL thresholds live here
- file: components/analysis/src/audio_analysis/arrange/songmap.py      # PREP_VERSION, song map dict
- file: components/analysis/src/audio_analysis/arrange/__init__.py     # frozen API: add two names
- file: components/analysis/src/audio_analysis/als/als_parser.py
  why: READ to know why it is NOT used here (see Gotchas). Do not change it; phase 8 and its output stay.
- file: components/worker/app/arrange_actor.py                         # _build_song_map / _store_prep
- file: components/worker/app/arrange_lib/prep_inputs.py               # PrepInputs, load_and_mark_processing
- file: components/worker/app/arrange_lib/context.py                   # song_map_context (Arranger's view)
- file: components/worker/tests/arrange/conftest.py + test_prepare_actor.py   # make_fake_aa pattern
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.cs    # Prepare, EnsurePrepAsync, EnqueuePrepareAsync
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.PrepEdits.cs  # how an edit key is validated + triggers a re-prep
- file: components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs    # UploadAls (~L632) and the presigned attach (~L1039)
- file: components/bff/src/Spectr.Bff/Services/ArrangeProjection.cs    # OverlaySongMap passes unknown keys through verbatim
- file: components/frontend-spectr-v2/src/features/results/StructureCard.tsx + structure-card-helpers.ts + __tests__/
- file: components/frontend-spectr-v2/src/features/arrange/SectionStrip.tsx   # bar-proportional layout: flex `${bars} 1 0`
- file: components/frontend-spectr-v2/src/features/arrange/types.ts    # SongMap, CheckId, PrepUserEdits
- file: PRPs/arrange-als-export.md                                     # D3 (tempo/4-4 read), D4 (offset), alsxml, als_fixture.py
```

### What SPECTR reads from an .als today (verified in code)

- `als/als_parser.py` (phase 8) finds clips with `.//MidiClip`, which mixes Session-view clips with the
  arrangement; it never reads a clip's `Disabled`, does not unroll loops (notes stay in clip-local time, no
  `StartRelative`), and reads only a track's own speaker (no `TrackGroupId`). It cannot answer "what plays
  at bar N". It is left as it is.
- `arrange/alsxml.py` reads arrangement clips only (MIDI and audio paths), knows `is_off(clip)` and
  unrolls loops to absolute beats. It lacks: track on/off through groups, group name, locators, devices,
  tempo and time-signature reads. Task 1 adds them.
- `phase8.tracks[]` in `final_json` (name, type, muted, devices) and the Project tab are untouched.

### Measured on the dev sets (2026-12-02, read-only probe; ≥ 4-notes rule; roles by the task-2 classifier)

`data/audio/als/2d18d82c…/project.als` (Live 11.3.11, 320 bars, 37 MIDI/audio tracks, 28 switched on):
roles drums 10, bass 5, melodic 17, not sure 5. Only 1 of the 10 drum tracks is a Drum Rack; the other 9
are one-sample Simplers playing 1–3 pitches. The three bass tracks read median pitch exactly 52.0.

| Bars | Locator | Drums | Bass | Melodic | | Bars | Locator | Drums | Bass | Melodic |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Intro | 0 | 0 | 4 | | 161 | Lead-in | 6 | 3 | 7 |
| 17 | Intro | 2 | 0 | 4 | | 177 | Lead-in | 6 | 3 | 8 |
| 33 | Groove | 5 | 1 | 5 | | 193 | The moment | 4 | 3 | 4 |
| 49 | Groove | 3 | 1 | 3 | | 209 | The moment | 4 | 3 | 5 |
| 65 | Hook | 4 | 1 | 3 | | 225 | Breakdown 2 | 2 | 1 | 7 |
| 81 | Hook | 5 | 1 | 3 | | 241 | Lead-in 2 | 6 | 3 | 8 |
| 97 | Build | 4 | 1 | 4 | | 257 | The moment again | 4 | 3 | 4 |
| 113 | Build | 6 | 1 | 6 | | 273 | The moment again | 4 | 3 | 5 |
| 129 | Breakdown | 0 | 1 | 5 | | 289 | Outro | 7 | 2 | 1 |
| 145 | Build-up | 5 | 1 | 3 | | 305 | Outro | 6 | 2 | 1 |

`ca2a0e14…` (368 bars): melodic 3–11 per block, peak 11 at bars 241–256, 9–10 through 321–352.
Both files unpack from 1.8 MB to about 32 MB of XML and parse in well under a second.

### Known Gotchas & Library Quirks

```text
# Reading a set
- Count ARRANGEMENT clips only (alsxml.MIDI_CLIP_PATH / AUDIO_CLIP_PATH). Session clips are not the song.
- Skip clips with Disabled=true (a set that went through the source tool has hundreds, parked after an
  ARCHIVE locator) and notes with IsEnabled=false (alsxml.unroll already does).
- A track is on only if its own Speaker AND every parent GroupTrack's Speaker is "true" (TrackGroupId
  chain; "-1" = no group; guard against a cycle with a seen-set).
- Identify tracks by Id; names repeat (the dev set has two "sidechain pump" tracks) and Live renumbers
  default names.
- An audio track's activity is its clips' extents (CurrentStart..CurrentEnd of enabled AudioClips). The
  audio inside is never opened: a clip holding silence still counts. The footnote on the card says so.
- Not read, on purpose: Solo state, track-activator automation, routing. A part muted by automation, or a
  sidechain trigger track that is on but routed nowhere, counts as playing. Listed under limitations.
- Tempo: read the master track's Tempo envelope over the song range, never `Manual` alone (a real set has
  Manual=137 with every envelope event at 138). Master is LiveSet/MasterTrack (Live 10/11) or
  LiveSet/MainTrack (Live 12). 4/4 = TimeSignature EnumEvent 201.
- Bars are 0-indexed in data and 1-indexed in every string shown.

# This repo
- numpy<2 venv for all Python: $env:SPECTR_PYTHON='C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'.
- User uploads are parsed in the arrange worker's own process. Cap the unpacked XML for this read at
  LAYERS_MAX_XML_BYTES = 150 MB (about 5x the real 36-track set) via load(path, max_bytes=...); the export
  keeps its own 400 MB default. Over the cap → the "Couldn't read" line.
- arrange/alsxml.py, arrange/models.py, features/arrange/types.ts and worker tests/arrange/
  test_hooks_and_wiring.py have uncommitted edits from other sessions: add, never rewrite or reformat.
- check_config.py says thresholds live in ONE place: every number below goes there, none in code.
- song_map is stored jsonb and served verbatim (snake_case). OverlaySongMap only touches `sections[*]`
  label/best/locked, so a new top-level key needs no BFF projection change.
- The frontend hides unknown check ids outside trance (visibleChecks). The three new ids must be added to
  CheckId and to GENRE_NEUTRAL_CHECKS; the worker decides which rows to emit.
- EF write paths must use tracked queries (AsNoTracking anywhere makes the whole query no-tracking).
- prep-edits is flag-gated (arrange_enabled) and closed to guests; the Structure card is not flag-gated.
  That is why the bar field appears only when Arrange is enabled.
```

## Design decisions (ASSUMED, reversible)

| # | Decision |
|---|---|
| D1 | **Beside the pipeline, inside the Arrange prep.** The layer map is built by `prepare_arrangement` right after the song map, when the version has an .als. It needs the prep's sections and grid, must be rebuilt when boundaries or the grid are edited, and the prep already re-runs after every versioned analysis. Not a phase: goldens untouched. No new actor, queue, table, file or migration. |
| D2 | **Storage:** `arrange_preps.song_map.layers` (jsonb, about 15–25 KB for a 36-track set) plus rows appended to `song_map.checks`. Deleted with the version by the existing FK cascade. No storage keys. |
| D3 | **`PREP_VERSION` 2 → 3.** Mix-only maps differ only in that number. |
| D4 | **Best effort:** any failure while reading the set stores `layers = {status: "unavailable", …}` and the song map is still `ready`. |
| D5 | **Alignment (same as PRPs/arrange-als-export.md D3/D4):** mix bar 0 = set bar `1 + offset_bars`; set beat = `(offset_bars + mix_bar) * 4`. Default `offset_bars = round(downbeat_s / bar_s)` clamped 0..64. The user value lives in `user_edits.als_offset_bars` (field "My bounce starts at bar N", N = offset + 1). Refuse on tempo difference > 0.5 BPM, tempo changes inside the song range, or not 4/4. The shared reads live in a new `arrange/als_align.py`. |
| D6 | **A mismatch check, not a new alignment method:** per mix bar, "a drums track sounds in the set" is compared with "the mix has a kick" (`kick_bars[bar] >= BEAT_SHARE`). Agreement under `LAYER_ALIGN_MIN` (0.75) → `alignment.ok = false`: strip + notice, no rows, no rules. Skipped (ok) when the set has no drums track or the map has no `kick_bars`. |
| D7 | **One activity rule for every track:** per mix bar a track is "sounding" when a note is held at any point in the bar (MIDI) or an enabled clip covers any of it (audio). A track "plays" in a range when it sounds in at least `LAYER_MIN_SHARE` (0.25) of its bars: 4 of 16, the source's "4" restated in bars so that a one-note pad and an audio clip are judged like a busy part. This differs from `als_map.py` (≥ 4 note starts; drums at ≥ 1); task 9 compares against the table above and expects each block within ±1. |
| D8 | **Roles from what the set shows, name as a weak hint** (task 2). Not sure stays not sure and is never counted. Switched-off tracks are listed and never counted. |
| D9 | **Budgets judge blocks, by the kind of the section the block starts in** (`kind_guess`; the final run of drop sections gets the final-drop budget). The note says "reads as a drop" because `kind_guess` is a measured guess. |
| D10 | **Part rules are soft and introduced-only:** computed for the proposal and for `original_order`, and only keys absent from the original are returned. Hard rules are not touched. |
| D11 | **Old maps:** `POST …/arrange/prepare` re-prepares a `ready` row whose `prep_version < 3` when the version has an .als; the card calls it once in that case. |

## Data contracts

```python
# audio_analysis.arrange (additions to the frozen API)
LAYERS_VERSION = 1
def add_layer_map(song_map: dict, als_path: str, *, offset_bars: int | None = None) -> dict:
    """A copy of song_map with `layers` set and the layer rows appended to `checks`. Never raises for a
    set it cannot use: `layers.status` is "unavailable" with the sentence."""
```

```jsonc
// song_map.layers
{ "layers_version": 1, "status": "ok",            // or "unavailable"
  "reason": null,                                 // tempo_mismatch | tempo_changes | not_four_four | no_clips | unreadable
  "message": null,                                // the sentence shown, when unavailable
  "live_version": "Ableton Live 11.3.11", "set_tempo": 144.0,
  "offset_bars": 0, "offset_source": "auto",      // auto | user
  "alignment": { "ok": true, "agreement": 0.93, "set_end_bar": 320, "mix_bars": 320 },   // agreement null = not checked
  "block_bars": 16,
  "tracks": [ { "id": "27", "name": "Bass 2", "group": "BASS", "type": "midi",           // midi | audio
                "role": "bass",                   // drums | bass | melodic | fx | unknown
                "why": "most notes sit at MIDI 52 or lower", "by_name": false, "on": true,
                "off_reason": null,               // "switched off" | "its group is switched off"
                "notes": 1599, "bars": "0000111100…" } ],   // one char per mix bar: 1 = sounding
  "blocks": [ { "start_bar": 0, "bars": 16, "section": "A", "kind": "intro", "budget": 3,
                "drums": 2, "bass": 0, "melodic": 4, "other": 0,
                "over": false,                    // melodic > budget + LAYER_BUSY_MARGIN (false when budget is null)
                "playing": { "drums": ["3","5"], "bass": [], "melodic": ["20","21","28","36"], "other": [] } } ],
  "counted": 28, "total": 36 }
```

```ts
// types.ts (additive)
export type CheckId = … | 'layers_busy' | 'layers_nonstop' | 'layers_contrast';
export interface LayerTrack { id: string; name: string; group: string | null; type: 'midi' | 'audio';
  role: 'drums' | 'bass' | 'melodic' | 'fx' | 'unknown'; why: string; by_name: boolean; on: boolean;
  off_reason: string | null; notes: number; bars: string }
export interface LayerBlock { start_bar: number; bars: number; section: string; kind: SectionKind;
  budget: number | null; over: boolean; drums: number; bass: number; melodic: number; other: number;
  playing: Record<'drums' | 'bass' | 'melodic' | 'other', string[]> }
export interface LayerMap { layers_version: number; status: 'ok' | 'unavailable'; reason: string | null;
  message: string | null; offset_bars: number; offset_source: 'auto' | 'user';
  alignment: { ok: boolean; agreement: number | null; set_end_bar: number; mix_bars: number } | null;
  block_bars: number; tracks: LayerTrack[]; blocks: LayerBlock[]; counted: number; total: number }
// SongMap gains `layers?: LayerMap`; PrepUserEdits gains `als_offset_bars?: number | null`.
```

```python
# check_config.py additions (all provisional; O1-O4)
LAYER_BLOCK_BARS = 16
LAYER_MIN_SHARE = 0.25                      # plays in a range = sounding in this share of its bars
LAYER_BUDGET = {"intro": 3, "outro": 3, "groove": 6, "build": 8, "breakdown": 8, "drop": 9}
LAYER_FINAL_DROP_BUDGET = 12
LAYER_BUSY_MARGIN = 1                       # yellow only when more than this many over
LAYER_NONSTOP_BARS = 192                    # drums without a break
LAYER_CONTRAST_PARTS = 3                    # max - min melodic parts, intro and outro excluded
LAYER_EDGE_BARS = 32                        # what "intro and outro" means for the two rows above
LAYER_ALIGN_MIN = 0.75
LAYER_TEMPO_TOLERANCE = 0.5                 # BPM
LAYER_CLUB_GENRES = ("trance", "house", "techno", "dnb")
LAYERS_MAX_XML_BYTES = 150 * 1024 * 1024
ROLE_DRUM_MAX_PITCHES = 3                   # a sampler playing this few pitches is a drum hit
ROLE_BASS_MAX_MEDIAN_PITCH = 52             # the source uses < 52; real bass tracks read exactly 52.0
ROLE_SAMPLERS = ("OriginalSimpler", "MultiSampler", "InstrumentImpulse")
ROLE_HINTS = {"drums": ("kick", "hat", "hats", "snare", "clap", "ride", "crash", "cymbal", "perc",
                        "tamb", "tom", "drum", "drums", "shaker"),
              "bass": ("bass", "sub"),
              "fx": ("fx", "riser", "sweep", "impact", "uplifter", "downlifter", "noise", "atmo")}
PARTS_CHANGE_FLOOR = 2                      # the sketch-scale MAX_CHANGES, kept as the floor (O3)
PARTS_CHANGE_WINDOW_BARS = 16
```

## Implementation Blueprint

### Desired tree (★ new)

```
components/analysis/src/audio_analysis/arrange/
  alsxml.py             # + load(max_bytes=), is_on, group_name, locators, first_instrument, has_drum_rack
  als_align.py ★        # suggest_offset_bars, set_tempo_range, is_four_four, to_beat, AlignError sentences
  layer_roles.py ★      # classify(track, notes, group) -> (role, why, by_name)
  layer_map.py ★        # add_layer_map, LAYERS_VERSION, per-bar activity, blocks, alignment check
  layer_checks.py ★     # layer_rows(song_map) -> the three rows
  parts_rules.py ★      # parts_soft(song_map, items) (budget, parts_change, part_left_out)
  rules.py              # soft_breaks calls parts_rules; docstring updated
  check_config.py       # the block above
  songmap.py            # PREP_VERSION = 3
  __init__.py           # export add_layer_map, LAYERS_VERSION
components/analysis/tests/arrange/
  als_fixture.py ★      # tiny Live-11-shaped set builder (shared with the export PRP; see Integration)
  test_alsxml_read.py ★ ; test_als_align.py ★ ; test_layer_roles.py ★ ; test_layer_map.py ★ ;
  test_layer_checks.py ★ ; test_parts_rules.py ★
components/worker/app/arrange_lib/prep_inputs.py   # PrepInputs.als_file_path, .als_offset_bars
components/worker/app/arrange_actor.py             # _build_song_map: the best-effort second step
components/worker/app/arrange_lib/context.py       # sections[*].parts for maps with usable layers
components/worker/tests/arrange/conftest.py (fake add_layer_map) ; test_prepare_actor.py (+) ; test_context.py (+)
components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.cs          # Prepare: stale-map refresh
components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.PrepEdits.cs # alsOffsetBars
components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs          # re-prep after an .als attach without analysis
components/bff/tests/Spectr.Bff.Tests/ArrangeLayerMapTests.cs ★
components/frontend-spectr-v2/src/features/results/
  LayerStrip.tsx ★ (+ .module.css) ; LayerTracks.tsx ★ ; layer-map-helpers.ts ★
  StructureCard.tsx ; structure-card-helpers.ts
  __tests__/LayerStrip.test.tsx ★ ; __tests__/layer-map-helpers.test.ts ★ ; StructureCard.test.tsx (+)
components/frontend-spectr-v2/src/features/arrange/types.ts ; api.ts (useSetAlsOffset)
CLAUDE.md               # Arrange section: one bullet
```

### Ordered tasks

**1. `alsxml.py` additions + `als_align.py`.** Additive only.
```python
# alsxml.py
def load(path, max_bytes: int = ALS_MAX_XML_BYTES): ...        # existing body, cap from the argument
def is_on(track, root) -> tuple[bool, str | None]:             # port of alslib.is_on + the reason
    # own Speaker/Manual != "true" -> (False, "switched off"); walk TrackGroupId through GroupTracks with
    # a seen-set; a group off -> (False, "its group is switched off"); missing Speaker element -> on
def group_name(track, root) -> str | None
def locators(root) -> list[tuple[float, str]]                  # (beat, name), sorted by beat
def first_instrument(track) -> str | None                      # tag of the first device in
    # DeviceChain/DeviceChain/Devices that is an instrument (PluginDevice, InstrumentGroupDevice,
    # DrumGroupDevice, or one of read.py's INSTRUMENTS); None for an audio track
def has_drum_rack(track) -> bool                               # any DrumGroupDevice under the track

# als_align.py  (single home for what the export PRP's D3/D4 describe)
def suggest_offset_bars(song_map) -> int                       # round(downbeat_s / bar_s), clamp 0..64
def to_beat(mix_bar: int, offset_bars: int) -> float           # (offset_bars + mix_bar) * 4.0
def set_tempo_range(root, beat0, beat1) -> tuple[float, float] # master Tempo envelope values in force over
    # the range (the last event at or before beat0 counts); falls back to Tempo/Manual with no envelope
def is_four_four(root, beat0, beat1) -> bool                   # TimeSignature envelope, 201 = 4/4
class AlignRefusal(ValueError): reason: str                    # str(exc) = the sentence
def preflight(root, song_map, offset_bars) -> float            # returns the set tempo or raises AlignRefusal
```
If `als_export.py` already exists when this is built, MOVE its offset/tempo/4-4 helpers into `als_align.py`
and import them back (no behaviour change, its tests keep passing). If this PRP is built first, the export
PRP imports from `als_align.py` instead of writing its own; its own sentences stay in `als_export.py`.

**2. `layer_roles.py`.** First match wins; every branch returns its `why`.
```python
def classify(track, notes, group, hints=cfg.ROLE_HINTS) -> tuple[str, str, bool]:
    words = tokens(name(track)) | tokens(group or "")           # lowercase, split on non-letters
    if track.tag == "AudioTrack":
        for role in ("drums", "bass", "fx"):
            if words & set(hints[role]): return role, f'an audio track named like {label(role)}', True
        return "unknown", "an audio track; the name doesn't say what it is", False
    if has_drum_rack(track):            return "drums", "plays a Drum Rack", False
    if not notes:                       return "unknown", "no notes on the timeline", False
    pitches = sorted(n[1] for n in notes); distinct = len(set(pitches)); med = median(pitches)
    if first_instrument(track) in cfg.ROLE_SAMPLERS and distinct <= cfg.ROLE_DRUM_MAX_PITCHES:
        return "drums", f"a sampler playing {distinct} note{'s' if distinct > 1 else ''}", False
    if distinct <= cfg.ROLE_DRUM_MAX_PITCHES and words & set(hints["drums"]):
        return "drums", f"plays {distinct} note(s) and is named like a drum", True
    if med <= cfg.ROLE_BASS_MAX_MEDIAN_PITCH:
        return "bass", f"most notes sit at MIDI {cfg.ROLE_BASS_MAX_MEDIAN_PITCH} or lower", False
    if words & set(hints["fx"]):        return "fx", "named like an effect", True
    return "melodic", f"plays {distinct} different notes", False
```
Role words shown on screen: Drums, Bass, Melodic, Effects, Not sure. `fx` and `unknown` go to the block's
`other` count and are never judged.

**3. `layer_map.py`.**
```python
def add_layer_map(song_map, als_path, *, offset_bars=None):
    out = copy.deepcopy(song_map)
    try:
        root = alsxml.load(als_path, max_bytes=cfg.LAYERS_MAX_XML_BYTES)
        user = offset_bars is not None
        off = int(offset_bars) if user else suggest_offset_bars(song_map)
        tempo = preflight(root, song_map, off)                  # AlignRefusal -> unavailable + sentence
        layers = _build(root, song_map, off, "user" if user else "auto", tempo)
    except AlignRefusal as r:  layers = _unavailable(r.reason, str(r))
    except Exception:          layers = _unavailable("unreadable", COULD_NOT_READ)   # AlsExportError included
    out["layers"] = layers
    if layers["status"] == "ok" and layers["alignment"]["ok"]:
        out["checks"] = list(out["checks"]) + layer_rows(out)
    return out

def _build(root, song_map, off, source, tempo):
    n = int(song_map["song"]["bars"])
    for t in alsxml.tracks(root, ("MidiTrack", "AudioTrack")):   # groups/returns carry no clips
        live = [c for c in alsxml.clips(t) if not alsxml.is_off(c)]
        notes = [x for c in live for x in alsxml.unroll(c)]       # absolute beats, loops expanded
        spans = [(beat, beat + dur) for beat, _, _, dur in notes] if t.tag == "MidiTrack" else \
                [(val(c, "CurrentStart"), val(c, "CurrentEnd")) for c in live]
        bars = bitstring: bar b sounds if any span overlaps [to_beat(b, off), to_beat(b + 1, off)) by > 1e-6
        role, why, by_name = classify(t, notes, group_name(t, root))
        on, off_reason = alsxml.is_on(t, root)
    if no track has any enabled clip: raise AlignRefusal("no_clips", …)
    blocks: for b0 in range(0, n, 16): size = min(16, n - b0); a track plays if it is on and
        bars[b0:b0+size].count("1") >= ceil(cfg.LAYER_MIN_SHARE * size)
        section = the section containing b0; budget per D9 (None for a kind with no budget)
    set_end_bar = min(last enabled clip end, first locator whose name contains "archive" or equals "end"
                      (case-insensitive)) expressed in mix bars
    alignment = _agreement(drum tracks' bars, song_map.get("kick_bars"))             # D6
```
A track with no enabled clips inside the mix range is still listed (`bars` all zero).

**4. `layer_checks.py`.** Three rows built with `checks._row` (import it; do not copy). `layers_busy` only
when `song.is_trance`; the other two when `song.genre` (lowercased) contains one of `LAYER_CLUB_GENRES`.
A row with missing inputs is not emitted: no drums-role track → no `layers_nonstop`; fewer than 3 blocks
between the edges → no `layers_contrast`; no block with a budget → no `layers_busy`. `approx=True` on all
three when any counted track has `by_name`. Wording exactly as in the table under "What".

**5. `parts_rules.py` + `rules.py`.**
```python
def _usable(song_map):  L = song_map.get("layers") or {}
    return L if L.get("status") == "ok" and (L.get("alignment") or {}).get("ok") else None

def _playing(L, a, bars, roles):     # track ids that play in mix bars [a, a+bars) by the D7 rule, on tracks only

def parts_soft(song_map, items) -> list[Finding]:
    L = _usable(song_map)
    if L is None: return []                                    # mix-only: nothing, ever
    mine  = _findings(song_map, L, items)
    theirs = {f.key for f in _findings(song_map, L, original_order(song_map))}
    return [f for f in mine if f.key not in theirs]            # D10

def _findings(song_map, L, items):
    pieces = rules._pieces(song_map, items); runs = rules._drop_runs(pieces)
    # layer_budget: per piece, n = len(_playing(melodic)); budget = FINAL if the piece is in the last drop
    #   run else LAYER_BUDGET.get(kind); if budget and n > budget + LAYER_BUSY_MARGIN ->
    #   Finding("layer_budget", "soft", section, msg, {"parts": n, "budget": budget}, tag=f"{section}:{budget}")
    # parts_change: at every piece boundary that is NOT contiguous in the source
    #   (prev.src_end != next.src_start): before = playing in the last min(16, bars) bars of prev,
    #   after = first min(16, bars) of next, roles melodic + bass + drums; changed = len(before ^ after);
    #   limit = max(PARTS_CHANGE_FLOOR, biggest change at any section boundary of the original);
    #   if changed > limit -> Finding("parts_change", "soft", next.section, msg,
    #       {"changed": changed, "limit": limit, "started": [...names], "stopped": [...]}, tag=str(dst_bar))
    # part_left_out: for each on melodic/bass track that plays in >= 16 bars of the original and in no
    #   piece of the proposal -> Finding("part_left_out", "soft", None, msg, {"track": id}, tag=id)
```
In `rules.soft_breaks`, append `parts_soft(song_map, items)` at the end. Replace the `PARTS_RULES_TODO`
docstring paragraph with what is now evaluated and what is still not (one part per family, the
second-lead rule, "ask before switching off the newest parts": they need user tags or part switches).
Names in messages come from `layers.tracks[*].name` (+ "(track 29)" when a name repeats).

**6. Analysis tests** (`als_fixture.py`: a builder that writes a gzipped set to tmp with: tempo 138 as a
one-event master envelope; 4/4; one group that is on and one that is off; MIDI tracks: a one-pitch Simpler,
a Drum Rack track, a low-note synth, a 12-pitch plugin synth with a LOOPED 4-bar clip stretched over 32
bars, one track inside the off group, one with only a disabled clip, one with only muted notes; one audio
track named "Vox" and one named "Riser FX" with clips; locators incl. `End`. Keep every element the export
PRP's exporter will need out of scope here, but put the builder in a shape it can extend.)
- expected: counts per block equal hand-computed values; looped clip sounds across all 32 bars;
  `offset_bars=8` moves every count 8 bars; role + why per track; `counted`/`total`.
- edge: section not on the 16 grid; last block shorter than 16; a note held across a block edge sounds in
  both; set shorter than the mix (trailing blocks read 0 and alignment reports `set_end_bar`); a track
  with repeated name; no drums track → alignment not checked, no `layers_nonstop` row.
- failure: tempo 144 vs map 138; a two-value tempo envelope inside the range; 3/4; no arrangement clips;
  truncated gzip; XML over `max_bytes` (tiny cap passed in) → each returns `unavailable` + exact sentence,
  the returned map's `checks` are unchanged.
- rules: map without `layers` → `check_rules` equals the pre-change output (assert on the existing
  fixtures); budget fires only when a busy section loses its final-drop role; `parts_change` fires at a new
  join and not for the identity order; `part_left_out` names the track; alignment not ok → no part findings.
- checks: each row green and yellow with the exact strings; trance-only gating; `approx` set by `by_name`.

**7. Worker.**
- `prep_inputs.py`: `PrepInputs.als_file_path` (= `version.als_file_path`) and `als_offset_bars`
  (= int from `prep.user_edits["als_offset_bars"]` when it is an int 0..64, else None).
- `arrange_actor._build_song_map`: after `prepare_song_map` succeeds and before `json_safe`:
```python
if inputs.als_file_path and hasattr(aa, "add_layer_map"):
    als_fetched = None
    try:
        als_path, als_fetched = object_store.resolve_local(inputs.als_file_path, LOCAL_ROOT)
        if Path(als_path).exists():
            song_map = aa.add_layer_map(song_map, als_path, offset_bars=inputs.als_offset_bars)
    except Exception:                       # never fail the prep for the bonus tier
        logger.exception("prepare_arrangement: layer map failed for %s", inputs.version_id)
    finally:
        object_store.cleanup_local(als_fetched)
```
- `context.py::song_map_context`: when `_usable` layers exist, each section dict gains
  `"parts": {"melodic": m, "bass": b, "drums": d}` (the maximum over the blocks starting in it) and the
  header line gains "; `parts` = tracks playing per section, counted from the user's Ableton set". Without
  layers the text is byte-identical (test asserts it against the current fixture output).
- Tests: `make_fake_aa` gets `add_layer_map` recording its calls; prepare tests: called with the offset
  when an .als exists, not called without one, an exception inside it still stores a `ready` map.

**8. BFF.** No migration, no new route, no GuestGuard change.
- `PostPrepEdits`: `alsOffsetBars` (int 0..64, or null to clear) → `edits["als_offset_bars"]`,
  `reprep = true`; `Invalid("This version has no Ableton set.")` when `AlsFilePath` is empty (the version
  is already loaded by `ArrangeAccess.VersionAsync`; make sure the property is selected).
- `Prepare` / `EnsurePrepAsync`: a `ready` row is reset and re-enqueued when `prep.PrepVersion < 3` and the
  version has an .als (`const int LayersPrepVersion = 3`). Only on the explicit POST (never on the polled
  session GET, same reason as the existing `resetFailed` rule). One re-prep sets `prep_version` to 3
  whatever the layer outcome, so it cannot loop.
- `UploadAls` and the presigned attach: when `shouldAnalyze` is false and a prep row exists in `ready` or
  `failed`, reset it to pending and call `ArrangeEndpoints.EnqueuePrepareAsync` (tracked entity). When an
  analysis is dispatched, do nothing: the analysis's Phase D re-prepares.
- Tests (`ArrangeLayerMapTests.cs`, pattern: `ArrangeTestKit` + the fake queue): offset stored + re-prep
  enqueued; 400 without an .als; 400 out of range; busy 409 while pending; stale ready row re-prepared by
  POST prepare and left alone by GET; .als attach with `analyze=false` enqueues one prep; guest is refused
  on prep-edits (existing guard; assert, don't edit `GuestGuardInventoryTests`).

**9. Frontend.**
- `layer-map-helpers.ts` (pure): `layerState(map)` → `'none' | 'refresh' | 'unavailable' | 'doubt' | 'ready'`
  (`refresh` = capability has als, no `layers`, `prep_version < 3`); `cellText`, `cellTracks(block, tracks)`,
  `roleLabel`, `trackRows(layers)` (sorted: counted roles first, then Not sure, then Switched off),
  `flaggedBlocks(layers)` (reads each block's `over` flag set by the worker; no threshold on the client).
- `LayerStrip.tsx`: a flex row inside the existing `.stripInner`, each cell `style={{ flex: `${bars} 1 0` }}`
  (dynamic value, allowed), two mono numbers, yellow outline when `over`, a button per cell opening a
  Radix Popover with the names. Keyboard reachable. `LayerTracks.tsx`: the `<details>` table.
- `StructureCard.tsx`: render by `layerState`; in `refresh` and `canPrepare`, POST `/arrange/prepare` once
  (a ref guard like `prepareFired`) and show "Reading your Ableton set…". The bar field uses
  `useSetAlsOffset(versionId)` (POST prep-edits `{alsOffsetBars: n - 1}`, then set the map query data from
  the response: never-stale rule) and only renders when `useArrangeEnabled()` is true.
- `structure-card-helpers.ts`: add the three ids to `GENRE_NEUTRAL_CHECKS`; `flaggedSectionIds` adds the
  sections of `over` blocks.
- Tests: helpers (each state, sort order, popover text); `LayerStrip` (numbers, outline, popover names);
  `StructureCard` (no `layers` → DOM identical to today's snapshot; unavailable sentence; doubt notice
  with and without the field; refresh fires prepare once).

**10. Real-set check + docs.**
- Script `output/arrange/<date>_layer-map/check.py`: run `add_layer_map` on the two dev sets (with a song
  map built from each version's mix, or a stub map with the measured bars/tempo) and print the block table
  and the track roles. Compare with the table in this PRP: every block within ±1, and every drum track of
  the first set classified Drums. Record differences in a "Post-execution" note here.
- **Owner check (required):** (a) the dev song's report: do the roles in "Tracks counted" look right, and
  do the busy bars match what is heard; (b) the set the source project logged as "kick non-stop 17–272"
  (`D:/OneDrive/Music/Projects/Ableton/Ableton Projects/46 Project/46-1-14_47_16_12.als`): the Drums row
  must be yellow with those bars; (c) the set logged at 14 melodic parts in its final lift (51_2_i, if
  still on disk): the Layers row must name that section; (d) one Live 10 set: it either reads sensibly or
  shows the "Couldn't read" line. Adjust `check_config.py` values from what is seen, then re-run.
- CLAUDE.md, Arrange section, one bullet: layer map lives in `song_map.layers` (PREP_VERSION 3), built by
  the prep from the .als, thresholds in `check_config.py`, part rules in `parts_rules.py`.

### Integration Points

```yaml
DATABASE: none (song_map jsonb gains a key; user_edits gains als_offset_bars)
QUEUES:   none new; work rides prepare_arrangement on `arrange` (one thread; time limit unchanged, 600 s)
STORAGE:  none new; reads audio/als/{versionId}/project.als through object_store.resolve_local
GUESTS:   no new route. prep-edits stays closed to guests. A guest sees the strip only if the demo version's
          stored map has `layers` (the demo snapshot is not regenerated by this PRP).
COST:     no LLM call, no credits. About 1–3 s CPU and one parse of the set (32 MB XML on the dev sets).
PRP arrange-als-export.md: shares alsxml.py (additive edits), als_align.py (D3/D4 helpers) and
          tests/arrange/als_fixture.py. Whichever is built second extends, never forks. Its bar field
          should default to `user_edits.als_offset_bars + 1` when that is set (one line there).
```

## Validation Loop

```powershell
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'
# 1 syntax & style
& $py -m ruff check components/analysis/src/audio_analysis/arrange components/worker/app
& $py -m mypy components/worker/app --ignore-missing-imports
# 2 unit
& $py -m pytest -q components/analysis/tests/arrange
& $py -m pytest -q components/worker/tests/arrange
cd components/bff; dotnet build; dotnet test --filter "FullyQualifiedName~Arrange|FullyQualifiedName~GuestGuard"
cd ../frontend-spectr-v2; npx tsc -b; npm run lint
npx vitest run src/features/results/__tests__/LayerStrip.test.tsx src/features/results/__tests__/layer-map-helpers.test.ts src/features/results/__tests__/StructureCard.test.tsx src/features/arrange
# 3 dev loop, then checkpoint
cd ../..; $env:SPECTR_PYTHON = $py; ./scripts/test-changed.ps1
./scripts/test-changed.ps1 -Full
```

Live pass: start the stack per `docs/STARTUP.md`, open a version of the dev song that has an .als →
Track Info → Structure. Expect "Reading your Ableton set…" once, then the strip. Change "My bounce starts
at bar" to 9 and back; the counts shift and return. Upload the same .als again from the song page and
confirm the map's `updatedAt` moves. Open a mix-only song: the card is unchanged.

## Final validation Checklist

- [ ] Mix-only map, rules and Arranger context byte-identical apart from `prep_version`
- [ ] Goldens untouched (`git diff --stat` shows nothing under `phases/`, `pipeline.py`, golden fixtures)
- [ ] All new thresholds are in `check_config.py`; none in `layer_*.py`, `parts_rules.py` or the frontend
- [ ] Every user-facing sentence matches this PRP and is asserted in a test
- [ ] No red, no score, no grade; every yellow note carries its count
- [ ] Unknown and switched-off tracks never reach a count, a budget or a rule
- [ ] Owner check done and recorded; thresholds adjusted if needed
- [ ] `./scripts/test-changed.ps1 -Full` green; CLAUDE.md bullet added

## Anti-Patterns to Avoid

- Don't port `DRUM_NAMES` or any exact-name list; the hint words are hints and are marked `by_name`.
- Don't use `als/als_parser.py` for timing, and don't "fix" it here: phase 8 output must not move.
- Don't put the layer map in `run_pipeline` or `final_json`.
- Don't fail or delay the song map because the set couldn't be read.
- Don't judge a block when alignment is doubtful, a role is unknown, or the genre has no budget.
- Don't turn the part rules into hard rules, and don't report what the original already does.
- Don't word a note as an order ("remove two parts"); say what was counted and what is usual.
- Don't guess which track is the lead.
- Don't write to the set. This feature only reads.

## Out of scope

- Switching parts on or off per section, parts lanes on the Arrange page, per-track changes in the exported
  set (the later parts-lanes PRP; `als_switch_off.py` is its model).
- One part per family, a second lead only in a drop with energy ≥ 0.8, "every part keeps a feature spot"
  beyond the simple `part_left_out` note: they need the user to tag parts.
- Hand-correcting a track's role (O6). Reading audio content of clips. Session-view clips. Automation of
  the track activator. Stems-only versions (no set to read).
- A layer strip on the Arrange page itself, and layers in the DAW plan.
- Regenerating the guest demo snapshot so the demo shows layers.
- Calibrating budgets per genre beyond the single trance scale.

## Risks

- Thresholds rest on two versions of one song by one producer. They are in config and marked provisional;
  the owner check is the gate. Other producers' sets (audio-heavy, one big Drum Rack, resampled bounces)
  will show many "Not sure" tracks: the strip stays honest but thin.
- `kind_guess` drives the budget. A breakdown read as a groove gets the wrong budget; the note says "reads
  as" and the margin softens it, but it can still be wrong.
- The D6 mismatch check is new and unmeasured. If correct alignments read under 0.9 on the dev sets, tune
  `LAYER_ALIGN_MIN` or compare against the single drums track that fits best before shipping.
- Parsing an uploaded set inside the arrange worker's process (the export PRP makes the same choice). The
  150 MB cap bounds it; phase 8's spawned-child isolation is the stronger pattern if this ever bites.

## Confidence

**7/10** for one-pass success. The reading code is a small port onto a module that already exists, the
storage needs no migration, and the frontend sits inside one card. What holds it at 7: the synthetic
fixture must match Live's XML closely enough to be meaningful, three files are shared with a PRP another
session is building, and the thresholds can only be settled by the owner looking at real sets.
