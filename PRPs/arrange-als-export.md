name: "SPECTR Arrange — export the rearranged Ableton set"
description: |
  When a version has an Ableton set (.als), Take to DAW can build a NEW .als with the proposal's
  arrangement already laid out: MIDI clips, whole audio clips, track automation and locators moved to match
  the cut list. The original set is never changed, and the previous arrangement stays in the new file,
  switched off, after the song. Port of C:\claude-workspace\TranceFinisher\tools\{alslib,als_rearrange}.py.
  Follows PRPs/archive/2026-11-25_arrange-m1-m3.md (listed there as a follow-up).

---

## Goal

On `/arrange/$versionId`, for a version that has an .als: open **Take to DAW** on a ready proposal, click
**Build the Ableton set**, wait a few seconds, download `<song>-arranged-p<N>.als`, open it in Live, and
find the proposal's arrangement on the timeline with locators at each section. Nothing is lost: the old
arrangement sits switched off after the song under an `ARCHIVE` locator.

## Why

- Today the hand-off is a written plan the producer performs by hand. For a 36-track set that is the
  slowest and most error-prone step between "I like this proposal" and "v2 exists". North star (brainstorm
  2026-12-02): *walk away motivated to make the next version*.
- The hard part is already written and proven on the owner's own sets: `als_rearrange.py` (133 lines) and
  `alslib.py` (216 lines), with a safety model learned the hard way (see Gotchas).
- It honours the product rules: additive only; the .als is a bonus tier (audio-file first); the AI still
  only moves pieces.

## What (user-visible behaviour)

- Take to DAW gets a row **"Ableton set, rearranged"**, shown only when the version has an .als
  (`song.capability` is `als` or `als_stems`).
  - **Not built:** the line "A new file. Your original set is never changed." + a number field
    "My bounce starts at bar [1]" + **Build the Ableton set**.
  - **Building:** "Building your set…" (the session polls).
  - **Ready:** **Download .als** + a short measured report, e.g. "36 tracks · 412 clips written ·
    automation on 6 lanes moved · previous arrangement kept, switched off, from bar 401". If anything
    couldn't be moved it is listed plainly ("2 audio clips cross a cut and were left in the archive:
    Vox Chop, Riser"). **Rebuild** appears when the bar field changes.
  - **Failed:** the reason in plain words + **Try again**. Reasons are specific: "This set was saved by
    Live 12; the export works with Live 11 sets so far.", "The set's tempo (144) doesn't match the mix
    (138).", "The set has tempo changes.", "The set isn't in 4/4."
- The export covers the proposal as rendered (its stored `cut_list`). No credit charge, no AI call.
- Closed to guests; behind the same `arrange_enabled` flag as the rest of Arrange.

### Success Criteria

- [ ] `export_als` on the synthetic fixture set: every enabled note of the source range appears at the
      destination bar with the same pitch, velocity and length; nothing else plays inside the song.
- [ ] An identity cut list reproduces the set's playing notes exactly (same notes, same beats).
- [ ] All original clips still exist in the output, disabled, shifted to the archive; an `ARCHIVE`
      locator marks it; new locators match the proposal's sections.
- [ ] Track automation (MIDI, audio, group, return, master; not tempo) follows its music per piece.
- [ ] Pointee IDs are unchanged, no clips overlap, track names are unchanged (`alsxml.check`), and the
      output parses with both `alsxml.load` and `audio_analysis.als.als_parser.parse_als`.
- [ ] Refusals (non-Live-11, tempo mismatch, tempo automation, non-4/4, no clips) raise `AlsExportError`
      with the user-facing sentence; nothing is written.
- [ ] Worker actor stores the file, sets `als_export` ready with the report; a give-up marks it failed.
- [ ] BFF: `POST …/als-export` (owner, flag, has-.als, proposal-ready, not-busy checks) and
      `GET …/set.als` (attachment); deleting the version/song/account deletes the stored object.
- [ ] Frontend row with all four states; polling while pending.
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] **The owner opens an exported set in Live 11 and it loads without a warning and plays the
      proposal.** Tests cannot prove this; it is required before "done".

## Decisions taken (ASSUMED — reversible, called out so the reviewer can veto)

| # | Decision |
|---|---|
| D1 | **On demand**, not automatic: built when the user clicks, per proposal. One export per proposal (a rebuild overwrites it). |
| D2 | **Live 11 only** in this PRP (`Creator` starts with "Ableton Live 11"). All three sets in the dev library are 11.3.11 and the ported code was only ever proven on 11. Other versions are refused with a plain sentence, and this check runs BEFORE any clip code: Live 10 clips have no `NoteId`/`NoteIdGenerator` and would crash the port (`alslib.py:158,197`). The owner's wider library is 307 Live 10 sets, 278 Live 11.3 and no Live 12, so Live 10 is the more useful follow-up. |
| D3 | **Refuse** rather than guess when: the tempo changes inside the song, the set tempo differs from the song map tempo by more than 0.5 BPM, the song isn't in 4/4, or the set has no arrangement clips. **Read tempo and time signature from the master track's envelopes over the song range, not from `Manual`** (a real set has `Manual=137` with every envelope event at 138; the first `Tempo` element in the file may belong to a scene). The 4/4 check reads the master TimeSignature envelope (`EnumEvent` 201 = 4/4); ignore each clip's own `RemoteableTimeSignature`. |
| D4 | **Bar alignment:** mix bar 0 = set bar `1 + offset_bars`. Default `offset_bars = round(downbeat_s / bar_s)` (a bounce exported from 1.1.1; measured 0 on all three dev sets). The user can override with "My bounce starts at bar N" (N = 1 + offset, 1–65). Clips before that bar stay where they are. |
| D5 | **MIDI clips are rebuilt** per run of contiguous pieces (one new unlooped clip per track per run, notes copied; `_runs` logic as in the renderer, so untouched stretches aren't chopped up). Clip-level envelopes are dropped by the rebuild (the port's behaviour; 0 on the dev sets) and counted in the report. |
| D6 | **Audio clips are moved whole or not at all.** A clip fully inside one piece's source range is copied to the destination (new clip Id, shifted `Time`/`CurrentStart`/`CurrentEnd`; no slicing, no warp maths). A clip that crosses a cut is left in the archive and named in the report. |
| D7 | **Archive, never delete:** every original clip at or after the song start is shifted by `archive_bars` and switched off. `archive_bars` = the first multiple of 16 bars at least 16 bars past the NEW song's end. It does not need to clear the old clips: a uniform shift can't create overlaps (the real run used 400 with clips ending at bar 465), and this stops repeated exports pushing archives ever further out. The archive can't remember which clips were already off (132 were in a real set): the report says how many. |
| D8 | **Automation is re-laid, not archived**: each track envelope is rebuilt run by run from its source range. The master Tempo and TimeSignature envelopes are left alone. Automation after the new end is dropped; automation BEFORE the song start (offset > 0) is kept. The port only does this for MIDI tracks; group, return, master and audio tracks are **new code** here and need their own tests (group envelopes are real: 10 in one set). Float envelopes are **interpolated at cut edges** (the port takes the previous point's value, which flattens a ramp that crosses a cut); Bool/Enum events keep step behaviour. |
| D9 | **Locators are replaced** by the proposal's section labels (one per run start, the user's renames included), plus `End` and `ARCHIVE: previous arrangement (switched off)`. The original file still has the old ones. |
| D10 | Not ported: the tool's `overrides`, `only`, `fades` and its cycle assertion. Arrange's own rules already police what may move; per-track changes belong to the later parts-lanes PRP. |
| D11 | Storage: `arrange_proposals.als_export_key text null` + `als_export jsonb null` (status, report, error, offset). A plain key column keeps the deletion queries simple LINQ/SQL. |
| D12 | Free (no credits): no LLM, about a second of CPU. |

## Findings from the TranceFinisher survey (2026-12-02) — these win where the text below differs

A subagent read all of `C:\claude-workspace\TranceFinisher` and the real sets under
`D:\OneDrive\Music\Projects`. D2, D3, D7 and D8 above already include its findings. The rest:

1. **Extend `check()` for the new ground.** `strict_automation` only walks Midi/Audio/Group tracks, and
   `clips()` returns nothing for audio tracks, so the overlap and duplicate-Id checks never see audio
   clips. Add return + master envelopes and audio clips to the checks (`alslib.py:14,39,76,188,199`).
2. **A clip that starts before the song start and runs into it** (offset > 0) would stay enabled and
   overlap the new clips. Archive it too, and say so in the report.
3. **"Identity reproduces exactly" needs a tolerance.** Zero-length notes are written as 0.01
   (`alslib.py:154`), and muted notes are dropped from rebuilt clips (`alslib.py:91`). Compare enabled
   notes with a small length tolerance; count dropped muted notes in the report (`muted_notes_dropped`).
4. **Carry the clip colour.** New clips inherit the template clip's colour, so a track with 7 clip colours
   came out with 1. Copy `Color` from the source clip at the run's start.
5. **Clean the locator template.** Copies inherit `Annotation` and `IsSongStart` from the first locator;
   reset both. Keep the names `End` and `ARCHIVE: previous arrangement (switched off)` exactly:
   `als_map.py` stops at them.
6. **Identify tracks by Id, never by name.** Names repeat (set 46 has two "sidechain pump" tracks) and
   Live renumbers default names. Report entries carry `{track_id, track}`.
7. **Use the real before/after pair as the regression check** (task 8):
   `D:/OneDrive/Music/Projects/Ableton/Ableton Projects/46 Project/46-1-14_47_16_12.als` +
   `C:/claude-workspace/TranceFinisher/songs/46/plan_46_13.json` → `46-1-14_47_16_13.als`, which opened
   in Live and was built on through 16_18. Express that plan as a cut list, export, and compare
   `track_notes` with the known-good output (same tolerance as item 3). Also run sets with a multi-event
   tempo envelope (`D:/OneDrive/Music/Projects/51_2_12/51_2_12 Project/51_2_12.als` and `51_2_17.als`:
   these must NOT be refused), ramp automation (`…/Ableton Projects/23-1 Project/51_2.als`, 277 ramp
   segments) and a warped looped audio clip (`…/Ableton Projects/29 Project/29_2.als`). These files are
   outside the repo: the check script reads them in place.
8. **Add `als_map.py` and `als_diff.py` to the port as test helpers** (`tests/arrange/`, not shipped
   code): `als_map` prints what plays per block up to End/ARCHIVE, `als_diff` proves tracks, devices and
   faders are untouched. That project's rule was: after every write, compare the map with the plan.
9. **Report copy must set expectations about sound.** A rebuilt clip once changed a part's level by
   3.2 dB because the notes feeding its delays changed, and held notes and tails don't cross cuts. Add one
   line to the ready state: "Delay and reverb tails restart at each cut, so listen at the joins."
10. `als_switch_off.py` (switch clips off by track and bar range) is the model for the later parts-lanes
    PRP. It silently does nothing on audio tracks and only handles clips wholly inside the range.

Checked and nothing new: no story of Live rejecting a written set other than the cloning one; no take
lanes, frozen tracks, MPE data or negative `StartRelative` in the sets checked; clip envelopes only on
session clips; session clips and scenes are untouched by the tools.

## All Needed Context

### Documentation & References

```yaml
# The code being ported (outside this repo — copy, do not import)
- file: C:\claude-workspace\TranceFinisher\tools\alslib.py
  why: load/save (gzip XML, CRLF, round-trip parse), unroll (loop expansion → absolute notes),
       new_midi_clip (template clone, fresh note ids), pointee_ids, check (the safety net), fmt/beat/val.
       Port as-is into alsxml.py; keep the docstring's safety model.
- file: C:\claude-workspace\TranceFinisher\tools\als_rearrange.py
  why: The algorithm: archive all clips (shift + Disabled), place new clips per block, sort events by
       Time, re-lay automation per block (value at block start, points inside, value at block end − 1/64),
       replace locators, save with checks. Generalise fixed BLK → per-piece bars; drop overrides/only/fades.
- file: C:\claude-workspace\TranceFinisher\tools\als_diff.py
  why: How to compare what two sets play — reuse the idea for tests and the real-set check.

# This repo
- file: PRPs/archive/2026-11-25_arrange-m1-m3.md
  why: Cut list / song map contracts, frozen Python API, worker + BFF patterns, deletion rules.
- file: components/analysis/src/audio_analysis/arrange/__init__.py      # the frozen API surface; add export_als here
- file: components/analysis/src/audio_analysis/arrange/render.py         # _runs(pieces): reuse for contiguous runs
- file: components/analysis/src/audio_analysis/arrange/cutlist.py        # section_list_text: labels per piece
- file: components/analysis/src/audio_analysis/als/als_parser.py         # read-only parser (parse_als) — output must still parse
- file: components/worker/app/arrange_actor.py
  why: Actor pattern to mirror: load inputs in a short tx, do the work with no tx open,
       object_store.resolve_local / cleanup_local / put_file / delete_object, tmp file + os.replace, store.
- file: components/worker/app/arrange_lib/persist.py                     # mark_*_failed helpers; add als-export ones
- file: components/worker/app/runlog/hooks.py                            # @on_give_up("…") — add one for the new actor
- file: components/worker/app/dramatiq_app.py                            # actor modules are imported here (line ~77)
- file: components/worker/tests/test_actor_queues.py                     # add the new actor → "arrange"
- file: components/worker/tests/arrange/conftest.py                      # fake_aa pattern for actor tests
- file: components/worker/app/account_deletion_actor.py                  # line ~78: arrange render keys SQL — add als_export_key
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints*.cs     # route map, PostMessage/enqueue-failure pattern, Media.cs downloads
- file: components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs      # DownloadAls (~L500): streaming a stored .als as an attachment
- file: components/bff/src/Spectr.Bff/Services/ArrangeAccess.cs          # ProposalAsync (owner scope), RenderKeysForVersionsAsync
- file: components/bff/src/Spectr.Bff/Services/ArrangeProjection.cs      # Proposal(...) DTO projection
- file: components/bff/src/Spectr.Data/Entities/ArrangeProposal.cs + ArrangeModelConfig.cs + Migrations/20261124223643_AddArrange.cs
- file: components/shared/aimusic_shared/models_arrange.py + shared/tests/test_arrange_orm.py   # mirror
- file: components/bff/tests/**/Arrange{Media,Access,Messages}Tests.cs + ArrangeTestKit.cs      # test patterns
- file: components/bff/tests/**/GuestGuardInventoryTests.cs              # new mutating route is closed by default; confirm no edit needed
- file: components/frontend-spectr-v2/src/features/arrange/TakeToDawDialog.tsx   # the Files section (~L160-190)
- file: components/frontend-spectr-v2/src/features/arrange/api.ts        # sessionInFlight, arrangePaths, mutation hooks
- file: components/frontend-spectr-v2/src/features/arrange/dawPlanExport.ts      # downloadArrangeFile, exportFileName
- file: components/frontend-spectr-v2/src/features/arrange/types.ts      # ProposalDto
```

### Measured on the real sets (dev library, 2026-12-02)

| Set (version id) | Live | Tracks | Enabled MIDI clips | Audio clips | Song (map) | Notes |
|---|---|---|---|---|---|---|
| 2d18d82c… (song "46") | 11.3.11 | 36 MIDI, 1 audio, 8 group, 2 return | 549, bars 1–321 | 0 | 320 bars, 144 BPM, downbeat 0.003 s | already has an ARCHIVE at bar 401 (661 disabled clips) from an earlier TranceFinisher run; 4 MIDI-track + 2 master envelopes; 14 locators |
| 59073e3e… (song "46") | 11.3.11 | same | same file content | 0 | 320 bars | capability `als` (no stems) |
| ca2a0e14… (song "46") | 11.3.11 | same | 525, bars 1–465 (520 looped) | 0 | 367 bars, downbeat 0.067 s | enabled clips run past the song's end; locators unordered |

What this tells the implementer: offset 0 is the normal case; loops must be unrolled (520 looped clips);
an earlier archive must be handled (shift it again, keep it off); clips after the song's end exist and
simply go to the archive; the tempo envelope has one event (not "tempo automation").

### Known Gotchas & Library Quirks

```text
# Ableton set safety (from alslib's docstring — do not relearn these)
- Value edits and clip edits are safe. Cloning DEVICES, TRACKS or RETURNS corrupts the set ("non-unique
  Pointee IDs"). Never clone anything that contains a Pointee / AutomationTarget / ModulationTarget.
  Cloning a CLIP from a template clip on the same track is the proven-safe way to make a new clip.
- pointee_ids(root) must be IDENTICAL before and after. check() enforces it; never weaken check().
- Clip Ids must be unique per track; MidiNoteEvent NoteId < NoteIdGenerator/NextId.
- Clips on one track must not overlap (the archive offset guarantees it; assert it).
- Events inside ArrangerAutomation/Events must be sorted by Time.
- Automation events: one "default" event at a huge negative Time (−63072000) must stay first.
- Write gzip, XML declaration first, CRLF line endings, then re-load the file to prove it parses.
- Never overwrite: the output path must not exist and must differ from the source.
- Audio clips live under DeviceChain/MainSequencer/Sample/ArrangerAutomation/Events (not ClipTimeable).
- Live 12 renamed MasterTrack → MainTrack and changed details; that is why D2 refuses it.

# This repo
- numpy<2 venv for all Python: $env:SPECTR_PYTHON='C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'.
- xml.etree is used on user uploads: cap the decompressed size (ALS_MAX_XML_BYTES = 400 MB) while reading
  the gzip stream, and refuse beyond it. Uploads are already limited to 50 MB compressed.
- Dramatiq actors are sync def; TimeLimitExceeded is a BaseException → the row needs an @on_give_up hook.
- Worker DB access: short transactions around the slow part (3-phase pattern), psycopg2 sync sessions.
- EF: snake_case columns; jsonb as string + HasColumnType; write-path lookups must be TRACKED
  (AsNoTracking anywhere in the query makes the whole query no-tracking).
- A new mutating /api route is closed to guests by default (GuestGuard). Don't add AllowGuest.
- Shared demo assets (audio/demo/) are never deleted: use the existing DeleteUnlessSharedAsync path.
- Frontend: TS strict + verbatimModuleSyntax; CSS Modules; no inline styles; downloads go through
  downloadArrangeFile (authenticated fetch → blob), not a ?t= URL.
- Files near 500 lines: put the actor in its own module; don't grow arrange_actor.py.
```

## Data contracts

```python
# audio_analysis.arrange (additions to the frozen API)
ALS_EXPORT_VERSION = 1
class AlsExportError(ValueError): ...          # str(exc) is the user-facing sentence

def suggest_offset_bars(song_map: dict) -> int:            # round(downbeat_s / bar_s), clamped 0..64
def export_als(als_path: str, song_map: dict, cut_list: dict, out_path: str, *,
               offset_bars: int | None = None) -> dict:    # the report; raises AlsExportError
```

```jsonc
// report (stored in arrange_proposals.als_export.report, served verbatim, snake_case)
{ "export_version": 1, "live_version": "Ableton Live 11.3.11", "offset_bars": 0,
  "tracks": 36, "midi_clips_written": 412, "audio_clips_moved": 0,
  "audio_clips_left": [{"track": "Vox Chop", "bar": 97}],     // crossed a cut → in the archive
  "clip_envelopes_dropped": 0, "muted_notes_dropped": 0, "clips_already_off": 132, "automation_lanes_moved": 6,
  "bars_before": 320, "bars_after": 303, "archive_bar": 801,   // 1-indexed, as Live shows it
  "locators": 9, "warnings": [] }

// arrange_proposals.als_export (jsonb)
{ "status": "pending|ready|failed", "offset_bars": 0, "report": {…} | null, "error": null | "…",
  "requested_at": "…", "completed_at": "…" | null }
// arrange_proposals.als_export_key (text): audio/arrange/{versionId}/{proposalId}/set-e1.als
```

```ts
// ProposalDto addition (camelCase envelope; report passed through verbatim)
alsExport: { status: 'pending' | 'ready' | 'failed'; offsetBars: number; report: AlsExportReport | null;
             error: string | null } | null;
```

## Implementation Blueprint

### Desired tree (★ new)

```
components/analysis/src/audio_analysis/arrange/
  alsxml.py ★           # port of alslib.py (load with size cap, save, unroll, new_midi_clip, check, …)
  als_export.py ★       # suggest_offset_bars, export_als, AlsExportError, ALS_EXPORT_VERSION
  __init__.py           # export the three names
components/analysis/tests/arrange/
  als_fixture.py ★      # builds a minimal Live-11-shaped set in a tmp dir (2 MIDI tracks, 1 audio track,
                        #   1 group, master; looped + plain clips; envelopes; locators; tempo 138)
  test_alsxml.py ★      # unroll (looped / unlooped / StartRelative), check() failures, save refuses overwrite
  test_als_export.py ★  # see Tests
components/worker/app/
  arrange_als_actor.py ★   # export_arrangement_als(proposal_id, offset_bars)
  arrange_lib/persist.py   # load_als_export_inputs, store_als_export, mark_als_export_failed
  runlog/hooks.py          # @on_give_up("export_arrangement_als")
  dramatiq_app.py          # import the new actor module
  account_deletion_actor.py  # include als_export_key in the arrange keys query
components/worker/tests/arrange/test_als_export_actor.py ★ ; tests/test_actor_queues.py (+1 line)
components/shared/aimusic_shared/models_arrange.py   # two columns; shared/tests/test_arrange_orm.py
components/bff/src/Spectr.Data/Entities/ArrangeProposal.cs + Migrations/<ts>_AddArrangeAlsExport.cs ★
components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.AlsExport.cs ★   # POST als-export, GET set.als
components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.cs                # two routes
components/bff/src/Spectr.Bff/Services/{ArrangeAccess,ArrangeProjection}.cs + DTOs/ArrangeDtos.cs
components/bff/tests/…/ArrangeAlsExportTests.cs ★
components/frontend-spectr-v2/src/features/arrange/
  AlsExportRow.tsx ★ (+ .module.css)   # the four states; TakeToDawDialog renders it
  api.ts (useBuildAlsExport, arrangePaths.alsSet, sessionInFlight), types.ts, dawPlanExport.ts ('set' → .als)
  __tests__/AlsExportRow.test.tsx ★, TakeToDawDialog.test.tsx (+)
CLAUDE.md               # Arrange section: one bullet; BFF key routes: the two new routes
```

### Ordered tasks

**1. `alsxml.py` — port alslib.** Copy the functions unchanged except: `load()` reads the gzip in chunks
and raises `AlsExportError("This set is too large to read.")` past `ALS_MAX_XML_BYTES`; assertions in
`check()` stay assertions (the exporter converts an `AssertionError` into `AlsExportError("The rebuilt set
failed a safety check, so nothing was written (…)")`). Add `audio_clips(track)` for the Sample path and
`creator(root)`.

**2. `als_export.py` — the exporter.**
```python
def export_als(als_path, song_map, cut_list, out_path, *, offset_bars=None):
    root = alsxml.load(als_path); live = root.find("LiveSet")
    _preflight(root, song_map)                      # D2, D3 → AlsExportError with the sentence
    off = suggest_offset_bars(song_map) if offset_bars is None else int(offset_bars)
    P0 = alsxml.pointee_ids(root); names0 = [alsxml.name(t) for t in alsxml.tracks(root)]
    runs = _runs(cut_list["pieces"])                # [(src_bar, bars, dst_bar, label)] contiguous merged
    to_beat = lambda bar0: (off + bar0) * 4.0       # mix bar (0-indexed) → set beat
    song0 = to_beat(0); new_end = to_beat(cut_list["total_bars"])
    last = max(end beat of EVERY clip incl. disabled, new_end)
    arch = ceil((last / 4 + 16) / 16) * 16 * 4.0    # beats; D7
    for track in MIDI tracks with clips:
        notes = [n for c in enabled clips for n in alsxml.unroll(c)]
        tpl = first enabled clip or first clip; nid = max clip Id + 1
        archive: every clip starting at or after song0 → Time/CurrentStart/CurrentEnd += arch, Disabled=true
        for run in runs:  a0, a1 = to_beat(src), to_beat(src + bars); d0 = to_beat(dst)
            ns = notes in [a0, a1) shifted to clip time; notes held across a0 with ≥ 1/16 left start at 0
            if ns: append alsxml.new_midi_clip(tpl, d0, d0 + bars*4, ns, nid, f"{label} (from bar {src+off+1})"); nid += 1
        re-sort the Events children by Time
    for track in audio tracks: for each enabled clip at/after song0:
        find the run whose [a0, a1) fully contains [CurrentStart, CurrentEnd]
        if found: copy.deepcopy(clip) → new Id, shift Time/CurrentStart/CurrentEnd by (d0 - a0); moved += 1
        else: report["audio_clips_left"].append({track, bar})
        (the original always goes to the archive, switched off)
    for every track incl. group / return / master: re-lay each AutomationEnvelope EXCEPT the tempo one
        (als_rearrange's block loop, with per-run bars; keep default events; renumber Ids; sorted by Time)
    locators: replace per D9 (deep-copy the first existing Locator as the template; if the set has none,
        skip locators and add a warning — never invent a Locator element)
    alsxml.save(root, out_path, als_path, original_pointees=P0, original_track_names=names0,
                strict_automation=True)
    return report
```
Preflight sentences (exact copy, tested):
- not Live 11 → `This set was saved by {creator}; the export works with Live 11 sets so far.`
- tempo mismatch → `The set's tempo ({set}) doesn't match the mix ({mix}).`
- tempo automation → `The set has tempo changes, which the export can't follow yet.`
- time signature → `The set isn't in 4/4, which the export needs.`
- no clips → `This set has no clips on the arrangement timeline.`

**3. Analysis tests** (`als_fixture.py` builds the set; every element the code touches must exist in it —
derive the minimal XML shape by reading one real set from `data/audio/als/`, and keep the fixture small).
- identity cut list → `notes_playing(out) == notes_playing(src)` inside the song range;
- swap two sections → notes at each destination equal the source notes shifted; a looped clip is unrolled
  correctly; a note held across a cut is trimmed;
- all source clips present, disabled, shifted by `archive_bar`; archive never overlaps; an existing
  archive is shifted again;
- audio clip inside one piece is moved; one crossing a cut is reported and not placed;
- an envelope's value at a destination bar equals its value at the source bar; tempo envelope untouched;
- locators = run labels + End + ARCHIVE; a set with no locators → warning, no crash;
- `offset_bars=8` shifts every source and destination by 8 bars and leaves earlier clips alone;
- each refusal sentence; output path exists → error; `pointee_ids` unchanged;
- the output parses with `parse_als`.

**4. DB.** EF: `AlsExportKey` (`als_export_key`, text, null) and `AlsExport` (`als_export`, jsonb, null)
on `ArrangeProposal`; migration `AddArrangeAlsExport` (two `AddColumn`, no backfill, no raw SQL needed).
Mirror in `models_arrange.py`; extend `test_arrange_orm.py`.

**5. Worker.** `arrange_als_actor.py`:
```python
@dramatiq.actor(actor_name="export_arrangement_als", queue_name="arrange", max_retries=1, time_limit=120_000)
def export_arrangement_als(proposal_id: str, offset_bars: int | None = None) -> None:
    inputs = persist.load_als_export_inputs(pid)     # proposal ready + cut_list + labelled song map +
                                                     # version.als_file_path; None → log + return
    key = f"audio/arrange/{version_id}/{proposal_id}/set-e{aa.ALS_EXPORT_VERSION}.als"
    resolve_local(als) → export to a tmp path in the same folder → os.replace (the exporter refuses an
    existing out path, so remove a previous export first) → put_file when S3 is on
    persist.store_als_export(pid, key, report)       # status ready
    except aa.AlsExportError as exc: persist.mark_als_export_failed(pid, str(exc))
    except Exception: logger.exception(...); mark failed "Couldn't build the set ({type})."
```
Use the labelled map (user renames) the same way `render_arrangement` builds `labelled_map`. Add the
give-up hook and the queue-test line. Actor tests follow `test_render_actor.py` with `fake_aa.export_als`.

**6. BFF.** `ArrangeEndpoints.AlsExport.cs`:
- `POST /api/arrange/proposals/{id}/als-export` body `{ offsetBars?: int }` (0–64): owner
  (`ArrangeAccess.ProposalAsync`), flag (`access.IsEnabledAsync`), `409 arrange_no_als` when the version
  has no `AlsFilePath`, `409 arrange_proposal_not_ready` unless the proposal is `ready`, `409 arrange_busy`
  when `als_export.status == "pending"`. Write `als_export = {status: pending, offset_bars, requested_at}`
  (tracked entity), enqueue on `DramatiqQueues` `arrange`; on enqueue failure mark it failed and return
  `QueueUnavailable()` (same shape as the render path in `ArrangeEndpoints.Proposals.cs`). Returns 202.
- `GET /api/arrange/proposals/{id}/set.als`: owner; 404 unless status ready and the key is set; stream as
  an attachment named `arrange-{slug}-p{ordinal}.als` (reuse the helper `DownloadAls` uses).
- `ArrangeProjection.Proposal` → `AlsExport` DTO (never the key). `RenderKeysForVersionsAsync` also
  returns `als_export_key` values (rename it or add a sibling and call both at every existing call site —
  grep the callers). Tests: each 4xx, happy path with a fake queue, download, deletion collects the key.

**7. Frontend.** `AlsExportRow` inside TakeToDawDialog's files list, gated on capability. Hook
`useBuildAlsExport(versionId)` invalidates the session; `sessionInFlight` also returns true while any
proposal's `alsExport?.status === 'pending'`. The bar field defaults to `(report?.offset_bars ?? suggested) + 1`
where the suggestion is `Math.round(song.downbeat_s / song.bar_s)`. Report line built by a pure
`alsReportLines(report)` helper (unit-tested). Tests: the four states, hidden without an .als, build posts
`offsetBars = field − 1`, download uses the path.

**8. Real-set check + docs.**
- Script in `output/arrange/<date>_als-export/check.py`: for the three sets above, identity cut list and
  the stored cut list of a real proposal → write the .als, assert playing-notes equality (identity) and
  destination = source (proposal), print the reports.
- **Owner check (required):** open `…/46-arranged-p3.als` in Live 11. No load warning; the timeline matches
  the proposal; locators are right; the archive is off; automation follows. Record the result in a
  "Post-execution" note in this PRP.
- CLAUDE.md: Arrange section bullet + the two routes. Archive the PRP.

## Validation Gates

```powershell
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'
& $py -m ruff check components/analysis/src/audio_analysis/arrange components/worker/app
& $py -m pytest -q components/analysis/tests/arrange components/worker/tests/arrange components/worker/tests/test_actor_queues.py components/shared/tests
cd components/bff; dotnet build; dotnet test --filter "FullyQualifiedName~Arrange|FullyQualifiedName~GuestGuard"
cd ../frontend-spectr-v2; npx tsc -b; npm run lint; npx vitest run src/features/arrange
# migration applies cleanly
cd ../bff; dotnet ef database update --project src/Spectr.Data --startup-project src/Spectr.Bff
# checkpoint
$env:SPECTR_PYTHON = $py; ./scripts/test-changed.ps1 -Full
```

Live pass: start the stack per `docs/STARTUP.md` (with `SPECTR_PYTHON`), open song "46" v1 → Arrange →
a ready proposal → Take to DAW → Build → Download; then delete a throwaway version that has an export and
confirm the object is gone from `data/audio/arrange/…`.

## Anti-patterns / what not to do

- Don't clone tracks, devices or returns, and don't "fix" a failing `check()` by relaxing it.
- Don't overwrite the user's uploaded .als or write next to it; the export has its own key.
- Don't slice or re-warp audio clips in this PRP (D6).
- Don't guess through a refusal case; say the sentence and write nothing.
- Don't run the export inside `render_arrangement` or on the `ai`/analysis queues.
- Don't expose `als_export_key` in any DTO.
- Don't claim the set "opens in Live" from tests; only the owner's check settles that.

## Risks & follow-ups (not in this PRP)

- Proven on one producer's Live 11 sets; other people's sets (audio-heavy, Live 12, odd routing) will hit
  refusals or `audio_clips_left`. Follow-ups: Live 12, audio clip slicing, clip-envelope carry-over.
- Parts lanes (mute a track for one section, "drums only" blocks): the port's `overrides` / `only`.
- Retention: exports of proposals that were never kept (same sweep as the renders follow-up).
- "Save as v2" could attach the exported set to the new version.

## Confidence

**7/10** for one-pass success (unchanged after the survey: it removed two wrong refusals and added a real known-good pair to test against, but it also showed that automation on non-MIDI tracks is new code). The algorithm is a port of working code and the tests pin note-for-note
behaviour, but the synthetic fixture has to match Live's XML closely enough to be meaningful, and the only
real proof is Live itself opening the file. The owner check in task 8 is the gate.

## Coordination note (2026-12-02, from the structure-detection/failsafes session)

- `app/runlog/hooks.py` is being edited by another session, only inside `_structure`. Add the
  `export_arrangement_als` hook as a NEW function in its own hunk; do not reformat the file. Same for
  `app/dramatiq_app.py`.
- `tests/arrange/test_hooks_and_wiring.py` has uncommitted edits from that session: add tests, don't
  rewrite existing ones.
- `IDistributedLock` gained `ForceReleaseAsync` and `IsHeldAsync`: any new test fake must implement both.
- That session adds no EF migration. When committing, stage only this PRP's own paths (never `git add -A`).
