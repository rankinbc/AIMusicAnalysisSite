name: "Chords, progression and DJ key (Camelot) from a plain mix"
description: |
  Read the chord progression from the mix (one chord per bar or per two bars, as roman numerals and chord
  names), name the progressions the song repeats, settle the key including the relative major/minor tie,
  and show the DJ key (Camelot) with the keys it mixes with. Then tell the Arranger how long the chord
  cycle is so it cuts on whole cycles. Runs in the Arrange prep (no pipeline change, no goldens).
  Port of TranceGen `server/hum2trance/references/quick.py` (chord reading only) and `web/src/ui/camelot.ts`.

---

Status: DRAFT, written 2026-12-02. Not approved for build.

## Goal

A producer uploads a plain mix. In the report's Track Info tab the Structure card gains a **Harmony**
block: the chords the song repeats ("Am – F – C – G, two bars each, repeats every 8 bars"), the DJ key
("8A") with the keys it mixes with, and an honest note when the chords could not be read. The Arranger
reads the same numbers and prefers cuts on whole chord cycles; the coach can talk about the progression.

## Why

- Both source projects log the same lesson (TranceGen `docs/ableton-integration.md` lines 105 and 261):
  moving a part by 8 or 16 bars when the chord cycle is 32 bars put 24 pieces over the wrong chords. A
  second log entry says one song needed 8-bar blocks because its bass changes every 8 to 32 bars. So the
  cycle length is a per-song measurement, not a constant.
- SPECTR already measures a cycle from the bass (`arrange/cycle.py`), but on the reference song it read 1
  bar and fell back to 8 (the file's own docstring). Chords are a second, independent reading of the same
  thing, and they are useful to show on their own.
- The key readout today is a pitch class plus a major/minor guess at that pitch (`phase1.key_estimate`).
  It cannot tell A minor from C major by design. DJs and producers both want that tie settled.
- Product rules: additive only, no score, works on the mix alone, estimates are labelled as estimates.

## What already exists (verified in code, 2026-12-02) — scope is built around this

| Thing | Where | What it does today |
|---|---|---|
| `detected_key`, `key_detection_confidence`, `key_estimate {key, mode, confidence, second_key, second_mode, profile_corrs[24]}` | `analysis/.../phases/phase1_universal.py` 57-95, 430-445 | `key` is the loudest pitch class of the mean `chroma_cqt` (not the best Krumhansl key); `mode` compares the major and minor profile at that pitch only. Already shipped from `PRPs/surface-latent-analysis-datapoints.md` item 1. **Not touched here.** |
| Key in the song map | `worker/app/arrange_lib/prep_inputs.py::key_name` → `song.key` ("A min") | Passed into `prepare_song_map(key=…)`; shown in the Arrange top bar via `keyText()` ("A minor"). **Not changed.** |
| Bass cycle | `analysis/.../arrange/cycle.py` | Shortest period in `(1,2,4,8,16,32)` bars at which bass chroma repeats (`CLOSE 0.03`); under 4 bars or spread under 0.02 → fallback 8. Writes `song.cycle_bars`, `song.cycle_source`. |
| Unit rule | `songmap.py` line 115, `ops.normalize_order` | `unit_bars` = bass cycle if detected and ≥ 4, else 8. Every piece offset and length must be a multiple of it (or run to the section end). Hard for the Arranger and snapped in the UI. **So "whole cycles" is already enforced whenever the bass cycle is detected.** |
| Landing-spot rule | `ops.normalize_order(require_cycle_shift=False)` | Off on purpose: in mix-only the whole mix moves, bass included, so where a piece lands is free. |
| Per-bar chroma | `arrange/features.py::bar_features` → `feats.chroma` (bars × 12, `chroma_stft`, `tuning=0.0`, 22.05 kHz) | Already computed in every prep. The chord reader needs nothing else from the audio. |
| Tempo and downbeat | `arrange/grid.py` (`coarse_tempo` comb to 64 beats, kick line fit, `_downbeat_phase` = where the bass changes most) | Same ideas as quick.py's `comb_tempo` and `_bar_phase`, already ported from TranceGen splice. |
| Key clash at a join | `join_score.py` `chroma_dist` | Measures the actual harmonic jump at each rendered join. |
| There is **no** chord, roman numeral or Camelot code anywhere in SPECTR | grep of `components/` | New in this PRP. |

## Decisions taken (ASSUMED — reversible)

| # | Decision |
|---|---|
| D1 | **Runs in the Arrange prep**, as `audio_analysis/arrange/chords.py`, writing one new song-map key `chords`. `PREP_VERSION` 2 → 3. `run_pipeline` and its golden snapshots are untouched. Reason: chords need a bar grid, and the grid lives in the prep. |
| D2 | **Port only the chord reading**: `key_from_pcs`, `_best_chord`/`chord_for`, `_cycles`, `progressions_from`, `_window_scores`, `_pick_phase`, `_chord_bars`, `_read_chords`, `_openings`, `_settle_key`, `_relative`, and the small parts of `producer/harmony.py` they call (`chord`, `chord_name`). **Not ported**: `comb_tempo`, `_bar_phase`, `fold_tempo`, `cut_sections`, `analyse_audio`, `analyse_notes`, `apply` — the grid, downbeat and sections already exist and are better here (kick-fit). |
| D3 | The grid never moves. quick.py shifts the downbeat by a bar when two-bar windows fit better from bar 1 (`_pick_phase`); here that becomes `chords.phase_bars` (0 or 1): the chord windows start at that bar, the sections and cut list stay where they are. |
| D4 | `song.key`, `song.unit_bars`, `song.cycle_bars`, `phase1.*` keep their values. The chord key is a second reading stored beside them and reconciled on screen (see "Two key readings"). |
| D5 | Chord cycle and the Arranger: a new **soft** rule `chord_cycle` plus one edit-rule line in the prompt. Not a hard rule, and `unit_bars` is not raised. Reasons: a failed hard rule after one retry costs the user the whole proposal (`arranger_actor._unsatisfied_text`), the reading is an estimate, and a 32-bar hard unit would make most sections all-or-nothing (the "needed 8-bar blocks" lesson). Owner decision O1. |
| D6 | Progressions are named **1, 2, 3, 4** on screen ("Progression 1"), stored as `"P1"`…`"P4"`. The source names them A, B, …, but SPECTR's sections are already called A, B, … and "section A plays A" is unreadable. Owner decision O3. |
| D7 | Note names use sharps (`A#`, `A#m`), matching the existing key readout. The source spells flat keys with flats; not ported. |
| D8 | Camelot table lives twice, once in Python (song map, coach, Arranger) and once in TypeScript (the Track Info key readout, which reads `phase1` and works on reports that have no prep). One shared 24-row fixture is asserted in both test suites. |
| D9 | No backfill. Maps built before v3 have no `chords`; every reader treats a missing key as "not read yet" and shows nothing. Same precedent as `kick_bars` in v2. |
| D10 | No BFF, EF or migration change. `song_map` is jsonb passed through by `ArrangeProjection.OverlaySongMap`. No new endpoint, nothing new for guests, no new stored file, no LLM call. Cost: a few milliseconds of numpy per prep. |

## What (user-visible behaviour)

### A. Structure card → new "Harmony" block (Track Info tab, under the section strip, above the checks)

Shown only when the map is ready and has `chords`. No green or yellow dots here: these are readings, not checks.

- **Clear read** (`level: "clear"`):
  - Row "Chords": `Am – F – C – G` and under it in mono `i – VI – III – VII · 2 bars each · repeats every 8 bars`.
  - If the song has more than one progression: one row each, "Progression 1 · played 14 times",
    "Progression 2 · played 6 times" (at most 4).
  - A progression that is one chord held reads `Am (held)`.
  - Foot line of the block: `read from the mix as plain three-note chords · an estimate`.
- **Rough read** (`level: "rough"`): the same rows, each chord line prefixed `≈`, and the block title
  reads `Harmony · rough read`. Foot line: `this mix is dense, so some chords may be off · check by ear`.
- **Unclear** (`level: "unclear"`): one line, `Couldn't read the chords clearly in this mix.` No chords,
  no progression. The DJ key row below still shows if the report has a key.
- **No chords at all** (silence, drums only, no tonal centre): the block is not rendered.
- **Old map without `chords`**: the block is not rendered.

### B. DJ key row (in the Harmony block, and next to the key in two existing places)

- Harmony block row "DJ key": `8A` then `mixes smoothly with 7A, 9A and 8B`.
  Tooltip on each code names the key: `7A · D minor`.
- Track Info facts row, the existing Key stat: the sub-line gains the code, e.g. `82% · alt C major · 8A`.
  Hidden when the key confidence is under 0.5 (the same line the `key_detection_low_confidence` rule uses)
  or when there is no mode.
- Arrange top bar facts line: `138 BPM · A minor · 8A · 8-bar cycle`.

### C. Two key readings — never contradict silently

The report's key (`phase1.key_estimate`) and the chord key are computed differently. The Harmony block
compares them (`chords.key_agreement`):

| Case | What is shown |
|---|---|
| `same` | Nothing extra. One key, one code. |
| `relative` (A minor vs C major: same notes) | Row "Key": `Reads as A minor. The key readout above says C major. They use the same notes; the chord that opens most cycles is Am.` DJ key row shows both codes: `8A (or 8B, same notes)`. |
| `different` | Row "Key": `Two readings disagree: the key readout says F minor, the chords point to C minor. Trust your ears.` The DJ key row shows the report key's code only, no "mixes smoothly with" list. |
| `no_report_key` | The chord key is shown as the key, prefixed `≈`. |
| chord level `unclear` | The chord key is not shown at all; the report key stands alone. |

The existing Key stat and the Arrange top bar keep showing the report key in every case. A follow-up may
let the chord key replace it once it has been checked on real tracks (out of scope, O2).

### D. Arrange

- The Arranger's song map gains the progressions, which progression each section plays, and the chord
  cycle length. Its edit rules gain one line (see Task 6).
- A proposal piece that starts or ends inside a chord cycle gets a soft note on the proposal card, in the
  existing rule line style: `B is entered 8 bars into its 16-bar chord cycle, so it starts on F, not Am.`
- Manual edits get the same note and are never blocked.

### E. Coach

When a ready prep with a clear or rough chord read exists, the coach's context gets a small `harmony`
block and may say things like "the progression reads as Am – F – C – G". It is told the reading is an
estimate from the mix and to say "reads as", not "is".

### Success Criteria

- [ ] `read_chords` on the ported synthetic song (sine triads + kick, i VI III VII in A minor, 2 bars per
      chord) returns progression `["i","VI","III","VII"]`, `bars_per_chord == 2`, key A minor, level `clear`.
- [ ] The same song at 1 bar per chord returns `bars_per_chord == 1` and `cycle_bars == 4`.
- [ ] A I–V–vi–IV song in C major reads as C major, not A minor (relative tie settled by cycle openings).
- [ ] Noise, silence and a drums-only track return `None` or level `unclear`; nothing raises.
- [ ] `prepare_song_map` output has `chords`; every pre-existing key and value in the map is unchanged for
      the `three_map` fixture except `prep_version`.
- [ ] `camelot("A","minor") == "8A"`, `camelot("C","major") == "8B"`; all 24 rows match in Python and TS.
- [ ] `check_rules` returns a soft `chord_cycle` finding for a mid-cycle piece when the level is clear and
      returns none when `chords` is missing, rough or unclear.
- [ ] The Arranger context contains the chord cycle line only when the level is clear.
- [ ] Harmony block renders the five states above; the facts row and top bar show the code.
- [ ] The coach bundle has `harmony` only when a clear or rough read exists.

## All Needed Context

### Documentation & References

```yaml
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\references\quick.py
  why: the source. Port the functions listed in D2 with their constants (below). 411 lines.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\producer\harmony.py   # lines 1-52
  why: chord(roman, key) and chord_name. Minor-key V is forced major (root = tonic + 7). Diminished = (0,3,6).
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\transcribe\cleanup.py  # lines 22-25, 438-441
  why: MINOR=(0,2,3,5,7,8,10), MAJOR=(0,2,4,5,7,9,11), KS_MAJOR/KS_MINOR, MAJOR_MARGIN=0.1.
- file: C:\Users\badmin\projects\TranceGen\server\tests\test_ref_quick.py
  why: 203 lines; the tests to port (synth_song, chords, progressions, quiet windows, chord rhythm).
- file: C:\Users\badmin\projects\TranceGen\web\src\ui\camelot.ts
  why: the 11-line Camelot table to port to Python and TS.
- file: components/analysis/src/audio_analysis/arrange/songmap.py
  why: prepare_song_map; where chords.read_chords is called and PREP_VERSION is bumped.
- file: components/analysis/src/audio_analysis/arrange/features.py
  why: BarFeatures.chroma / .rms_db are the inputs. Do not add a second STFT.
- file: components/analysis/src/audio_analysis/arrange/cycle.py
  why: the pattern to mirror (pure function on a (bars,12) array, constants at top, fallback with a source tag).
- file: components/analysis/src/audio_analysis/arrange/rules.py
  why: soft_breaks is where chord_cycle goes; Finding shape; _pieces helper.
- file: components/analysis/src/audio_analysis/arrange/ops.py
  why: the unit rule and its exemption (a piece may run to its section's end). chord_cycle uses the same exemption.
- file: components/analysis/tests/arrange/{synth.py,conftest.py,test_cycle.py,test_rules.py}
  why: test patterns. conftest.build_map builds a song map by hand; make_track builds audio.
- file: components/worker/app/arrange_lib/context.py
  why: song_map_context payload and _edit_rules — the Arranger's only view of the song.
- file: components/worker/prompts/arrange/Arranger.md
  why: frontmatter version 1.1.0; "Phrases are 8 and 16 bars" paragraph gets one sentence.
- file: components/worker/app/coach_lib/context.py  and  components/worker/app/coach_actor.py (~line 554)
  why: build_context_bundle is pure; the actor's Phase A loads its inputs. Add harmony the same way.
- file: components/frontend-spectr-v2/src/features/results/{StructureCard.tsx,structure-card-helpers.ts,StructureCard.module.css}
  why: where the Harmony block mounts; helpers stay pure and tested.
- file: components/frontend-spectr-v2/src/features/results/TrackInfoTab.tsx  # lines 205-255 only (file is 800+ lines)
  why: the Key stat sub-line.
- file: components/frontend-spectr-v2/src/features/arrange/{types.ts,ArrangeTopBar.tsx,sectionKinds.ts,ProposalCard.tsx}
  why: SongMap type (add optional chords), facts line (line 57), keyText, rule line rendering (line 138).
- file: components/bff/src/Spectr.Bff/Services/ArrangeProjection.cs  # OverlaySongMap
  why: confirm unknown song-map keys pass through; one test added, no code change expected.
```

### Source constants to carry over (quoted from quick.py)

```python
BARS_PER_CHORD = 2      # the chord window, unless one bar fits the song clearly better
ONE_BAR_GAIN = 0.01     # mean triad fit one-bar windows must add over two-bar ones ...
PAIRS_ALIKE = 0.5       # ... and at most this share of two-bar pairs may read as one chord in both bars
CHORDS_PER_CYCLE = 4
CLOSE_KEYS = 0.2        # minor and relative major this close in K-S correlation are told apart by chords
MAX_PROGRESSIONS = 4
QUIET = 1e-4            # chroma below this is silence: no key, no chord
CHORD_CHOICES = {"minor": ["i","iio","III","iv","v","V","VI","VII"], "major": ["I","ii","iii","IV","V","vi","viio"]}
# triad template weights: root 1.0, third 0.8, fifth 0.8; score = cosine(unit chroma, unit template)
# MAJOR_MARGIN = 0.1: a key is named major only if the major profile beats the relative minor by this much
```

### How the source was validated (read from its tests, be honest about it)

- `test_ref_quick.py` is **synthetic only**: its docstring says "synthetic songs whose tempo, key, chords
  and sections are known". Audio is sine triads at 0.08 amplitude plus a kick on every beat, 32 bars.
- One group of tests is headed "chord rhythm (a real song read as one repeated chord per cycle)": a real
  track exposed the fixed two-bar window, and `_chord_bars` was added. That is the only trace of real audio.
- So nothing in the source shows how the reading behaves on a dense mastered mix. The confidence levels
  in this PRP exist because of that, and their thresholds are provisional until Task 9 runs on real tracks.

### Known Gotchas

```python
# quick.py's cycle is ALWAYS four chord windows: 4 or 8 bars. It can never report 16 or 32.
#   The 32-bar cycle in the logs came from the bass (TranceGen splice/cycle.py, already ported as cycle.py).
#   Longer repeats here come from a NEW small step, period_bars (Task 2), not from the port.
# The "wrong chords" failure in the logs was a PART moved against a bass that stayed put. In SPECTR
#   mix-only the whole mix moves (ops.py docstring), so a piece never plays over foreign chords. What can
#   go wrong is a piece that starts mid-progression. That is why the rule is about offset and length inside
#   the section, and why it is soft.
# feats.chroma is a per-bar MEAN of chroma_stft columns (each column max-normalised by librosa), so its
#   values are not comparable to the source's QUIET=1e-4 after its rms gate. Gate quiet bars on level:
#   a bar whose rms_db is more than QUIET_DB (provisional 40) below the song's loudest bar gets a zero row.
# Section dicts are a frozen wire shape (models.Section.to_dict). Do not add fields to them; put the
#   section → progression map inside `chords.sections`.
# Cycles are counted on the absolute grid from phase_bars, not from each section start (source behaviour,
#   tested: a quiet stretch must not shift later cycles). A song whose intro is 12 bars will read shifted
#   cycles after it. period/phase search per section is a follow-up, not here.
# persist.json_safe runs on the map: use plain floats, ints, lists, dicts. No numpy scalars, no tuples as keys.
# apply_overlay deep-copies the map; chords needs no overlay (section renames do not touch it).
# The Arranger context block is prompt-cached per prep. Adding keys changes it once per re-prep; fine.
# Bump the Arranger.md frontmatter version when its text changes (1.1.0 -> 1.2.0) and grep the worker
#   tests for a pinned version before running them.
# Results page: `.rdx *` resets margin/padding of CSS-module children. Follow StructureCard.module.css,
#   which already lives inside ReportView, for any new class.
# TypeScript: `chords?` must be optional on SongMap; existing fixtures have prep_version 1 and no chords.
# numpy<2 pin; no new dependency. Only numpy is imported by chords.py (no librosa).
```

## Data contract

```jsonc
// song_map.chords (absent on maps before prep_version 3; null when there is nothing tonal to read)
{
  "level": "clear",              // clear | rough | unclear
  "fit": 0.86,                   // mean triad fit of the non-quiet windows, 0-1
  "repeat_share": 0.75,          // share of complete cycles that belong to a progression played >= 2 times
  "cycles": 24,                  // complete cycles read
  "bars_per_chord": 2,           // 1 or 2
  "phase_bars": 0,               // 0 or 1: the bar the chord windows start on
  "cycle_bars": 8,               // bars_per_chord * 4; null when the top progression is one held chord
  "period_bars": 8,              // 8 | 16 | 32 ... the repeat length of the progression sequence; >= cycle_bars
  "key": {"tonic": "A", "mode": "minor", "corr": 0.81, "camelot": "8A", "compatible": ["7A", "9A", "8B"]},
  "report_key": {"tonic": "C", "mode": "major", "camelot": "8B"},      // parsed from song.key; null if none
  "key_agreement": "relative",   // same | relative | different | no_report_key
  "progressions": [              // most played first, at most 4; omitted when level is unclear
    {"name": "P1", "romans": ["i","VI","III","VII"], "names": ["Am","F","C","G"], "times": 18}
  ],
  "windows": [{"bar": 0, "roman": "i", "name": "Am"}],   // one per chord window; omitted when unclear
  "cycle_names": ["P1", "P1", null, "P2"],               // one per cycle from phase_bars
  "sections": {"A": null, "B": "P1", "C": "P2"}          // most common progression starting inside each section
}
// song gains ONE additive key:
"chord_cycle_bars": 16   // period_bars when level == "clear", else null. The only number the rule and prompt read.
```

Camelot (from camelot.ts): minor `G#`1A `D#`2A `A#`3A `F`4A `C`5A `G`6A `D`7A `A`8A `E`9A `B`10A `F#`11A
`C#`12A; major `B`1B `F#`2B `C#`3B `G#`4B `D#`5B `A#`6B `F`7B `C`8B `G`9B `D`10B `A`11B `E`12B.
Compatible = the same number with the other letter, and the numbers one below and one above with the same
letter (12 wraps to 1). Listed as `[n-1, n+1, other letter]`.

## Implementation Blueprint

### Desired tree (★ new)

```
components/analysis/src/audio_analysis/arrange/
  chords.py ★        # the port: key ranking, triad fit, chord rhythm, cycles, settle, level, period (< 300 lines)
  camelot.py ★       # table, camelot(tonic, mode), compatible(code), parse_key("A min")
  songmap.py         # call chords.read_chords, add song.chord_cycle_bars, PREP_VERSION = 3
  rules.py           # soft chord_cycle finding
  check_config.py    # chord thresholds (provisional) next to the other tunables
components/analysis/tests/arrange/
  test_chords.py ★   test_camelot.py ★   camelot_table.json ★ (24 rows, shared fixture)
  test_rules.py      test_songmap.py     # additions
components/worker/app/arrange_lib/context.py      # chords in the payload + one edit-rule line
components/worker/prompts/arrange/Arranger.md     # one sentence; version 1.2.0
components/worker/app/coach_lib/context.py        # harmony kwarg
components/worker/app/coach_actor.py              # load the ready prep's chords in Phase A
components/worker/tests/arrange/test_context.py   components/worker/tests/test_coach_context.py   # additions
components/bff/tests/Spectr.Bff.Tests/ArrangeMapTests.cs   # chords passes through GET …/arrange/map
components/frontend-spectr-v2/src/features/arrange/
  camelot.ts ★  __tests__/camelot.test.ts ★   types.ts   ArrangeTopBar.tsx
components/frontend-spectr-v2/src/features/results/
  HarmonyBlock.tsx ★  harmony-helpers.ts ★  __tests__/harmony-helpers.test.ts ★  __tests__/HarmonyBlock.test.tsx ★
  StructureCard.tsx   StructureCard.module.css   TrackInfoTab.tsx (Key stat sub-line only)
CLAUDE.md             # Arrange section: one bullet (PREP_VERSION 3, chords, soft chord_cycle)
```

### Ordered tasks

**Task 1 — `camelot.py` + shared table.** `camelot(tonic, mode) -> str | None` (flat spellings accepted
through the same ENHARMONIC map as the source; `None` for anything that is not a note), `compatible(code)
-> list[str]`, `parse_key("A min" | "A maj" | "A") -> (tonic, mode | None)`. Tests read
`camelot_table.json`.

**Task 2 — `chords.py`.** Pure numpy, input `(chroma: (bars,12), rms_db: (bars,), report_key: str | None)`.

```python
def read_chords(chroma, rms_db, report_key=None) -> dict | None:
    chroma = gate_quiet(chroma, rms_db)                 # rows more than QUIET_DB under the loudest bar -> 0
    cands = key_from_pcs(chroma.sum(axis=0))            # K-S, minor unless major wins by MAJOR_MARGIN; [] if flat
    if not cands: return None
    phase = _pick_phase(chroma, cands[0])               # 0 or 1; slice chroma[phase:], do NOT touch the grid
    bars = _chord_bars(chroma, cands[0])                # 1 or 2 (ONE_BAR_GAIN, PAIRS_ALIKE)
    keys, found = _settle_key(chroma, cands, bars)      # relative tie by cycle openings when within CLOSE_KEYS
    progs, cycle_names = progressions_from(found)       # names P1..P4 instead of A..D
    fit = mean(_window_scores(chroma, keys[0], 0, n_windows, bars))
    repeat_share = cycles in a progression played >= 2 times / complete cycles
    level = grade(fit, repeat_share, complete_cycles)   # thresholds in check_config, see below
    period = repeat_period(cycle_names, bars * 4)       # NEW, not in the source
    ...assemble the dict in "Data contract"; drop progressions/windows when level == "unclear"

def repeat_period(cycle_names, cycle_bars):
    # the shortest k in (1, 2, 4) cycles such that the share of positions i with names[i] == names[i+k]
    # (both non-None) is within PERIOD_CLOSE (0.05) of the best k and at least PERIOD_MIN (0.6).
    # returns k * cycle_bars, capped at 32; cycle_bars itself when nothing longer qualifies.

def grade(fit, repeat_share, cycles):
    if cycles < MIN_CYCLES: return "unclear"                                   # 4
    if fit >= FIT_CLEAR and repeat_share >= REPEAT_CLEAR: return "clear"       # 0.80, 0.50  PROVISIONAL
    if fit >= FIT_ROUGH and repeat_share >= REPEAT_ROUGH: return "rough"       # 0.70, 0.25  PROVISIONAL
    return "unclear"
```

Key agreement: parse `report_key`; `same` if tonic and mode match (a report key without a mode matches on
tonic), `relative` if `_relative(chord_key) == report`, else `different`; `no_report_key` when absent.
Also add a `__main__`: `python -m audio_analysis.arrange.chords <audio file>` prints the dict as JSON (it
calls `prepare_song_map` and prints `["chords"]`), the same idea as `python -m audio_analysis.stems.classify`.

**Task 3 — `songmap.py`.** After `cycle = find_cycle(...)`:

```python
try:
    chords = chords_mod.read_chords(feats.chroma, feats.rms_db, key)
except Exception:            # a reading failure must never fail the prep
    logger.exception("chord reading failed"); chords = None
song["chord_cycle_bars"] = int(chords["period_bars"]) if chords and chords["level"] == "clear" else None
song_map["chords"] = chords
PREP_VERSION = 3  # 3: chords + chord_cycle_bars (2026-12)
```

`chords.sections` is filled here (it needs the section list): for each section, the most common non-null
`cycle_names[c]` whose cycle starts inside it. `unit_bars`, `cycle_bars`, `cut_mode` are computed exactly
as before.

**Task 4 — `rules.py` soft `chord_cycle`.** In `soft_breaks`:

```python
cyc = song.get("chord_cycle_bars")
phase = (song_map.get("chords") or {}).get("phase_bars", 0)
if cyc and cyc > int(song.get("unit_bars") or 8):      # at or under the unit, the unit rule already covers it
    for p in pieces:
        src = section_start + p["offset"]
        runs_to_end = p["offset"] + p["bars"] == p["size"]
        if (src - phase) % cyc and p["offset"] != 0:
            -> Finding("chord_cycle", "soft", sid, f"{label} is entered {into} bars into its {cyc}-bar chord "
                       f"cycle, so it starts on {chord_at(src)}, not {chord_at(cycle_start)}.", {...}, tag=str(i))
        elif p["bars"] % cyc and not runs_to_end:
            -> Finding("chord_cycle", "soft", sid, f"{p['bars']} bars of {label} stops partway through a "
                       f"{cyc}-bar chord cycle.", {...}, tag=str(i))
```

A whole section never triggers it (offset 0 and runs to its end). `chord_at(bar)` looks the name up in
`chords.windows`; when there is none, the sentence ends at "chord cycle." Nothing is emitted when
`chord_cycle_bars` is null. `hard_breaks`, `new_breaks` and `normalize_order` are not changed.

**Task 5 — `check_config.py`.** Add `QUIET_DB = 40.0`, `FIT_CLEAR`, `FIT_ROUGH`, `REPEAT_CLEAR`,
`REPEAT_ROUGH`, `MIN_CYCLES`, `PERIOD_CLOSE`, `PERIOD_MIN`, each commented `provisional` like `cycle.py`'s.
The ported source constants stay at the top of `chords.py`.

**Task 6 — Arranger context and prompt.**
- `song_map_context`: add `"chord_cycle_bars"` to the `song` key list; add `"progression"` per section
  (from `chords.sections`); add top-level `"progressions": [{name, chords: "Am F C G", bars}]` when the
  level is clear or rough, with `"chords_are": "an estimate read from the mix"`.
- `_edit_rules` (full mode only): when `chord_cycle_bars` is set and larger than the unit, append
  `"The chords repeat every {n} bars. Prefer pieces that start on a multiple of {n} bars into a section and
  last a multiple of {n} bars, so a piece starts on the first chord of the progression."`
- `Arranger.md`: after "Keep the song's own unit." add "When the song map gives a chord cycle, cut on whole
  cycles unless the request cannot be met any other way, and say so in `reply` when you don't." Add
  "which chord progression each section plays (an estimate)" to the list of what the song map holds.
  Version 1.2.0.

**Task 7 — Coach.** `build_context_bundle(..., harmony: dict | None = None)`; when given, add
`"harmony": {"key", "camelot", "progressions": [{"chords": "Am F C G", "romans": "i VI III VII", "bars_each",
"times"}], "repeats_every_bars", "read": "clear"|"rough", "instruction": "Read from the mix by a chord
estimator. Say 'reads as', never state it as fact. If 'read' is rough, say it may be off."}`. In
`coach_actor` Phase A (the same session that loads `final_json`): when the analysis has a `version_id`,
select `ArrangePrep.song_map` where status is ready; build `harmony` from `song_map["chords"]` when the
level is clear or rough; otherwise pass `None`. Wrap the lookup so a failure logs and passes `None`.
No prompt file change is required; the instruction travels in the bundle (the `findings_status` pattern).

**Task 8 — Frontend.**
- `arrange/camelot.ts`: port of the source file plus `compatible(code)` and `keyName(code)`. Test against
  the same 24 rows (copy of `camelot_table.json` as a TS fixture).
- `arrange/types.ts`: `SongMapChords` interface, `chords?: SongMapChords | null` on `SongMap`,
  `chord_cycle_bars?: number | null` on `SongMapSong`.
- `results/harmony-helpers.ts` (pure): `harmonyState(map) -> 'hidden' | 'unclear' | 'rough' | 'clear'`,
  `progressionRows(chords)`, `keyLine(chords)` (the table in section C), `djKeyLine(chords, reportKey)`.
- `results/HarmonyBlock.tsx`: renders the states in section A-C; mounted in `StructureCard.ReadyCard`
  between the strip and the checks list. Uses `.mono`, `.label` and classes added to
  `StructureCard.module.css`. No dots, no colour by "goodness".
- `TrackInfoTab.tsx`: in the Key stat sub-line append ` · {code}` when `ke.mode` is set and
  `ke.confidence >= 0.5`. Nothing else in that file.
- `ArrangeTopBar.tsx` line 57: insert ` · {code}` after the key when `song.key` parses to tonic + mode.
- `ProposalCard.tsx` already prints `rule {f.rule}: {f.message}` for soft findings; no change.

**Task 9 — Calibrate on real audio, then set the thresholds.** Run
`python -m audio_analysis.arrange.chords` on every real master used in the 2026-11-25 tuning pass
(`data/audio/upload/**`, including Paraglide) and on the demo track. Record per track in the PRP's archive
note: fit, repeat_share, level, progression, key agreement, period, and whether the owner agrees by ear or
from the Ableton set. Adjust the provisional numbers so that a track the owner calls wrong never grades
`clear`. If no setting separates right from wrong, ship with `clear` disabled (everything at most `rough`),
which also switches the Arranger rule off, and say so in the archive note.

**Task 10 — Docs.** `CLAUDE.md` Arrange section: one bullet. `PRPs/STATUS.md` if it lists Arrange items.

### Integration Points

```yaml
DATABASE: none. arrange_preps.song_map jsonb gains a key; prep_version column stores 3.
QUEUES: none new. prepare_arrangement (queue `arrange`) does the extra work inside its 600 s limit.
BFF: no code change; one passthrough test.
GUESTS: no new endpoint. GET …/arrange/map is unchanged; a guest sees the Harmony block wherever they
        already see the Structure card.
STORAGE: nothing stored outside the existing jsonb row; version/song/account deletion already removes it.
LLM COST: zero new calls. The Arranger and coach contexts grow by roughly 100-300 tokens.
```

## Validation Loop

```powershell
# dev loop after each task
./scripts/test-changed.ps1 -Only analysis,worker,frontend

# analysis
ruff check components/analysis/src/
pytest -q components/analysis/tests/arrange/test_camelot.py components/analysis/tests/arrange/test_chords.py
pytest -q components/analysis/tests/arrange/        # the whole arrange suite: nothing else may change
pytest -q components/analysis/tests/                # goldens must be untouched (no snapshot regenerated)

# worker
pytest -q components/worker/tests/arrange/ components/worker/tests/test_coach_context.py
mypy components/worker/app/ --ignore-missing-imports

# BFF (Postgres up)
cd components/bff; dotnet test --filter "FullyQualifiedName~ArrangeMapTests"

# frontend
cd components/frontend-spectr-v2
npx tsc -b
npx vitest run src/features/arrange/__tests__/camelot.test.ts src/features/results/__tests__/harmony-helpers.test.ts src/features/results/__tests__/HarmonyBlock.test.tsx src/features/results/__tests__/StructureCard.test.tsx
npm run lint

# checkpoint before calling it done
./scripts/test-changed.ps1 -Full
```

### Tests to write (expected, edge, failure per unit)

- `test_camelot.py`: all 24 rows; flat spelling `Bb` minor → `3A`; `camelot("H","minor") is None`;
  `compatible("12A") == ["11A","1A","12B"]`; `parse_key("D min")`, `parse_key("D")`, `parse_key(None)`.
- `test_chords.py` (port `synth_song` to build a `(bars,12)` chroma directly AND through `make_track`-style
  audio + `bar_features`, so both the maths and the real feature path are covered):
  - expected: i VI III VII at 2 bars → P1, A minor, clear; at 1 bar → `bars_per_chord 1`, `cycle_bars 4`;
    I V vi IV in C → C major; `_best_chord` returns each of the four triads for its own template;
    a 16-bar pattern of two different 8-bar cycles → `period_bars 16`.
  - edge: 8 quiet bars up front leave later cycles on the absolute grid; a quiet window mid-song breaks only
    its own cycle; a one-bar pickup gives `phase_bars 1`; one chord held → progression of one chord,
    `cycle_bars None`; fewer than `MIN_CYCLES` cycles → `unclear`.
  - failure: all-zero chroma → `None`; identical value in all 12 bins → `None`; random chroma → `unclear`
    with no `progressions` key; NaN-free output on a 16-bar track.
- `test_songmap.py`: `three_map["chords"]` exists and `prep_version == 3`; with `read_chords` patched to
  raise, the map still builds and `chords is None`; `unit_bars`/`cycle_bars` equal their v2 values.
- `test_rules.py` (hand-built maps via `conftest.build_map` + a `chords` dict): mid-cycle offset → one soft
  `chord_cycle`; whole section → none; `chord_cycle_bars None` → none; cycle ≤ unit → none; the finding is
  never in `new_breaks`.
- worker `test_context.py`: the edit-rule line appears only with `chord_cycle_bars` > unit and never in
  `whole_sections` mode; sections carry `progression`; a map without `chords` renders as before.
- worker `test_coach_context.py`: bundle has `harmony` when passed, lacks the key when `None`.
- frontend: `harmonyState` for missing / null / unclear / rough / clear; `keyLine` for the four agreement
  cases; block renders the unclear sentence exactly; facts-row code hidden under 0.5 confidence.

### By ear and by eye

Check against a song whose chords the owner knows from its own Ableton set (Paraglide, key D minor per the
trust PRP, is the first candidate), the demo track, and one track that is not trance. For each: does the
progression match the set, is the DJ key the one a DJ tool would show for that key, and does a proposal
flagged with `chord_cycle` actually start on a different chord when played from the Seam Reel.

## Final checklist

- [ ] No golden snapshot changed; `git status` shows no file under the snapshots folder.
- [ ] `song.key`, `unit_bars`, `cycle_bars`, section dicts and `phase1.*` are byte-identical to before.
- [ ] A map without `chords` (old prep) renders every screen exactly as today.
- [ ] Unclear reads show one calm sentence and no chords anywhere, including the Arranger and coach.
- [ ] The relative and different cases show the explaining sentence; no screen shows two keys without it.
- [ ] Task 9's table is written down and the thresholds match it.
- [ ] No file over ~500 lines; `TrackInfoTab.tsx` grew by a few lines only.
- [ ] `./scripts/test-changed.ps1 -Full` passes.

## Anti-patterns

- Don't put chords in `run_pipeline` or `final_json`; don't regenerate goldens.
- Don't move the grid or the downbeat to suit the chords; store `phase_bars`.
- Don't overwrite `song.key` or the report's key readout with the chord key.
- Don't raise `unit_bars` or add a hard rule from the chord reading.
- Don't show chords at `unclear`, and don't hide the "estimate" wording at `clear`.
- Don't grade or score harmony; no dots, no percentages presented as quality.
- Don't add sevenths, borrowed chords or a deep-learning chord model here; triads in the key only.
- Don't port `comb_tempo`, `_bar_phase` or `cut_sections`; their jobs are done by `grid.py` and `boundaries.py`.

## Owner decisions needed

- **O1 — How strict is the chord-cycle rule?** `ASSUMED: soft note plus a prompt line; the Arranger may
  break it and must say so.` The alternative is a hard rule for Arranger proposals when the read is clear;
  it should wait for Task 9's numbers.
- **O2 — Which key wins on screen when the two readings disagree?** `ASSUMED: the existing readout stays as
  the headline everywhere; the Harmony block explains the difference.` Promoting the chord key is a later,
  separate change.
- **O3 — Progression names.** `ASSUMED: "Progression 1, 2, …" because sections are already A, B, ….`
- **O4 — Old reports.** `ASSUMED: no backfill; the Harmony block appears on new analyses and on any re-prep
  (moving a boundary or nudging the grid). The DJ key code shows on every existing report at once because
  it is computed in the browser from the report's key.`

## Out of scope

- A hard cycle rule, raising `unit_bars`, or a user control for the cycle length (`user_edits.cycle_bars`
  is read by `songmap.py` but no endpoint writes it).
- Per-section cycle phase (cycles counted from each section's first bar).
- Chords in the DAW plan or in the rearranged Ableton set (`arrange-leave-with-a-plan.md`,
  `arrange-als-export.md` own those outputs).
- Feeding the progression to the specialists (`HarmonicAnalysis.md`) or adding rule-engine Problems from
  chords; either changes verdict caches and prompt versions.
- Reading chords from stems or from the .als MIDI (the bonus tiers; the mix path comes first).
- A key change inside a song, sevenths, non-diatonic chords, tuning other than A = 440.
- Changing `phase1.key_estimate` or the `modal_ambiguity` / `key_detection_low_confidence` rules.

## Overlap with existing PRPs

- `surface-latent-analysis-datapoints.md`: owns `phase1.key_estimate` (shipped). This PRP reads it and
  never changes it.
- `archive/2026-11-25_arrange-m1-m3.md`: owns the song map, `cycle.py`, the unit rule. This PRP adds keys
  beside them. Its "Units" text already explains why landing spots are free in mix-only.
- `arrange-trust-and-hear-the-change.md`: owns `chroma_dist` at joins and the top-bar key text; the top bar
  line gains the DJ key code after the key, nothing else.
- `arrange-leave-with-a-plan.md`: adds `listener`/`headline` stats and cut-list holes; no shared code, but
  both touch `rules.py`/`context.py` — whoever lands second rebases.
- `arrange-als-export.md`: no overlap (it explicitly does not port the source tool's cycle assertion).

## Risks

- **The reading may simply be poor on dense masters.** The source was only proven on sine triads. Task 9 is
  the gate; the fallback (cap at `rough`) keeps the feature honest and switches the Arranger rule off.
- Full-band `chroma_stft` includes kick and bass energy; a strong sub can pull every chord toward its root's
  triad. If Task 9 shows this, restrict the chord chroma to a band (as `join_defaults.CHROMA_BAND_HZ` does,
  80 to 2000 Hz) inside `bar_features`. That is a second chroma array, not a change to the existing one.
- Cycles on the absolute grid drift after an odd-length intro, which lowers `repeat_share` and so the level.
  It fails safe (to `rough`/`unclear`) rather than showing wrong chords confidently.
- Two Camelot tables can drift; the shared fixture is the guard.

## Confidence

**7 / 10** for a one-pass build of the code and screens: the port is small, pure and well tested at the
source, and no schema, endpoint or golden is touched. The open part is not the build but Task 9: whether
the thresholds can separate good reads from bad ones on real masters is unknown until measured.
