name: "SPECTR Arrange — leave with a plan"
description: |
  Mix-only (works for every song). The Arranger stops being a vending machine for reorders and sends the
  producer away with what to MAKE: labelled holes it cannot fill, a "your next session" brief on Keep, a
  one-line why in listener time, chips that name the problem, three directions to pick from, a smarter
  retry, defended rule breaks, and a marker file for any DAW.
  Source: _bmad-output/brainstorming/brainstorming-session-2026-12-02-1316.md (Themes 4, 5, 7; bets 4 + 7)
  and the TranceGen survey of 2026-12-02. Base: PRPs/archive/2026-11-25_arrange-m1-m3.md.
  Run AFTER PRPs/arrange-trust-and-hear-the-change.md (it touches ArrangerChat/ArrangerThread first).

---

## Goal

North star (owner): *"plug in a poorly arranged song and walk away motivated to make the next version."*
After this PRP a producer who opens `/arrange/$versionId` on an audio-only upload can:

1. tap **"Middle drags"** instead of guessing a format name;
2. optionally ask for **three directions**, see each as an energy shape, and render only the one they pick;
3. read **one line in listener time** on every proposal ("Your first drop now lands at 1:52 instead of 3:10.");
4. see **WRITE THIS** blocks where moving bars cannot fix the song ("16-bar breakdown, kick out, at bar 161");
5. press **Keep** and get **Your next session**: the moves and the holes, each with a rough time, as a
   card, a copyable text and a file;
6. download **markers (.mid)** that put the new section names on the timeline of most DAWs.

## Why

- Today a proposal ends at "kept". Nothing tells the producer what to do tonight, and when the real fix is
  new material the Arranger can only say "I can't do that here".
- The brainstorm's top pick (two personas independently) was Write-This Holes: the AI's limit becomes the
  producer's to-do list. It also keeps the product rule intact — the AI still never writes music.
- TranceGen's recorded lessons apply directly: single-shot proposals swing between extremes (offer 2–3);
  a retry works when it carries the failed numbers and a way out; a model that must defend each soft-rule
  break breaks fewer of them.

## What — the eight parts

| Part | Deliverable | Layers |
|---|---|---|
| A | **Write-This Holes** | prompt, schema, worker, analysis (`holes.py`, DAW plan), frontend rows + card |
| B | **Next-Version Brief** on Keep | frontend (pure function + card + copy/download) |
| C | **One-Line Why** in listener time; WHY open on the first proposal | analysis (`stats.py`), frontend card |
| D | **Intention chips** | frontend |
| E | **Retry with numbers + way out + "last try"** | worker |
| F | **Defended soft-rule breaks** | prompt, schema, worker, frontend WHY |
| G | **Three directions** (sketches; render on pick) | prompt, schema, worker, DB check constraint, BFF endpoint, frontend |
| H | **Markers (.mid)** | BFF endpoint, frontend Take to DAW row |

### Success Criteria

- [ ] A proposal can carry 0–2 holes; they show as hatched blocks in the proposal row at the right bar,
      never change the render or its length, and appear as "Write…" steps in the DAW plan with correct
      bar numbers (after the moves, each later hole shifted by the earlier ones).
- [ ] Hole shape is validated and snapped by code (piece boundary, unit multiple, 8–64 bars, kind from the
      fixed list); a malformed hole is dropped, never fatal.
- [ ] Every ready proposal shows a deterministic headline computed from the cut list (never LLM text).
- [ ] Keep opens "Your next session" with moves, holes, rough minutes, Copy, Download, Take to DAW.
- [ ] Starter chips: problem chips first, then formats; yellow Structure checks surface as chips.
- [ ] A rule-break retry message contains each rule's numbers, a way out, and "This is your last try."
- [ ] A soft finding the Arranger defended shows its defence under WHY.
- [ ] "Three directions" returns 2–3 sketches in ONE LLM call; no render until one is picked; picking
      renders it; sketches cannot be kept or played; the session does not poll forever on sketches.
- [ ] `GET /api/arrange/proposals/{id}/markers.mid` returns a valid Standard MIDI File with tempo, 4/4 and
      one marker per section (+ one per hole).
- [ ] Prompt version bumped; golden tests for the schema, context and actor updated.
- [ ] `./scripts/test-changed.ps1 -Full` green; live pass on song "46" (see Validation).

## Decisions taken (ASSUMED — reversible; the reviewer can veto any line)

| # | Decision |
|---|---|
| D1 | **A hole is a note, not silence.** The render plays straight through; a hole is a zero-length marker at a piece boundary of the proposal. The A/B stays honest ("every second is your audio"). |
| D2 | **Holes live inside the cut list jsonb** as `cut_list.holes` — no migration, no BFF change, `with_join` already copies unknown keys, and a manual edit (which builds a new cut list) drops them. Manual-edit proposals therefore have no holes in this PRP. |
| D3 | The LLM places a hole by **order index** (`after_item`, −1 = before the first item); code converts to `at_dst_bar`. The LLM never supplies a bar number we trust. |
| D4 | **At most 2 holes per proposal**, each 8–64 bars and a multiple of the song's unit; `kind` ∈ intro, groove, build, breakdown, drop, outro; `brief` ≤ 160 chars says what to make; `why` ≤ 200 chars must name the measured gap. |
| D5 | **Headline is computed**, in this priority: first drop moved ≥ 8 bars → length changed ≥ 5 % → beat-intro bars changed → fallback "N sections changed, same length." It is stored in `stats.headline`; the facts behind it in `stats.listener`. |
| D6 | **The brief is a frontend pure function** of `dawPlan` + `cutList.holes` + `stats`. No storage. Time estimates are constants and labelled "rough": 2 min per move step, 10 min per 8 bars to write. |
| D7 | **Chips send text** (as today). "Three directions" is also text-triggered (`directionsText(request)`), the same way "Try another" works — no new request field. |
| D8 | **Sketch = a proposal row with status `sketch`**: order, cut list, findings and stats are computed, nothing is rendered. Each sketch takes an ordinal. Picking calls a new BFF endpoint that flips it to `pending` and enqueues the render. Needs one migration to widen `ck_arrange_proposals_status`. |
| D9 | Directions are named by the Arranger from a fixed set: **Safe, Bold, Weird** (one each, at most). A direction with a new hard-rule break is dropped; if fewer than 2 survive, the best one becomes a normal proposal. |
| D10 | **Defences cost no extra LLM call.** Undefended soft breaks are shown as notes exactly as today. |
| D11 | Markers are a **type-0 Standard MIDI File written by the BFF** (no worker job). Ableton Live does not import MIDI markers; the UI says so and points at the section list (and, later, the .als export). |
| D12 | Price unchanged: a directions turn is one Arranger turn. `MAX_TOKENS` 4000 → 6000 for it. |

## All Needed Context

### Files to read first

```yaml
- file: PRPs/archive/2026-11-25_arrange-m1-m3.md            # contracts, rules, anti-patterns
- file: PRPs/arrange-trust-and-hear-the-change.md           # run first; Part B there changes sendText + thread
- file: components/worker/prompts/arrange/Arranger.md       # v1.1.0 → 1.2.0
- file: components/worker/app/arrange_lib/schema.py         # ArrangerReply / ArrangerProposal (extra="ignore")
- file: components/worker/app/arrange_lib/context.py        # user_message(retry_feedback=…), song_map_context
- file: components/worker/app/arranger_actor.py             # _check, _converse (2 attempts), _persist, _rule_line
- file: components/worker/app/arrange_lib/persist.py        # NewProposal, complete_message (ordinal retry)
- file: components/worker/app/arrange_actor.py              # render_arrangement: daw_plan(labelled_map, cut_list) ~L262
- file: components/worker/tests/arrange/{test_run_arranger,test_schema,test_context,conftest}.py
- file: components/analysis/src/audio_analysis/arrange/{cutlist,daw_plan,stats,rules,checks,check_config}.py
- file: components/analysis/tests/arrange/{conftest,test_daw_plan,test_cutlist}.py   # build_map fixture; replay property test
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.cs + .Messages.cs (KeepProposal ~L175) + .Media.cs (GetSectionList ~L84)
- file: components/bff/src/Spectr.Data/Migrations/20261124223643_AddArrange.cs       # ck_arrange_proposals_status L128
- file: components/shared/aimusic_shared/models_arrange.py   # status constants / check mirror
- file: components/frontend-spectr-v2/src/features/arrange/types.ts                  # wire contract
- file: …/arrange/{arranger-chat-helpers.ts,StarterChips.tsx,ArrangerChat.tsx,ArrangerThread.tsx}
- file: …/arrange/{ProposalCard.tsx,ProposalRow.tsx,SectionRow.tsx,SectionBlock.tsx,EnergyStrip.tsx}
- file: …/arrange/{TakeToDawDialog.tsx,dawPlanExport.ts,api.ts,useArrangePageData.ts,proposalDiff.ts}
- file: components/frontend-spectr-v2/src/features/arrange/ArrangePage.tsx           # STARTERS skeleton list L36
```

### Facts verified in the code (2026-12-02)

- `_rule_line(f)` sends only `rule … : message`; `f["numbers"]` is never shown to the model (Part E).
- Soft rule ids in `rules.py`: `dj_intro`, `genre_length`, `repetition`, `contrast_overshoot`. Hard:
  `lean_before_drop`, `final_drop_fullest`, `best_and_locked`, `length`, `unit`.
- `proposal_stats` returns `{old_bars,new_bars,old_seconds,new_seconds,sections_changed}`; `stats` is jsonb
  passed through verbatim, so new keys need no BFF change.
- `daw_plan()` returns `[{n,text}]`; `plan_steps()` also carries `op`, and a property test replays the ops
  to reproduce the cut list. A step without `op` must be skipped by `replay`.
- `with_join` builds `{**cut_list, …}` so unknown keys survive a join re-render.
- Proposal status has a DB CHECK: `'pending','rendering','ready','failed'`.
- `sessionInFlight` (frontend `api.ts`) polls while any proposal is `pending` or `rendering`.
- `useArrangePageData` picks `latestReady`; `undoTarget` walks proposals — both must ignore sketches.
- `KeepProposal` only rejects `failed`; it must also reject `sketch`.
- Structure checks carry `fix_request` (e.g. "bring the first drop in earlier, by bar 80") for yellow rows.
- `STARTER_CHIPS` are static; `ArrangePage.STARTERS` is a separate hard-coded list for the loading skeleton.

### Gotchas

```text
- The Arranger never hears audio and never supplies trusted bar numbers: every number shown to the user
  is computed by audio_analysis.arrange from the cut list.
- schema classes use extra="ignore": a stray or malformed optional field must cost nothing. Holes,
  defends and directions are all optional; validate each item on its own and drop bad ones.
- No grades or scores on arrangement. Headline and brief state facts ("lands at 1:52"), never "better".
- jsonb blobs are snake_case end to end; DTO envelopes are camelCase. Don't re-case blobs.
- EF: after changing a CHECK constraint, mirror the status list in aimusic_shared and in the frontend
  ProposalStatus union. A write-path lookup must be tracked (no AsNoTracking in the query).
- A new mutating route is closed to guests by default (GuestGuard); keep it closed.
- Dramatiq: run_arranger has max_retries=0 because the turn was charged; never add a third LLM call.
- CSS Modules, no inline styles (dynamic widths excepted); TS strict + verbatimModuleSyntax.
- Files stay under ~500 lines: arranger_actor.py is 233 — put the directions/holes handling in
  arrange_lib/ (new modules), not in the actor body.
- Numpy<2 venv: $env:SPECTR_PYTHON='C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'.
```

## Data contracts

```jsonc
// Arranger reply (additions; all optional)
{ "reply": "…", "question": null,
  "proposal": { "summary": "…", "target_seconds": null, "order": [ … ], "changes": [ … ],
    "holes":   [ { "after_item": 7, "bars": 16, "kind": "breakdown",
                   "brief": "Kick out, pad and a filtered lead; let it breathe before the last drop.",
                   "why": "No section has drum share under 0.5, so nothing lean can go before the drop." } ],
    "defends": [ { "rule": "dj_intro", "reason": "A radio edit trades the DJ intro for a faster start." } ] },
  "directions": [ { "name": "Safe", "summary": "…", "order": [ … ], "changes": [ … ], "holes": [], "defends": [] },
                  { "name": "Bold", … }, { "name": "Weird", … } ] }     // proposal XOR directions XOR question

// cut_list (addition)                       // stats (additions)
"holes": [ { "at_dst_bar": 160, "bars": 16,  "headline": "Your first drop now lands at 1:52 instead of 3:10.",
             "kind": "breakdown",            "listener": { "first_drop": { "old_bar": 112, "new_bar": 64,
             "brief": "…", "why": "…" } ]                     "old_s": 190.3, "new_s": 111.6 } | null,
                                                           "beat_intro": { "old_bars": 8, "new_bars": 32 } | null },
// finding (addition)                        "direction": { "group": "<assistant message id>", "name": "Bold" } | absent
"defence": "A radio edit trades the DJ intro for a faster start."

// daw_plan step (addition)
{ "n": 6, "text": "Write a new 16-bar breakdown and insert it at bar 161: Kick out, pad and…", "kind": "write" }
```

```ts
// types.ts additions
export type ProposalStatus = 'sketch' | 'pending' | 'rendering' | 'ready' | 'failed';
export interface Hole { at_dst_bar: number; bars: number; kind: SectionKind; brief: string; why: string }
export interface CutList { /* … */ holes?: Hole[] }
export interface DawStep { n: number; text: string; kind?: 'write' }
export interface Finding { /* … */ defence?: string }
export interface ProposalStats { /* … */ headline?: string;
  listener?: { first_drop: { old_bar: number; new_bar: number; old_s: number; new_s: number } | null;
               beat_intro: { old_bars: number; new_bars: number } | null };
  direction?: { group: string; name: 'Safe' | 'Bold' | 'Weird' } }
```

## Implementation Blueprint

### Desired tree (★ new)

```
components/analysis/src/audio_analysis/arrange/
  holes.py ★            # normalize_holes(song_map, cut_list, raw) -> list[dict]; with_holes(cut_list, holes)
  stats.py              # + listener facts + headline
  daw_plan.py           # + write steps; replay skips steps without op
  __init__.py           # export normalize_holes, with_holes
components/analysis/tests/arrange/test_holes.py ★, test_stats.py ★ (or extend), test_daw_plan.py (+)
components/worker/app/arrange_lib/
  schema.py             # ArrangerHole, ArrangerDefence, ArrangerDirection; XOR validator
  feedback.py ★         # rule_line(f) with numbers, WAY_OUT, retry_feedback(hard)
  directions.py ★       # check each direction, dedupe, pick survivors
  persist.py            # NewProposal.status; complete_message(proposals=[…])
  context.py            # retry text "This is your last try."
components/worker/app/arranger_actor.py      # wire holes, defends, directions; MAX_TOKENS
components/worker/prompts/arrange/Arranger.md  # 1.2.0
components/worker/tests/arrange/test_feedback.py ★, test_directions.py ★, test_run_arranger.py (+), test_schema.py (+)
components/shared/aimusic_shared/models_arrange.py   # PROPOSAL_SKETCH + check mirror
components/bff/src/Spectr.Data/Migrations/<ts>_ArrangeSketchStatus.cs ★
components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.Directions.cs ★   # POST …/render
components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.Media.cs          # GET …/markers.mid
components/bff/src/Spectr.Bff/Services/MidiMarkers.cs ★                    # pure SMF writer
components/bff/tests/…/ArrangeDirectionsTests.cs ★, MidiMarkersTests.cs ★, ArrangeMediaTests.cs (+)
components/frontend-spectr-v2/src/features/arrange/
  holes.ts ★ (holeSlots for a row), HoleBlock.tsx ★, nextVersionBrief.ts ★, NextSessionCard.tsx ★,
  energyShape.ts ★ (energy per unit for a cut list), DirectionCards.tsx ★,
  arranger-chat-helpers.ts (chips, directionsText), StarterChips.tsx, ProposalCard.tsx, ProposalRow.tsx,
  ArrangerThread.tsx, TakeToDawDialog.tsx, dawPlanExport.ts, api.ts, useArrangePageData.ts, types.ts
  __tests__/ for every ★ + updated ones
CLAUDE.md               # Arrange section: holes, sketches, markers route, render route
```

### Ordered tasks

**1. Analysis — holes (`holes.py`).**
```python
KINDS = ("intro", "groove", "build", "breakdown", "drop", "outro"); MAX_HOLES = 2; HOLE_BARS = (8, 64)
def normalize_holes(song_map, cut_list, raw) -> list[dict]:
    # raw item: {after_item:int, bars:int, kind:str, brief:str, why:str}
    # after_item -1 → at_dst_bar 0; i → pieces[i].dst_bar + pieces[i].bars; out of range → drop
    # NOTE the order the LLM sent and cut_list.pieces line up 1:1 only when normalize_order kept the count —
    #   the caller passes `raw` only in that case (same guard _check uses for reasons); otherwise snap to
    #   the nearest piece boundary by cumulative bars of the RAW order
    # bars: round to the unit, clamp to HOLE_BARS; kind not in KINDS → drop; empty brief/why → drop
    # two holes at the same bar → keep the first; sort by at_dst_bar; keep MAX_HOLES
def with_holes(cut_list, holes) -> dict:   # copy; omit the key when holes is empty
```
Tests: boundary mapping, −1 and last index, unit rounding, clamps, bad kind dropped, duplicates, max 2,
whole-sections songs, `with_join` keeps holes.

**2. Analysis — listener facts + headline (`stats.py`).**
- `first_drop`: first bar in the ORIGINAL that belongs to a section with `kind_guess == "drop"`; in the
  proposal, the `dst_bar` of the first piece taken from any drop section (offset inside the piece counts).
  Seconds = `downbeat_s + bar * bar_s` for the original, `bar * bar_s` for the proposal (the render starts
  on bar 1). `None` when the song has no drop or the proposal has none.
- `beat_intro`: reuse `checks.beat_intro(kick_bars, n, drop_bar)` on the original, and on the proposal's
  per-bar kick list (`[kick_bars[b] for b in target_timeline(cut_list)]`). `None` without `kick_bars`.
- `headline(listener, stats)` per D5; uses `mmss`. Exact sentences (tested):
  `Your first drop now lands at {new} instead of {old}.` · `The song now runs {new} instead of {old}.` ·
  `The beat-only intro is now {new} bars instead of {old}.` · `{n} sections changed; the length is the same.`
- `proposal_stats` returns the old keys unchanged plus `listener` and `headline`.

**3. Analysis — DAW plan write steps (`daw_plan.py`).** After the existing steps, for each hole in bar
order append `{n, text, kind: "write"}` with **no `op`**; its bar = `at_dst_bar + 1 + (bars of earlier
holes)`. Text: `Write a new {bars}-bar {kind} and insert it at bar {bar}: {brief}`. `replay` skips steps
without `op`. `daw_plan()` passes `kind` through. Extend the property test: replay still reproduces the
cut list when holes exist.

**4. Worker — schema.** `ArrangerHole`, `ArrangerDefence(rule, reason ≤ 200)`, `ArrangerDirection` (same
fields as a proposal + `name: Literal["Safe","Bold","Weird"]`). `holes`/`defends` are parsed with a
`mode="before"` validator that keeps only items that validate (never raises). `ArrangerReply` gains
`directions: list[ArrangerDirection] | None` (2–3); validator: at most one of question / proposal /
directions.

**5. Worker — retry feedback (`feedback.py`, Part E).**
```python
WAY_OUT = {"lean_before_drop": "put a section with lower energy or no drums right before that drop, or add a hole there",
           "final_drop_fullest": "end on the drop with the highest energy, or drop the weaker one",
           "best_and_locked": "use every best/locked section once at full length",
           "length": "add or remove whole phrases until the total is inside the range",
           "unit": "use offsets and lengths that are multiples of the unit and fit inside the section"}
def rule_line(f) -> str:      # "rule lean_before_drop at section E: <message> [energy_before=0.71, limit=0.55] — way out: …"
def retry_feedback(hard) -> str:   # the lines + "This is your last try."
```
`numbers` values are rounded to 2 dp and capped at 6 keys. `_unsatisfied_text` in the actor is unchanged.

**6. Worker — holes + defences in `_check` / `_persist`.** After a clean `_check`:
`cut_list = aa.with_holes(cut_list, aa.normalize_holes(song_map, cut_list, raw_holes))`; for each soft
finding whose `rule` has a defence, set `finding["defence"]`. `render_arrangement` already calls
`aa.daw_plan(labelled_map, cut_list)`, so write steps appear with no change there — add a test that proves it.

**7. Worker — directions (`directions.py` + actor + persist, Part G).**
- `_converse`: when `reply.directions` is set, check each with `_check`; drop hard-breakers and duplicates
  (same normalized order as another direction or as the latest proposal). ≥ 2 left → sketches. Exactly 1 →
  treat as a normal proposal. 0 → one retry with `retry_feedback` of the first direction's breaks; a second
  failure → the existing "couldn't satisfy" reply.
- `persist.complete_message(..., proposals: list[NewProposal])`: creates all rows in the same tx with
  consecutive ordinals; `NewProposal.status` is `sketch` for directions and `pending` otherwise;
  `stats.direction = {group: str(message_id), name}`; `message.proposal_id` = the first sketch. Only
  `pending` proposals are enqueued for render.
- `MAX_TOKENS = 6000`.

**8. Prompt `Arranger.md` → 1.2.0.** Add, in the existing voice:
- *When moving pieces cannot fix it* → add a hole: where (`after_item`), how long, what kind, what to make,
  and the measured reason. Max 2. Never use a hole when an existing section can do the job. A hole is a
  note to the producer; the proposal still plays without it.
- *Soft rules* (list the four ids with one line each): breaking one on purpose is allowed; say why in
  `defends`.
- *Directions*: only when the request asks for directions/options. Safe = the smallest change that fixes
  the named problem; Bold = a clearly different shape; Weird = a surprising but rule-clean idea. They must
  differ in order, not only in wording.
- *Problem requests* ("the middle drags", "it's just a loop"): name which bars you think the problem is,
  from the numbers, in `reply`.
- Update the output block with `holes`, `defends`, `directions`.

**9. DB + shared + BFF (Part G, H).**
- Migration `ArrangeSketchStatus`: drop and re-add `ck_arrange_proposals_status` with `'sketch'` added
  (raw SQL in `Up`/`Down`; `Down` first sets any `sketch` rows to `failed`). Mirror in `models_arrange.py`.
- `POST /api/arrange/proposals/{id}/render` (owner, flag): 409 `arrange_not_a_sketch` unless status is
  `sketch`; flip to `pending`, save, enqueue `render_arrangement` on `arrange`; on enqueue failure mark
  `failed` and return `QueueUnavailable()` (pattern in `ArrangeEndpoints.Proposals.cs`). Free — the turn
  that produced the sketch was already charged. `KeepProposal`: also 409 for `sketch`.
- `GET /api/arrange/proposals/{id}/markers.mid` next to `GetSectionList`: labels from the overlaid song
  map, tempo from `song.tempo`. `MidiMarkers.Build(tempo, markers[(bar, text)])` → type 0, 480 PPQ: tempo
  meta, time signature 4/4, a marker meta (FF 06) per piece where the section changes, per hole
  (`WRITE: {bars}-bar {kind}`), and `End`; end-of-track. File name `arrange-{slug}-p{ordinal}-markers.mid`.
- Tests: byte-level SMF test (header, VLQ delta for a bar > 127 ticks, marker text UTF-8), each 4xx, the
  render happy path with the fake queue, Keep rejects a sketch, `GuestGuardInventoryTests` unchanged.

**10. Frontend — chips (Part D).** `STARTER_CHIPS` becomes two groups:
- `PROBLEM_CHIPS`: "Middle drags" → `The middle drags. Find where it loses energy and tighten it.` ·
  "Get to the drop sooner" · "Ending fizzles" · "Too long" · "It's just a loop" →
  `It feels like one loop. Give it a shape, and tell me what I need to write.` · "Nothing stands out".
- `FORMAT_CHIPS`: the existing six.
- `checkChips(songMap)`: one chip per yellow check with a `fix_request` (label = check name, request =
  `fix_request` with a capital and a full stop), shown first, max 2.
- A **"3 directions"** toggle button beside the chips: when on, a chip or typed request is sent through
  `directionsText(request)` = `Give me three directions (Safe, Bold, Weird) for this: {request}`.
- Update the skeleton list in `ArrangePage.tsx` to the new labels.

**11. Frontend — holes (Part A).** `holeSlots(cutList)` → `[{afterPieceIndex, hole}]`. `ProposalRow`
renders a `HoleBlock` between section blocks at each slot: fixed width (it takes no time), hatched
background, mono text `WRITE {bars}`, tooltip/popover with kind, brief and why. It must not shift the
time→pixel mapping of the row: `positionMap.ts` is built from pieces only — render holes as absolutely
positioned overlays at the boundary's x, not as flex children. `ProposalCard`: a "To write" list under the
chips. Hidden while Ears First (trust PRP) is hiding annotations.

**12. Frontend — headline + WHY (Part C, F).** `ProposalCard`: `stats.headline` above the summary;
`whyOpen` defaults to true for the first arranger proposal of the session; a defended soft finding renders
`note: {message}` then `Arranger: {defence}`.

**13. Frontend — directions (Part G).** `energyShape(songMap, cutList, unit)` → number[] (mean of
`energy_bars` over the proposal timeline per unit). `DirectionCards` renders, in the thread under the
assistant message whose `proposalId` is a sketch, one card per proposal sharing `stats.direction.group`:
name, summary, headline, length, a small bar silhouette (reuse `EnergyStrip` drawing), "To write" count,
and **Hear this one** → `useRenderSketch` → POST render. Rendering/ready sketches show their state and a
"Show" link that selects the proposal. `sessionInFlight`, `latestReady`, `undoTarget`, the history cursor
and the proposal row ignore `sketch` proposals; ordinals may therefore skip in the visible history.

**14. Frontend — Next-Version Brief (Part B).** `nextVersionBrief(proposal, songMap)` →
`{ headline, moves: [{n,text,minutes}], writes: [{n,text,bars,kind,minutes}], totalMinutes, text }`.
`NextSessionCard` opens when Keep succeeds (and from a "Your next session" button on a kept card): the
headline, "Move" list, "Write" list, `About {total} min of work — a rough guess`, buttons **Copy**,
**Download .md**, **Take to DAW**, **Markers (.mid)**. Zero moves and zero holes → "This proposal matches
your project — nothing to do." `text` is the plain-text version (also used by Download).

**15. Frontend — Take to DAW (Part H).** A "Markers (.mid)" row via `downloadArrangeFile`, with the line
"Section names on the timeline in most DAWs. Ableton Live ignores MIDI markers — use the section list."
Write steps (`kind: 'write'`) get a pencil icon and are tickable like any step.

**16. Docs.** CLAUDE.md Arrange section + routes. Archive this PRP on success.

## Validation Gates

```powershell
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'
& $py -m ruff check components/analysis/src/audio_analysis/arrange components/worker/app
& $py -m pytest -q components/analysis/tests/arrange components/worker/tests/arrange components/shared/tests
cd components/bff; dotnet build; dotnet test --filter "FullyQualifiedName~Arrange|FullyQualifiedName~MidiMarkers|FullyQualifiedName~GuestGuard"
dotnet ef database update --project src/Spectr.Data --startup-project src/Spectr.Bff
cd ../frontend-spectr-v2; npx tsc -b; npm run lint; npx vitest run src/features/arrange
$env:SPECTR_PYTHON = $py; ./scripts/test-changed.ps1 -Full        # checkpoint
```

**Live pass (required), song "46":** start the stack per `docs/STARTUP.md`.
1. Tap "Middle drags" → a proposal with a headline; WHY is open.
2. "It's just a loop" on a short/loop-like upload (or ask "add a breakdown before the last drop") → at
   least one WRITE block; it sits on a section boundary; the render length equals the proposal length.
3. Turn on "3 directions" + "Tighten" → 2–3 cards, no audio rendered (check `arrange_renders` has no new
   rows) → "Hear this one" renders exactly one.
4. Keep → Your next session opens; Copy and Download work; minutes add up.
5. Take to DAW → write steps listed and tickable; Markers (.mid) downloads; open it in a hex viewer or
   Reaper and confirm tempo and marker names.
6. Read `llm_calls` (purpose='arrange') for the directions turn: note tokens and cost in a Post-execution
   note here.

## Anti-patterns

- Don't render silence, a click or a placeholder for a hole. The proposal audio is the user's audio only.
- Don't let the LLM write the headline, the minutes, or any bar number shown to the user.
- Don't make holes, defends or directions required fields; old-style replies must still pass.
- Don't render all three directions "to be helpful" — the point is one render per pick.
- Don't add a third LLM call anywhere in a turn.
- Don't grade: no "better", no score, no red. Green/yellow and facts only.
- Don't put new logic into `arranger_actor.py` or `ArrangerChat.tsx` bodies beyond wiring.

## Risks & follow-ups

- Holes depend on the Arranger's judgment of "can't be fixed by moving"; it may overuse them. The cap of 2,
  the "never when an existing section can do it" rule and the live pass are the guard. Follow-up: a
  deterministic "no lean section exists" detector that proposes the hole itself (fits the rules-only PRP).
- Directions triple the output tokens of one turn; measure before the price is set.
- Manual edits drop holes (D2). Follow-up: re-anchor holes to the piece that follows them.
- Ableton users get nothing from the marker file; the .als export PRP covers them.
- Follow-ups from the brainstorm that build on this: Did It Land? (compare v2 with the kept plan), the v2
  slot, plan pinned to the song page, the Arranger remembering the last plan.

## Confidence

**7/10.** Parts A–F and H are additive and well bounded (optional fields, pure functions, one endpoint).
Part G (sketch status) is the risk: it adds a status that every list, cursor and poll on the page must
ignore. It is ordered last in each layer so it can be cut without touching the rest.

## Coordination note (2026-12-02, from the structure-detection/failsafes session)

- The LLM gateway changed in the working tree: a call now makes at most 2 timed-out attempts in total
  (a timeout on the primary goes straight to the fallback model). New helper
  `app/llm/settings.py::llm_actor_time_limit_ms(calls=1)`. `run_arranger` makes up to two gateway calls:
  switch its `time_limit` to `llm_actor_time_limit_ms(calls=2)` in task 7 and re-check the value against
  `TIMEOUT_S`.
- That session adds no EF migration. It edits `src/api/types.ts` (Phase7Data, VerdictsListResponse) and
  `src/features/results/*`; nothing under `features/arrange/`.
- Shared files (`app/runlog/hooks.py`, `app/dramatiq_app.py`, `src/api/types.ts`): additive edits in their
  own hunks, no reformatting. When committing, stage only this PRP's own paths (never `git add -A`).
