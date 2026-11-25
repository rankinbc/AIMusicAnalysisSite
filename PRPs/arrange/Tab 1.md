# SPECTR Arrange — UI brief for Claude Design

Nov 24, 2026 · @Brian

Build two things in the SPECTR dark theme: a new **Arrange** page, where the AI rearranges a song and a chat listens to what the user wants, and a **Structure card** on the analysis report that leads there. Everything below is UI only; data and build detail come later.

Layout and interaction reference: [SPECTR Arrange — UI mockups](https://claude.ai/artifact/PuE9nXG8b4yVyikNvPyhna). Decisions and the cut-quality notes behind this brief: Planning notes.

## 0. Read first: take the look from the current code and the live site

Do not use the previously synced SPECTR design system; it is out of date. The look comes from the current frontend, `components/frontend-spectr-v2/` on the `solo` branch of `rankinbc/AIMusicAnalysisSite`, and from the live site, [spectrmix.com](https://spectrmix.com). Where the two differ, the code wins.

- **Tokens:** `src/styles/tokens.css`. Surfaces `--bg --bg-2 --surface --card --card-2 --card-hover --border --border-2`; accents `--cyan` (brand) `--violet --orange --red --green --yellow --blue`; text `--text --text-2 --muted --dim`; radii `--radius-sm --radius --radius-lg`; spacing `--space-1` to `--space-6`.
- **Global styles and utility classes:** `src/styles/global.css`. The dark background, `.card` / `.card-hd` / `.card-body`, `.pill` (tones `.cyan .violet .orange .red .green .yellow`), `.dot`, `.btn` (`.primary .ghost .sm .violet`), `.label` (uppercase mono eyebrow), `.mono` for **every number**.
- **Fonts:** Syne for text (stylistic sets ss01 and ss02 on) and JetBrains Mono with tabular numbers, both self-hosted in `public/fonts/`.
- **Shared components:** `src/ui/` (`CoverArt`, `Pill`, `ProgressTimeline`, `BrandMark`, `SpectrLogo` and others). Component styles are CSS Modules next to each component; no Tailwind, shadcn or other UI kits.
- Always on the dark surface (`background: var(--bg)`, `color: var(--text)`), never on white.
- **No letter grades (A–F) anywhere, and no `GradePill`.** SPECTR shows measured values and 0–100 scores only.
- Modals are Radix Dialog, toasts are Sonner, motion respects reduced-motion.
- If you need a primitive that does not exist (a section block, a lane), note it and propose one in the same visual language rather than bringing in a foreign style.

### Match these existing screens

Each new piece should feel like a sibling of a screen that already ships. Look at both the code and the live page for each:

| New piece | Should feel like | In the code (`src/`) |
| --- | --- | --- |
| The Arrange page layout | The Listen rack: a full-width workspace that never scrolls, not the song page's centered column | `features/listen-rack/ListenRackPage.tsx` and its CSS |
| The chat | The report's Coach chat (thread, composer, cap chip), under a different name | `features/results/CoachChat.tsx`, `CoachComposer.tsx`, `CoachCapChip.tsx` |
| The Original / Proposal flip | The song page's A/B quick-player: the audible row dominant, the other dimmed | `features/song/`, `routes/_app/songs.$songId.tsx` |
| The DAW plan | The report's Improvement Plan: numbered moves with ticks | `features/results/ImprovementPlanTab.tsx` |
| The reference picker | The reference profile picker and reference cards | `features/references/ReferenceProfileSelect.tsx`, `ReferenceCard.tsx` |
| The Structure card | The cards in the report's Track Info tab | `features/results/TrackInfoTab.tsx` |
| Dialogs (Start from a loop, Take to DAW) | The existing upload dialogs | `components/UnifiedUploadDialog.tsx`, `components/StemsUploadDialog.tsx` |

## 1. What this feature is

Arrange takes a song the producer already has and hands back a rearranged version they can hear, compare with the original, and take back to their DAW. A chat sits beside it to understand what they are going for ("a DJ-friendly 7-minute version", "the drop comes too late", "it drags in the middle").

How it behaves, which the design should make obvious:

- **The AI moves pieces; it never writes music.** It reorders, shortens, extends and repeats sections, and switches parts on or off. Every sound in a proposal comes from the user's own song.
- **The AI never hears the audio.** It reads the song's sections, energy and parts, and proposes. The user's ears are the real check, so listening and comparing must be the easiest things on the page.
- **Nothing changes until the user keeps it.** A proposal is a draft beside the original, never an overwrite.
- **It is a separate page, not part of the analysis flow.** Upload, report and Listen stay as they are. Arrange is optional, and it is not the core of the product.
- **Trance first.** The section forms and rules come from trance (classic 90s and modern). Say so in the page's language rather than pretending to cover every genre.

Tone: a calm, confident arranging assistant in a studio. Like the rest of SPECTR it is a little technical (bars, sections, mono numbers), never loud, and never a toy.

**This is not a DAW.** No piano roll, no mixer, no plugin or sound-design controls, no waveform editing, no recording. Those belong in the user's DAW.

## 2. Ways in

Arrange always works on one version of one song, so every way in lands on the page with a song and version already chosen.

| From | Affordance | Lands on |
| --- | --- | --- |
| Song page | `Arrange` in the identity header actions, plus `Arrange this version` in each version row's `⋯` menu | The chosen version (header: the current one) |
| Library card | `Arrange` in the card's menu | The song's current version |
| Report, Structure card | `Open in Arrange` (see section 8) | That version, with the card's flagged issue already filled in as the chat's first request |
| Top-level `Arrange` entry | A picker: choose a song and version from the library, or **Start from a loop** | The chosen version, or the loop flow below |

**Start from a loop.** The user brings a short idea (MIDI, a small `.als`, or a short bounce with optional stems) and the AI builds a full song from it, using only that material. Design a small dialog in the style of the existing upload dialogs: file drop, tempo and key (prefilled when detected, editable), the target form as starter chips (Club mix, Radio edit, Classic 90s structure), then `Build arrangement`. The result opens on the same Arrange page.

Do not design a blank-song or skeleton flow; it is out of scope for now.

## 3. Screen A: the Arrange page layout

A full-width desktop workspace like the Listen rack, not the centered column of the song page. The page itself never scrolls; the parts lanes scroll inside. There are four regions: a top bar, the arrangement stage (left, about 70%), the chat (right, about 30%), and a transport docked under the stage.

```
← Midnight Drive · v4 final master    [Ableton set + stems · 18 tracks]   138 BPM · A min   [Arrange like… ▾]  [Take to DAW]
┌ ARRANGEMENT STAGE ───────────────────────────────────────────┐ ┌ CHAT ────────────────────┐
│ bars  1    33    65    97   129   161   193   225   257              │ │ you: make it a DJ-friendly     │
│ energy ▁▂▂▃▅▆▇▇▅▂▁▁▃▅▇██▇▅▃▂▁   (+ reference shape, dashed)  │ │      7-minute version          │
│                                                                     │ │                                │
│ ORIGINAL  [intro 32][groove 32][break 32][build 16][drop 32][out 16]│ │ AI: Got it: longer DJ intro    │
│ PROPOSAL  [intro 32 drums][groove 32][break 48][build 16][drop 32]… │ │ and outro, same drops. Keep    │
│                                                                     │ │ the vocal breakdown?           │
│ PARTS          intro  groove  break  build  drop  outro             │ │                                │
│ Kick           ●      ●       ·      ●      ●     ●                 │ │ ┌ Proposal 2 ────────────────┐ │
│ Bass           ·      ●       ·      ◐      ●     ·                 │ │ │ Intro now 32 bars of drums; │ │
│ Lead           ·      ·       ◐      ·      ●     ·                 │ │ │ outro 32; 7:12 total        │ │
│ Pad            ·      ·       ●      ●      ●     ·                 │ │ │ [Keep] [Try another] [Undo] │ │
│ … (scrolls)                                                         │ │ └─────────────────────────────┘ │
├ TRANSPORT ────────────────────────────────────────────┤ │ [Club mix] [Radio edit]        │
│ ▶  0:00 / 7:12   [ ORIGINAL | PROPOSAL ]   ⇤ section  section ⇥      │ │ [DJ intro/outro] [Tighten] …   │
└────────────────────────────────────────────────┘ │ > tell it what you're after…  │
                                                                         └───────────────────────────────┘
```

- **Top bar:** `←` back to the song page; song title and version chip; a **capability badge** that says what the AI can change for this song (section 5); tempo and key in `.mono`; the **Arrange like…** reference picker (section 6); `Take to DAW` as the primary button (section 7).
- **Arrangement stage:** a shared bar ruler, the energy curve, the Original and Proposal section rows aligned on that ruler, and the parts lanes underneath.
- **Chat:** the conversation, proposals as cards in the thread, starter chips above the composer.
- **Transport:** play/pause, position in `.mono`, the **Original / Proposal** switch, and jump to previous or next section.

## 4. Screen A: the parts in detail

### 4.1 Section rows: Original and Proposal (the hero)

Two rows of section blocks on the same bar ruler, Original on top and Proposal below, so the change reads at a glance.

- **A block** shows its name (intro, groove, breakdown, build, drop, outro) and its length in bars in `.mono`. Width is proportional to bars.
- **Section type colour:** SPECTR's own colours, the same in every row and on the Structure card: grey for intro and outro, cyan for groove, build and drop (drops brightest), violet for breakdowns. No other hues. Section names are neutral and renamable in one click, because detected names (drop, breakdown) aren't reliable on real songs.
- **What changed** is marked on the Proposal row: *moved* (a thin connector back to where it came from in the Original), *lengthened* or *shortened* (the delta as `+16` / `−32`), *new from reused bars* ("from bars 97–112"), and *cut* (a gap marker on the Original row). Changed blocks get a white outline; unchanged blocks stay quiet.
- **Hover** shows bars start–end and time in `.mono`. **Click** moves the playhead there.
- **Before the first proposal**, only the Original row shows, with a muted line where the Proposal will appear.

### 4.2 Energy curve

A slim strip across the top of the stage, on the bar ruler: the Original's energy as a muted line and the Proposal's in `--cyan`. When a reference is chosen, its shape is a dashed overlay (section 6). It is what the user and the AI point at ("the energy dips too early"), so keep it legible, never decorative.

### 4.3 Parts lanes (stems and Ableton sets only)

One lane per part: the name from the user's own track or stem, plus a small role tag where known. One cell per section of the row being heard:

- `●` plays, `◐` plays a variant, `·` off.
- Cells the proposal changed are highlighted.
- Clicking a cell cycles it, which is a manual edit (4.6).
- **A lane plays its part's own stem,** so what the user hears is their own track, never synthesized MIDI.
- **Variants:**
  - *Filtered:* available on every lane that has a stem.
  - *Simple top line:* only on single-note parts (lead, bass, arp), played from samples of that part's own notes.
  - *Chords and pads:* on, off or filtered only.
- **A lane with no stem** (an Ableton set uploaded without stems, or one track missing its stem) can still be edited but can't be heard. Show it muted with "not heard yet · add stems"; its changes still go into the DAW plan.
- **Mix-only songs have no lanes.** Show one calm line instead: "This song is the mix only, so Arrange works with whole sections. Add stems or your Ableton set to change individual parts."

### 4.4 The chat

The chat understands what the user wants, then proposes. It is the Arranger, and its window copies the report's Coach: a grey panel with a near-black message space, the speaker's name in a left column, bordered message boxes with mono evidence chips, the Concise / Normal / Teach switch, the same input and send button, and a mono footer line. Only the avatar, the "● ASK THE ARRANGER" label (neon dark blue, #2f6bff) and the job differ.

- **It restates the goal** in one line before proposing ("Got it: longer DJ intro and outro, same drops.").
- **It asks at most one question**, and only when it matters, shown with two or three tap-to-answer replies ("Keep the vocal breakdown?" → `Keep it` / `Shorten it` / `Cut it`).
- **A proposal is a card in the thread:** a one-line summary; length old → new and the number of sections changed in `.mono`; actions `Keep`, `Try another`, `Undo`. A `Why?` disclosure lists each change with its reason and any rule it kept or broke.
- **While it works** (10–30 seconds) show a calm "Arranging…" state on the card and a shimmer on the Proposal row. Never a spinner over the whole page.
- **Starter chips** above the composer: `Club mix`, `Radio edit`, `DJ intro/outro`, `Tighten`, `Bigger last drop`, `Classic 90s structure`. A chip sends right away.
- **When the AI cannot do something** for this song, it says so plainly with the alternative ("This is only the mix, so I can't add a riser, but I can reuse the build from bar 96."). Design this as an ordinary reply, not an error.
- **Cost:** when credits are on, show the cost per proposal the way the Coach's cap chip does. When they are off, show nothing.

### 4.5 Listening and A/B: the core interaction

- The transport's **Original / Proposal** switch flips what is audible **at the same musical spot**: switching while in the Proposal's first drop jumps to the Original's first drop, not to the same second.
- The audible row is visually dominant (bright, a `Dot` "live" marker); the other is dimmed, as on the song page's A/B player.
- **Play from here:** clicking any block, in either row, plays from its start.
- Flipping must feel instant and physical. It is the most important interaction on the page.

### 4.6 Manual edits

Small, direct, never a full editor:

- Drag a Proposal block to reorder.
- Drag its right edge to resize. It snaps to whole chord cycles; show the cycle length ("8-bar cycle") while dragging.
- On hover: duplicate or remove a block.
- Click part cells (4.3).

Each edit applies to the current proposal and marks it "edited by you". An edit that breaks an arrangement rule is allowed: show a short note in the status line ("no lean section before drop 2"), never a blocker.

### 4.7 History

Every proposal and every manual edit is a step the user can return to. In the thread, each proposal card stays where it was produced, and a `Kept` marker shows which arrangement is the song's current one. The top bar has Undo and Redo. Keeping a newer proposal never deletes the older ones.

## 5. What the song lets Arrange change

What the AI can change depends on what the version has in the library. The top-bar capability badge says which case applies, and its popover explains it in one sentence with an `Add stems` / `Add Ableton set` link to the existing upload dialogs.

| The version has | Badge | The AI can | The user hears |
| --- | --- | --- | --- |
| Mix only | `Mix only · whole sections` | Reorder, shorten, extend and repeat sections; build a breakdown from quieter bars | The mix, spliced on bar lines |
| Stems | `Stems · 12 · hear every change` | All of the above, plus switch each stem on, off or filtered per section | Each stem's own bars |
| Ableton set, no stems | `Ableton set · 18 tracks · add stems to hear parts` | All of the above per track and clip, plus simple and filtered variants | Section changes from the mix, cut on the set's exact bar grid; part changes are shown but not heard |
| Ableton set + stems | `Ableton set + stems · hear every change` | Everything above, per track and clip | Every change, from the user's own stems |

An Ableton set with stems is the best case and should read that way.

Every proposal plays from the user's own audio, never from synthesized MIDI. Three quiet notes carry the rest:

- **Stems prompt (Ableton set without stems):** beside the lanes, "Add your stems to hear part changes", with the one step spelled out: in Live, *File → Export Audio/Video*, Rendered Track: *All Individual Tracks*, then drop the folder here. It links to the existing stems upload. Stems are matched to the set's tracks by name, so the design needs no mapping step. Dismissible.
- **Joins (any change cut from the mix):** cuts are joined with a short crossfade on the downbeat, and the outgoing section's reverb and delay ring on under it. When a jump may still sound abrupt, mark that join on the Proposal row with a small warning tick and a hover line ("this jump may sound abrupt").
- **Moved bars keep their sound:** a moved build keeps its original riser and automation. A moved block's hover line says where it plays from ("plays as at bars 97–112").

## 6. Arrange like my reference

The user picks one of their own reference tracks, and its structure (sections and energy curve) becomes the shape their song follows. Only the shape is used: no audio and no notes from the reference.

- **The picker** (`Arrange like… ▾` in the top bar) lists the user's reference tracks in the existing reference visual language: cover tile, title, artist, and BPM and length in `.mono`. Keep it consistent with `ReferenceProfileSelect`.
- **Unavailable references** stay listed but disabled with the reason ("still analyzing", "no sections detected").
- **No references yet:** the picker shows a short empty state linking to the References library.
- **Once chosen**, a thin third row, **Reference shape**, appears above Original. It is labelled with the track ("Reference: Artist — Title · 288 bars"), uses the same section colours and is drawn in its own bars. Its energy joins the curve strip as a dashed line.
- **A chip appears in the chat:** `Follow this shape`. The resulting proposal card adds a closeness line in `.mono` ("7 of 7 sections matched · first drop at bar 129, reference 121").
- **Clearing** the reference removes the row and the overlay; proposals made with it keep a small "shaped by" tag.
- One persistent line under the Reference row: "Only the reference's structure is used."

## 7. Taking it to the DAW

`Take to DAW` opens a dialog for the kept arrangement (or the current proposal if none is kept yet). It has three parts, the plan first because it works for every user in any DAW.

**The DAW plan (the main part).** The arrangement as a numbered list of moves to tick off, a sibling of the report's existing Improvement Plan in look and behaviour:

1. Make the intro bars 1–32, drums only (mute Lead, Pad, Bass).
2. Move the breakdown to start at bar 129.
3. Cut the second groove (bars 161–192).
4. Extend the outro to 32 bars by repeating bars 225–240.

Bar numbers and lengths are in `.mono`. Moves follow the song's order, top to bottom. Ticks are kept between visits. Actions: `Copy`, `Export as Markdown`, `Export as text`.

**Files.** Only what the version supports is shown; the rest is absent, not disabled.

| File | Shown for |
| --- | --- |
| Section list for DAW locators | Every song |
| Spliced audio of the new arrangement (WAV) | Mix only, or Ableton set without stems |
| Rendered arrangement from the stems (WAV) | Stems, or Ableton set + stems |
| MIDI per part per section, and an updated Ableton set | Ableton set |

**Save as a new version (optional).** One line with a button: "Add this arrangement to the song as v5", which then goes through the normal analysis flow. Offer it in every case. For an Ableton set without stems, add one line: part changes aren't in this render, because it is cut from the mix.

## 8. Screen B: the Structure card on the report

A card on the analysis report that shows the song's arrangement as measured, raises arrangement questions, and leads to Arrange. Every value is measured (SPECTR's analysis already detects sections and scores arrangement); none of it is AI.

```
┌ STRUCTURE ─────────────────────────────────────────── 7:46 · 268 bars · 8 sections ┐
│ [intro 16][groove 32][break 64][build 16][drop 32][groove 32][drop 48][out 28]  │
│  ▁▂▃▅▆▂▁▁▂▃▅▇█▇▅▆▇██▇▃▁                                                │
│ ● Phrases on 16/32 bars        7 of 8 sections        outro is 28 bars           │
│ ● First drop                   bar 129 · 3:43         late edge of usual (97–129)   │
│ ● DJ intro                     16 bars, melody at 9   aim for 32, drums only     │
│ ● Breakdown → drop contrast    +7.2 dB                in range                   │
│ ● Length                       7:46                   in range (6–9 min)         │
│                                                             [Open in Arrange ↗]  │
└────────────────────────────────────────────────────────────────────────┘
```

- **The section strip** uses the same block style and colours as the Arrange page, so the two read as one system. The energy line sits under it.
- **Checks** are rows of: a `Dot`, the check's name, the measured value in `.mono`, and a short plain note.
  - `--green`: fine.
  - `--yellow`: worth a look.
  - Never red or orange: these are arrangement questions, not mix problems, and they stay out of the findings severity system.
- **The checks:**
  - Phrases on 16/32 bars.
  - When the first drop arrives (bar and time).
  - DJ intro (length, and whether it is drums only).
  - DJ outro.
  - Breakdown-to-drop contrast.
  - Length against the genre's usual range.
- **Actions:** `Open in Arrange ↗` on the card. On each yellow row, a small `Fix in Arrange` link that opens the page with that request already in the chat ("make the intro 32 bars of drums").
- **No overall arrangement score and no grade.** The only score on the report remains the mix score.
- **Placement:** in the report's Track Info tab, where the measured detail lives. When at least one check is yellow, also show a one-line teaser on the report's default view ("2 arrangement checks worth a look · Structure →"). Propose the teaser's exact spot; it must never compete with the findings.
- **States:**
  - Sections still detecting: skeleton strip plus "Detecting sections…".
  - No sections detected: the card collapses to one muted line.
  - Genre outside trance: show the genre-neutral checks only (phrases, first drop, intro, outro), with a muted note that the length and contrast ranges are tuned for trance.

## 9. Global states

| State | Render |
| --- | --- |
| Loading the song | Skeletons for the top bar, the section row and the energy strip on the dark surface; the chat shows its starter chips greyed until ready |
| Preparing (first open of a version) | Reading the song's sections and parts takes a moment: show "Getting your song ready…" on the stage with a calm progress line; the chat stays usable for typing a first request |
| Ready, no proposal yet | Original row only, the muted placeholder where the Proposal appears, and a short chat greeting that names what it can change for this song (section 5) and offers the starter chips |
| Arranging | The "Arranging…" card and the Proposal-row shimmer (4.4); the user can keep listening to the Original and can cancel |
| AI unavailable or out of budget | A quiet banner in the chat ("Arranging is unavailable right now"); listening, manual edits and Take to DAW keep working |
| Proposal rejected by the rules twice | An ordinary chat reply saying what it couldn't satisfy, with a suggestion to rephrase or relax a constraint; never an error toast |
| Version not analyzed yet | Send the user back to the song page with one line: "Arrange needs this version's analysis first" and a link to start it |
| No sections detected | A short explanation and the option to start from this song as a loop instead |
| Error loading | `← Song` plus a calm "Couldn't open this song in Arrange." with Retry |

**Narrow screens.** Like the Listen rack, the Arrange page needs a desktop-width screen. Below that, show a friendly full-page note with the song's section strip, read only, and "Open Arrange on a larger screen." The Structure card on the report must work on a phone: the strip scrolls sideways and the checks stack.

## 10. Hierarchy and feel

1. **Hearing the difference comes first.** The Original / Proposal flip and play-from-here are the core of the page; they must feel instant and physical.
2. **The change reads at a glance.** Someone glancing at the two section rows should see what moved, grew, shrank or went, before reading any text.
3. **The chat is a collaborator, not the main stage.** It sits to the side, talks in short lines, and puts its results on the stage rather than in long messages.
4. **The user's song is never at risk.** Proposals are drafts, the Original is always one click away, and every step can be undone. The design should feel safe to experiment in.
5. **Numbers are sacred.** Bars, times, BPM, key, dB: all in `.mono`, measured, never invented.
6. **Calm, not loud.** Restrained accents: `--cyan` for live and proposal, section-type hues kept soft, `--yellow` for "worth a look", `--red` only for real failures.
7. **Small manual edits, never a DAW.** If a control starts to look like Ableton, it belongs in the user's DAW instead.

## 11. Out of scope (do not design)

- Changes to upload, analysis, the report's existing tabs, the Coach, or the Listen rack, beyond the Structure card, its teaser, and the `Arrange` entry points.
- A piano roll, note editing, a mixer, sound design, plugins, effects or automation.
- Recording: no microphone humming and no MIDI keyboard input.
- Starting a song from a blank skeleton, or the AI writing new parts.
- Mastering.
- Comparing ideas across versions ("your best drop is in v7").
- Linking report findings to Arrange (other than the Structure card), a Coach-to-Arrange handoff, an arrangement diff in the version Compare dialog, or a demo-song proposal.
- Sharing, comments or any social layer.
- Data, endpoints and build detail.

## 12. Deliverables wanted

- [ ] The full **Arrange page** on desktop in the SPECTR dark theme, using the real components, with a proposal on screen.
- [ ] The **section rows** with every change marker: moved, lengthened, shortened, new from reused bars, cut, and the abrupt-join tick.
- [ ] The **Original / Proposal A/B** treatment: audible and dimmed rows, and the transport switch.
- [ ] The **parts lanes** for stems and for an Ableton set (`● ◐ ·` cells, changed cells, a "not heard yet · add stems" lane and the stems prompt), and the mix-only stage with no lanes.
- [ ] The **chat**: greeting, restated goal, a one-question turn with quick replies, a proposal card (collapsed, and with `Why?` open), the Arranging state, an "I can't do that here, but…" reply, and the starter chips.
- [ ] **Manual edits:** dragging a block, resizing with the cycle snap, and the rule-break status note.
- [ ] The **capability badge** in all four cases, with its popover.
- [ ] **Arrange like my reference:** the picker (with disabled and empty states), the Reference shape row and the dashed energy overlay, and the closeness line on a proposal card.
- [ ] The **Take to DAW** dialog: the DAW plan, the files for each case, and the save-as-version line.
- [ ] The **Start from a loop** dialog.
- [ ] The **Structure card** on the report (all yellow-row and green-row variants, detecting, no-sections and non-trance states), its teaser on the report's default view, and the card on a phone.
- [ ] The **global states** from section 9 and the narrow-screen note.

Stay within the component and token vocabulary in section 0. If something needs a primitive that does not exist (a section block, a lane cell), note it and propose one in the same visual language.
