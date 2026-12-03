name: "Take your fixes to your DAW — Ableton device presets from the chain you are hearing"
description: |
  The chain a producer has auditioned in the browser (Listen rack, or a Coach Mix / saved preset on the
  report) can be downloaded as Ableton Live device presets for the stock devices: EQ Eight, Compressor,
  Saturator, Utility and Limiter. They drop the files on their master and have the same settings without
  retyping numbers. Nothing is rendered and no set is ever read or written. Where a device cannot match
  the browser (compressor feel, saturation curve), the screen says so before the download.
  Optional later step, off by default: a DAWproject file (EQ + compressor only) for other DAWs.
  This is the "DAW preset export (.adv/.als)" item in PRPs/deferred-work.md.

**Status: DRAFT, written 2026-12-02. Not approved for build.**

---

## Goal

On `/listen-rack/$versionId`, and on the report wherever a full chain is shown (Coach Mix, a saved
preset), a button **Take to your DAW** opens a dialog that lists what will carry over and how closely,
then downloads `spectr-<song>-chain.zip`:

```
spectr-night-drive-chain/
  1 EQ Eight.adv
  2 Compressor.adv
  3 Utility (width).adv
  4 Limiter.adv
  5 Utility (output gain).adv
  SPECTR chain.adg          # milestone 2: the same devices as one Audio Effect Rack
  README.txt                # every number, SPECTR value next to device value, and what is approximate
```

The producer unzips it and drags the files onto the master track in Live, in the numbered order.

## Why

- Today the hand-off is text: the DAW Plan (`features/results/export-generator.ts`) and the JSON rack
  export (`useRackPresetActions.onExport`). An 8-band EQ plus a compressor is about 45 numbers to retype.
  Typing is where the audition and the project drift apart.
- It keeps the product rule intact: the producer decides and makes the change. SPECTR hands over
  settings; it does not render audio and never touches a set.
- It is the safe first step into Ableton files. A standalone preset has no id space to corrupt (see
  "What was verified"), unlike writing into an `.als` (PRPs/arrange-als-export.md).

## What (user-visible behaviour)

### Where the button is

| Surface | Control | Chain that is exported |
|---|---|---|
| Listen rack toolbar (`RackTabV2` `Toolbar`), next to the JSON ↧ ↥ buttons | **Take to your DAW** | The rack as it is right now (`rs.order`, `rs.mod`), including ticked fixes and hand edits |
| Report: `PresetChainModal` footer (opened from Send to Listen rows) | **Take to your DAW** | The chain shown in the modal (Coach Mix or a saved preset) |

The existing **DAW Plan** buttons and the JSON export stay exactly as they are. This is an added button.
The button is hidden when `GET /api/daw-export/enabled` says off, and on the mock (no-audio) Listen route.

### The dialog, state by state

- **Checking** (preview request in flight): "Checking what carries over…"
- **Ready**:
  - Title: **Take this chain to your DAW**
  - Lead: "These files hold the settings you're hearing now. Nothing is rendered and your project isn't
    touched. You drop them in yourself."
  - One row per device, in chain order, with a match label and notes under it:
    - `1 · EQ Eight · 4 bands` — **Close match** — "Same frequencies and gains. Bell widths can differ
      slightly." (after calibration is recorded: **Measured match** — "Within 0.5 dB of what you heard.")
    - `2 · Compressor` — **Approximate** — "Same threshold, ratio and level. Attack and release will feel
      different: check it by ear." plus, when it applies, "SPECTR's knee was 30 dB; Compressor stops at
      18 dB."
    - `3 · Saturator` — **Approximate** — "Same drive amount. The curve is the nearest one Live has, not
      the same curve." plus "Tone and asymmetry are not carried over." when either is non-zero.
    - `· Utility (width)` — **Same settings** (or **Close match** with "Bass mono uses Live's own
      crossover." when the mono-maker is on).
    - `· Limiter` — **Close match** — "Same ceiling. Live's limiter reacts differently on peaks."
    - `· Utility (output gain)` — **Same settings**.
  - **Not in these files** (only when present): "Reverb, Delay: no preset is made for these. Their
    settings are in the README." The list names each enabled module that has no device mapping.
  - Always, one line: "Advice for single tracks (kick, bass, vocal…) isn't in these files. It's in your
    DAW Plan." On the report the words "DAW Plan" open the existing export modal.
  - How to use it: "In Live 11.3 or newer: unzip, then drag the files onto your master track in the order
    they're numbered. To keep them, copy them into User Library › Presets › Audio Effects."
  - Button: **Download for Ableton Live (.zip)**.
- **Nothing to export** (no mappable module is on, or every one is at a do-nothing setting): "Nothing in
  this chain can be carried over yet. Turn on EQ, Compressor, Saturator, Width, Limiter or Output Trim
  first." No download button.
- **Failed**: "Couldn't build the files. Try again." with **Try again**.
- A band or value outside a device's range is clamped and said plainly in that row, with both numbers:
  "The 3.5 kHz band was −18 dB in SPECTR; EQ Eight stops at −15 dB."

Free: no credits, no AI call, no queue. Guests can use it on their demo song (see Owner decisions).

### Success Criteria

- [ ] Each template round-trips byte-identical when no value is changed (load → write → compare).
- [ ] For every exported device: gunzip → parse → the element tree has the same tags in the same order as
      the template, every `Pointee` / `*AutomationTarget` / `*ModulationTarget` id is still `0`, and only
      the attributes in the mapping table differ.
- [ ] Golden files for a fixed set of chains (Coach Mix shape, all six devices, clamped values, reordered
      chain) match exactly.
- [ ] Mapping unit tests pass, including the Web Audio makeup-gain calculation against known values.
- [ ] `POST /api/versions/{id}/rack/daw-export`: owner gets a zip; another user's version is 404; an
      empty chain is 422; a malformed or oversized body is 400; `?preview=true` returns the report JSON.
- [ ] No path, user name or machine name appears in any template or output (test greps the bytes).
- [ ] Frontend dialog shows all four states and posts the current rack, not the stored draft.
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] **Owner check in Live 11 (required, tests cannot prove it):** every `.adv` loads with no warning,
      shows the numbers in the README, and the calibration in Task 9 is recorded with errors inside the
      stated tolerances. The feature flag stays off in production until this is written into this PRP.

## What was verified, and what was not

Verified on this machine on 2026-12-02 by reading files Live itself wrote (Live 11.3.11 install, Core
Library, the owner's User Library, and a Live 11 set in the dev library). Structure only was read; none of
Ableton's own content is copied into the repo.

| Fact | Source |
|---|---|
| `.adv` is gzip XML: `<?xml …?>` then `<Ableton MajorVersion="5" MinorVersion="11.0_11300" SchemaChangeCount="3" Creator="Ableton Live 11.3.11" Revision="…">` with **one child: the device element itself** (`<Eq8>`, `<Saturator>`, …). There is no wrapper element. | `Core Library/Defaults/Audio Effects/Saturator.adv`, `User Library/Defaults/Audio Effects/EQ Eight.adv` |
| In a preset, **every** `Pointee`, `AutomationTarget` and `ModulationTarget` has `Id="0"` (137 of them in the EQ Eight preset, 31 in Saturator, 120 in a factory rack) and there is no `NextPointeeId`. Live assigns ids on load. So the unique-id rules that corrupt sets do not apply to preset files. | same files + `Core Library/Racks/Audio Effect Racks/…/*.adg`; an Ableton-hosted Live 12.1 `.adg` shows the same |
| `.adg` is `<GroupDevicePreset>` → `Device/AudioEffectGroupDevice Id="0"` (its `Branches` empty), `PresetRef`, `BranchPresets/AudioEffectBranchPreset Id="0"/DevicePresets/AbletonDevicePreset Id="n"` → `OverwriteProtectionNumber`, `Device/<DeviceTag Id="0">`, `PresetRef/AbletonDefaultPresetRef` (empty `Path`, `DeviceId Name="StereoGain"`), plus `MixerPreset`. | factory rack `.adg` |
| Line endings differ between files (LF in Core Library, CRLF in a Windows-saved preset). Keep whatever the template has. | same |
| Preset files embed the path they were saved to (`LastPresetRef/…/FileRef/Path`, `RelativePath`). A factory rack carries a staff member's home folder. Templates must be scrubbed. | factory rack `.adg` |
| Parameter storage (each is `<Name><Manual Value="…"/>…</Name>`): see the mapping table. Compressor `Threshold` is linear amplitude (range 0.000316–1.995); Utility `Gain` is linear (max 56.23 = +35 dB); `StereoWidth` 0–4 (1 = 100%); EQ Eight `Freq` 10–22000, `Gain` ±15, `Q` 0.1–18, `AdaptiveQ` true in the owner's files, `AdaptiveQFactor` 1.12. | a Live 11.3.11 set in `data/audio/als/` + the two presets |
| EQ Eight band `Mode`: 0 low cut 48, 1 low cut 12, 2 low shelf, 3 bell, 4 notch, 5 high shelf, 6 high cut 12, 7 high cut 48. | `C:\Users\badmin\projects\TranceGen\docs\ableton-integration.md` §4.6, matches an open-source C# reader |
| Web Audio `BiquadFilterNode`: peaking is the RBJ peaking filter with `alpha = sin(w0)/(2Q)`, `A = 10^(G/40)`; shelves ignore Q (fixed slope S = 1); lowpass/highpass Q is **in dB** (`linear Q = 10^(Q/20)`). | W3C spec, "Filters characteristics"; `features/listen-rack/eqResponse.ts` already implements it |
| Web Audio `DynamicsCompressorNode`: fixed 6 ms look-ahead, adaptive release, and a **built-in makeup gain** that depends only on threshold, knee and ratio. Chromium: `fullRangeMakeupGain = pow(1 / saturate(1, k), 0.6)`. | W3C spec; Blink `DynamicsCompressorKernel.cpp` |
| Presets and sets saved by a newer Live do not open in an older one; older content opens in newer. | Ableton help centre (read via search excerpt) |
| A device file can be dragged from Explorer/Finder straight into a set. | Ableton manual, "Working with Instruments and Effects" |
| DAWproject: a zip of `project.xml` + `metadata.xml`; only `Project@version` and `Application` are required, so a master channel with devices is schema-valid. Built-in `Equalizer` (bands: `type` highPass/lowPass/bandPass/highShelf/lowShelf/bell/notch, `Freq`, `Gain`, `Q`, `Enabled`), `Compressor` (`Threshold`, `Ratio`, `Attack`, `Release`, `InputGain`, `OutputGain`, `AutoMakeup`; **no knee**), `Limiter`, `NoiseGate`. Nothing for saturation or width. Hosts listed by the project: Bitwig Studio 5.0.9, Studio One 6.5, Cubase 14, Cubasis 3.7.1, VST Live 2.2, n-Track 10.2.2. **Ableton Live is not one of them.** | `github.com/bitwig/dawproject` README and `Project.xsd` |

**Not verified** (each has a task or a check below):

- Whether EQ Eight's bell with Adaptive Q off equals the RBJ bell at the same Q. No published measurement
  exists. The calibration measures it.
- Integer values of Saturator `Type`, Compressor `Model` and `LookAhead`, Limiter `Lookahead`. Expected to
  follow the order shown in Live's UI; the template import prints them and the Live check confirms.
- Utility's width law above 100% (is side gain simply the width value?). Calibration measures it.
- Whether a composed `.adg` (device presets inserted into a saved rack template) loads. Milestone 2 is
  gated on the owner's check.
- Whether a Live 11.3 preset opens on macOS and in Live 12 unchanged. Expected yes; nobody has tried it.
- Which DAWproject hosts turn the built-in EQ/compressor into their own stock devices. Only Bitwig says
  it supports them. No maintained .NET writer exists; a Python one exists (MIT, early, not on PyPI) and is
  not needed for a file this small.

## Decisions taken (ASSUMED, reversible)

| # | Decision |
|---|---|
| D1 | **Export what the user is hearing**: the client sends the chain in the request body. The server never reads `rack_drafts` or `rack_presets` for this (the autosaved draft lags the knobs). On the report the client sends the chain it is showing. |
| D2 | **Generated in the BFF**, no worker round trip: gzip + XML + zip are a few milliseconds of .NET. Precedent: Arrange's `GetDawPlan` / `GetSectionList` (`ArrangeEndpoints.Media.cs`) build files in the endpoint. Stateless: no table, no stored object, nothing for deletion to cover. |
| D3 | **Templates saved once from Live by the owner, values filled in.** The code never authors device XML. Only `Manual Value` attributes (and a few plain `Value` flags) in the mapping table change. |
| D4 | **Six devices**: EQ Eight, Compressor (not Glue: its attack/ratio/release are stepped), Saturator, Utility for width, Limiter, Utility for output gain. Limiter and trim are included because Coach Mix chains actually contain them (`solve_lib/rack_schema.py` maps `limiter` and `gain`, and has no saturation op at all). |
| D5 | Modules with no device (DJ filter, gate, bitcrusher, pan, tremolo, delay, reverb, pitch) are listed on screen and written into the README as numbers. Never silently dropped. |
| D6 | A module is skipped as "does nothing" when: it is off; trim at 0 dB; width at 1.0 with both gains 0, no mono-maker, mono off; EQ with no enabled band that changes the signal; compressor at ratio 1 with 0 makeup; saturator at mix 0. `masterBypass` is ignored (it is an A/B switch, not a setting). |
| D7 | Chain order is carried by file numbering (and by device order in the rack file). The user's reordered chain is respected. |
| D8 | Milestone 1 ships the numbered `.adv` files. Milestone 2 adds the single `.adg`; if Live rejects the composed rack, M2 is dropped and M1 stands. |
| D9 | Target **Live 11.3+** (the template's `MinorVersion`). The screen says so. Live 10 and 11.0–11.2 are not supported. |
| D10 | DAWproject is designed here (Task 10) but **not built in the first pass**: it covers only EQ and compressor, only one host is confirmed to map them, and the owner has no host to check it in. |
| D11 | Behind feature flag `daw_export_enabled` (`false` / `true` / comma-separated user ids, same grammar as `arrange_enabled`), seeded `false`. |

## Owner decisions needed

1. **Save the templates (blocks the build, about ten minutes).** Steps in Task 1.
   `ASSUMED: the owner does this before the build starts.`
2. **Committing the scrubbed templates to the public repo.** They are default-state stock-device presets
   saved by the owner; sharing presets is normal practice. `ASSUMED: yes.`
3. **Guests.** `ASSUMED: open to guests` (`.AllowGuest()`), because it is a file built from the guest's
   own demo chain, costs no AI spend, stores nothing, and shows the product's last step. Costs one line in
   `GuestGuardInventoryTests.FrozenMarkers`. Say "closed" and the marker and that line are left out.
4. **The single rack file (M2).** `ASSUMED: try it; keep it only if the Live check passes.`
5. **DAWproject.** `ASSUMED: not built now.` Build it only if someone can open the result in a host
   (Bitwig's demo can open files).
6. **Where the button goes on the report.** `ASSUMED: PresetChainModal only`, so the Improvement Plan tab
   layout does not change.

## All Needed Context

```yaml
# The chain: shape, real DSP, ranges
- file: components/frontend-spectr-v2/src/features/listen-rack/chain.ts
  why: The currency. Chain = { order: string[], modules: {id: {enabled, ...params}}, masterBypass }.
- file: components/frontend-spectr-v2/src/features/listen/audio/state.ts
  why: Param types and defaults per module (EqBand, CompressorState, SaturationState, WidthState,
       LimiterState, TrimState). EQ default Q 1.4; comp default knee 30.
- file: components/frontend-spectr-v2/src/features/listen-rack/data.ts
  why: UI ranges (EQ gain +/-24 dB, Q 0.1-18; comp knee 0-40, attack 0-250 ms, release 0-1000 ms;
       width 0-2; mono-maker 0-400 Hz; limiter ceiling -12..0; trim -24..+12). 487 lines: grep, don't read.
- file: components/frontend-spectr-v2/src/features/listen/audio/effects/{eq,compressor,saturator,width,limiter,trim}.ts
  why: What each module really does. eq.ts: 8 serial BiquadFilters, a disabled band becomes a flat peaking.
       compressor.ts: DynamicsCompressorNode + makeup gain + parallel mix. saturator.ts: WaveShaper,
       DC blocker, tone tilt shelves at 320 Hz / 3.2 kHz (+/-6 dB), output trim, mix. width.ts: M/S matrix
       + low-passed side subtraction (mono-maker).
- file: components/frontend-spectr-v2/src/features/listen/audio/dsp/{curves,msMatrix,limiterMath}.ts
  why: curves.ts constants: k = 1 + 4*drive (tanh, arctan, sinefold, tube), 1 + 2*drive (softclip),
       1 + 9*drive (hardclip); every curve is normalised to +/-1 at x = +/-1.
       msMatrix.ts: L = gM*M + gS*w*S, R = gM*M - gS*w*S.
- file: components/frontend-spectr-v2/src/features/listen-rack/eqResponse.ts
  why: The Web Audio biquad maths already written and tested. The Python calibration script ports it.
- file: components/worker/app/solve_lib/{rack_schema.py,preset_compiler.py}
  why: What a Coach Mix chain can contain (eq, comp, limiter, ms, trim), and that per-stem advice goes
       to coach_meta.targets / leftover_advice, never into the master chain.
- file: components/worker/app/fix_rack_actor.py
  why: Where the server proposal is stored: RackPreset(source='analysis', chain_json, coach_meta).

# BFF patterns to mirror
- file: components/bff/src/Spectr.Bff/Endpoints/RackPresetEndpoints.cs
  why: The route group /versions/{versionId}/rack, OwnsVersion probe, .AllowGuest() usage, JsonElement bodies.
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.Media.cs
  why: Results.File(bytes, contentType, downloadName) for a generated attachment; Slug helper in ArrangeProjection.
- file: components/bff/src/Spectr.Bff/Services/ArrangeAccess.cs
  why: Flag resolution: config key first, then the 60 s flag cache; Resolve(raw, userId, isGuest) grammar.
       Note it returns false for guests: this feature needs its own guest branch.
- file: components/bff/src/Spectr.Data/Migrations/20261124223643_AddArrange.cs   # lines ~196-225: flag seed SQL
- file: components/bff/src/Spectr.Bff/Endpoints/ErrorEnvelope.cs                  # ErrorEnvelope.Build
- file: components/bff/src/Spectr.Bff/Services/IRateLimiter.cs + Endpoints/AccountEndpoints.cs  # CheckAsync usage
- file: components/bff/src/Spectr.Bff/Spectr.Bff.csproj                           # DemoAssets item: how runtime assets ship
- file: components/bff/tests/Spectr.Bff.Tests/RackPresetEndpointsTests.cs         # NewClient/Authenticate/CreateVersion helpers
- file: components/bff/tests/Spectr.Bff.Tests/GuestGuardInventoryTests.cs         # FrozenMarkers: add one row if guests are open

# Frontend patterns to mirror
- file: components/frontend-spectr-v2/src/features/arrange/TakeToDawDialog.tsx    # Radix Dialog + Portal layout
- file: components/frontend-spectr-v2/src/features/arrange/dawPlanExport.ts       # authenticated fetch -> blob -> download, slugify
- file: components/frontend-spectr-v2/src/features/arrange/api.ts                 # useArrangeEnabled: the enabled-flag query
- file: components/frontend-spectr-v2/src/features/listen-rack/{RackTabV2.tsx,useRackPresetActions.ts,ListenRackPage.tsx}
  why: Toolbar (lines ~71-110) and where currentChain is built (ListenRackPage ~188). ListenRackPage is
       508 lines: add at most two lines there.
- file: components/frontend-spectr-v2/src/features/results/{PresetChainModal.tsx,SendToListenCard.tsx}

# Safety knowledge (read, do not import)
- file: C:\Users\badmin\projects\TranceGen\docs\ableton-integration.md   # section 4: rules 1, 3, 6, 7, 8
- file: C:\claude-workspace\TranceFinisher\tools\alslib.py               # _is_pointee, pointee_ids, check, save

# External
- url: https://webaudio.github.io/web-audio-api/#filters-characteristics
- url: https://webaudio.github.io/web-audio-api/#DynamicsCompressorNode
- url: https://chromium.googlesource.com/chromium/blink/+/master/Source/platform/audio/DynamicsCompressorKernel.cpp
  why: saturate(), kneeCurve(), kAtSlope(), fullRangeMakeupGain. Read it before writing WebAudioCompressor.cs.
- url: https://www.ableton.com/en/manual/live-audio-effect-reference/
- url: https://github.com/bitwig/dawproject     # README + Project.xsd (Task 10 only)
```

### Overlap with other PRPs

- `PRPs/arrange-als-export.md`: builds a whole new `.als` for Arrange. Different goal and different
  files; shares only the knowledge that Ableton XML is gzip and that ids are dangerous in sets. No shared
  code: that port is Python in `audio_analysis.arrange`, this is C# in the BFF. No conflict.
- `PRPs/automix-verified-chain.md` (ON HOLD): its output is "a Listen-rack chain plus the DAW plan". If it
  is ever built, its chain exports through this feature with no change, because the input is any `Chain`.
- `PRPs/listen-dsp-rack-capabilities.md`: the control surface reference. It names
  `features/listen/rackManifest.ts`, which no longer exists; `listen-rack/data.ts` is the live copy.
- `PRPs/arrange-leave-with-a-plan.md`: Arrange markers and next-session brief. No overlap.
- `PRPs/archive/2026-06-27_solve-deterministic-fix-rack.md` and `…listen-plan-apply-fixes-*.md`: define
  the chain and the per-fix overlay this PRP exports. Nothing there writes DAW files.
- `PRPs/deferred-work.md` line 102 lists this feature as deferred; strike it when this PRP is archived.

### Known Gotchas

```text
# Ableton preset files
- Never build device XML by hand. Load the template, change attribute values, write it back.
- Write with whitespace preserved and formatting disabled so an unchanged template is byte-identical:
  XDocument.Load(stream, LoadOptions.PreserveWhitespace) and XmlWriterSettings { OmitXmlDeclaration = true,
  Encoding = new UTF8Encoding(false), NewLineHandling = NewLineHandling.None }. Emit the declaration line
  yourself, copied from the template (Live writes encoding="UTF-8" in capitals; .NET writes "utf-8").
- Numbers: invariant culture, at most 10 significant digits, no exponent ("0.4463838041"). Booleans are
  "true"/"false" lowercase. A comma decimal separator on a non-English server would produce a preset Live
  rejects: there is a test that runs the writer under culture "de-DE".
- All Pointee/AutomationTarget/ModulationTarget ids stay "0". Do not number them. (In a set they must be
  unique and below NextPointeeId; cloning devices inside a set has corrupted sets. A preset has neither
  problem, which is why this PRP writes presets and never sets.)
- Fill ParameterA and ParameterB of each EQ Eight band with the same values (B is the second channel in
  L/R and M/S modes), and force device Mode 0 (stereo), GlobalGain 0, Scale 1, AdaptiveQ false. A template
  saved from the owner's default EQ carries the owner's own defaults otherwise.
- Compressor: set GainCompensation false. Web Audio's own makeup is added to Gain explicitly.
- Scrub templates: no attribute may contain "/Users/", "\Users\", "Documents", the machine user name or a
  home path. Blank the offending Path / RelativePath values (factory racks carry empty ones) and re-check
  in Live. The import script fails if anything is left.
- The preset shows the file name as the device's preset name in Live. Keep names short and plain.
- A template is tied to the Live version that saved it. Live 11.3 templates open in 11.3+ and 12.
  Never save templates from Live 12: Live 11 users could not open the result.

# The mapping (the real risk)
- Web Audio lowpass/highpass Q is in dB. SPECTR stores it in the same `q` field as bell Q. Convert:
  linear Q = 10^(q/20). A SPECTR high-pass at q 0.7 is linear Q 1.084, a slight bump, not Butterworth.
- Web Audio shelves ignore Q. Export shelf Q 0.7071 whatever the band's q says.
- The browser compressor adds makeup gain on its own. Exporting only `makeupDb` gives a quieter result
  in Live. Compute the built-in makeup and add it.
- Web Audio's knee starts AT the threshold and extends above it. Assume Live's knee is centred on the
  threshold: Live threshold = SPECTR threshold + knee/2, where knee is the clamped (<= 18 dB) value.
  Calibration item C5/C6 confirms or flips `knee_is_centered`.
- SPECTR's saturation curves are normalised (output 1 at input 1), so low-level signal is boosted by
  k/f(k). That boost is what "drive" means here; map it to the Saturator's Drive in dB.
- The AudioContext runs at the device rate (44.1 or 48 kHz); the DAW project may differ. Biquad shapes
  near the top octave depend on sample rate. Tolerances above 10 kHz are wider for this reason.

# This repo
- A new mutating /api route is closed to guests by default (GuestGuard). Opening it needs .AllowGuest()
  AND a row in GuestGuardInventoryTests.FrozenMarkers.
- EF: this PRP adds one migration that only seeds a feature flag (raw SQL, ON CONFLICT DO NOTHING). Other
  sessions have uncommitted work: create the migration last, stage only this PRP's paths, never `git add -A`.
- BFF Docker build context is components/bff only: templates must live inside it (DemoAssets precedent).
- Results page: `.rdx *` resets margins and padding of anything rendered inside ReportView. The dialog
  uses a Radix Portal, so it is outside that scope. Do not render it inline.
- Frontend: TS strict + verbatimModuleSyntax; CSS Modules; no inline styles; downloads via an
  authenticated fetch -> blob (never a ?t= URL: the route does not end in /audio).
- BFF tests need Postgres; the mapping and writer tests must not (plain xUnit facts, no factory).
```

## Data contracts

```jsonc
// POST /api/versions/{versionId}/rack/daw-export            -> application/zip (attachment)
// POST /api/versions/{versionId}/rack/daw-export?preview=true -> the report below (JSON)
// body (<= 64 KB):
{ "format": "ableton-live", "name": "Coach Mix", "chain": { "order": [...], "modules": {...}, "masterBypass": false } }

// report (camelCase envelope)
{ "format": "ableton-live", "minLiveVersion": "11.3", "calibrated": false,
  "devices": [
    { "n": 1, "module": "eq", "device": "EQ Eight", "file": "1 EQ Eight.adv", "summary": "4 bands",
      "match": "close",                       // "same" | "measured" | "close" | "approximate"
      "notes": ["Same frequencies and gains. Bell widths can differ slightly."],
      "clamped": [{ "what": "3.5 kHz band gain", "spectr": "-18.0 dB", "device": "-15.0 dB" }] } ],
  "notExported": [{ "module": "reverb", "label": "Reverb", "reason": "No preset is made for this." }],
  "rackFile": "SPECTR chain.adg" }            // null until milestone 2
// errors: 400 invalid_chain | 400 unsupported_format | 404 | 422 daw_export_empty | 429 | 404 when flag off

// GET /api/daw-export/enabled -> { "enabled": true, "formats": ["ableton-live"] }
```

```jsonc
// components/bff/src/Spectr.Bff/DawAssets/ableton-live11/calibration.json (shipped, read once at startup)
{ "verified": false, "liveVersion": null, "measuredOn": null,
  "eq8": { "bellQScale": 1.0, "cutQScale": 1.0, "shelfQ": 0.7071 },
  "compressor": { "kneeIsCentered": true, "modelIndex": 0, "lookAheadIndex": 0 },
  "utility": { "widthLaw": "sideGain" },
  "saturator": { "typeIndex": { "tanh": 2, "arctan": 1, "softclip": 1, "hardclip": 5, "sinefold": 4, "tube": 0 } },
  "limiter": { "lookaheadMs": [1.5, 3.0, 6.0] } }
```

### Mapping table (SPECTR module → Live device)

`[T]` marks the tolerance promised after calibration. Until `verified` is true the EQ shows "Close match".

| SPECTR | Live element (`…/Manual Value`) | Rule | Match |
|---|---|---|---|
| **eq** band `type` peaking / lowshelf / highshelf / highpass / lowpass / notch | `Eq8/Bands.i/ParameterA+B/Mode` | 3 / 2 / 5 / 1 / 6 / 4. `bandpass`, `allpass`: band left off, named in notes | |
| band `enabled` (and module enabled) | `…/IsOn` | as is | |
| band `freq` 20–20000 | `…/Freq` (10–22000) | as is | same |
| band `gainDb` ±24 | `…/Gain` (±15) | clamp, report both numbers. Ignored for cut and notch types | same inside ±15 |
| band `q` 0.1–18, peaking and notch | `…/Q` (0.1–18) | `q × bellQScale` | [T] summed curve within ±0.5 dB 30 Hz–10 kHz, ±1.5 dB above, for gains within ±12 dB and Q ≤ 8 |
| band `q`, highpass / lowpass | `…/Q` | `10^(q/20) × cutQScale`, clamp | same [T] |
| band `q`, shelves | `…/Q` | `shelfQ` (0.7071) | same [T] |
| (fixed) | `Eq8/AdaptiveQ` false, `Mode` 0, `GlobalGain` 0, `Scale` 1 | constants | |
| **comp** `thresholdDb` −60..0 | `Compressor2/Threshold` (linear) | `10^((T + knee'/2)/20)` when `kneeIsCentered`, else `10^(T/20)`; `knee' = min(kneeDb, 18)` | [T] steady-state gain within ±1.0 dB for sine input −40..0 dBFS when knee ≤ 18; wider knees: approximate |
| `ratio` 1–20 | `…/Ratio` | as is | |
| `kneeDb` 0–40 | `…/Knee` (0–18) | clamp, report | |
| `attackMs` 0–250 | `…/Attack` (0.01–1000 ms) | `max(1, attackMs)` (Chromium floors attack at 1 ms) | approximate, not asserted |
| `releaseMs` 0–1000 | `…/Release` (1–3000 ms) | clamp to ≥ 1 | approximate (browser release is adaptive) |
| `makeupDb` −12..24 | `…/Gain` (±36 dB) | `makeupDb + 20·log10(webAudioMakeup(T, knee, ratio))`, clamp | part of the ±1.0 dB above |
| `mix` 0–1 | `…/DryWet` | as is | same |
| (fixed) | `GainCompensation` false, `Model` = `modelIndex` (Peak), `LookAhead` = `lookAheadIndex` | constants | |
| **sat** `drive` 0–1 + `curve` | `Saturator/PreDrive` (dB, ±36) | `20·log10(g0)`: tanh `k/tanh k`; arctan `k/atan k`; softclip `1.5k`; hardclip `k`; sinefold `kπ/2`; tube `1 + k` | [T] level within ±1 dB for a −30 dBFS sine; harmonics not compared |
| `curve` | `…/Type` | `typeIndex` (nearest named curve) | approximate, always |
| `outputTrimDb` −24..+12 | `…/PostDrive` (−36..0 dB) | clamp to ≤ 0, report | |
| `mix` | `…/DryWet` | as is | same |
| `oversample` | `…/Oversampling` | `none` → 0, else 1 | |
| `asymmetry`, `tone` | none | noted when non-zero | not carried |
| (fixed) | `ColorOn` false, `PostClip` false, `BaseDrive` 0 | constants | |
| **ms** `width`, `midGainDb`, `sideGainDb`, `mono` | `StereoGain/StereoWidth` (0–4) and `…/Gain` (linear) | `gM = 10^(mid/20)`, `gS = 10^(side/20)`, `w = mono ? 0 : width`; `StereoWidth = clamp(gS·w/gM, 0, 4)`; `Gain = gM` | [T] side-to-mid ratio within ±0.3 dB, level within ±0.1 dB (if `widthLaw` holds) |
| `monoMakerHz` 0–400 | `…/BassMono` true + `…/BassMonoFrequency` (50–500) | off at 0; clamp below 50, report | close (Live's crossover differs) |
| (fixed) | `MidSideBalanceOn` false, `Mono` false, `LegacyMode` false, `Balance` 0, `ChannelMode` as template | constants | |
| **limiter** `ceilingDb` −12..0 | `Limiter/Ceiling` (−24..0 dB) | as is | [T] output sample peak ≤ ceiling + 0.1 dB |
| `releaseMs` 1–500 | `…/Release` (ms), `AutoRelease` false | as is | approximate |
| `lookaheadMs` 0–10 | `…/Lookahead` (index) | nearest of `lookaheadMs` | approximate |
| (fixed) | `Limiter/Gain` 0 | constant | |
| **trim** `gainDb` −24..+12 | `StereoGain/Gain` (linear, 0–56.23) | `10^(gainDb/20)`; width 1, everything else neutral | same, ±0.05 dB |

## Implementation Blueprint

### Desired tree (★ new)

```
scripts/daw-calibration/ ★
  import_templates.py      # owner's saved .adv -> scrubbed XML templates in the BFF; prints enum values found
  make_signals.py          # calib_in.wav (sweep, stepped sines, L-only noise)
  compare.py               # renders the same chains through SPECTR's maths, compares with Live's bounces
  README.md                # the owner's step-by-step (Tasks 1 and 9), nothing else
components/bff/src/Spectr.Bff/
  DawAssets/ableton-live11/ ★
    EqEight.xml  Compressor.xml  Saturator.xml  Utility.xml  Limiter.xml  Rack.xml(M2)   # scrubbed, un-gzipped
    calibration.json
  Services/DawExport/ ★
    RackChain.cs             # typed, clamped read of the chain JSON (unknown modules kept by id for the report)
    WebAudioCompressor.cs    # port of saturate / kneeCurve / kAtSlope / makeup gain
    AbletonMapping.cs        # pure: module state -> DeviceSettings + notes + clamps (the table above)
    AbletonPresetWriter.cs   # template + DeviceSettings -> XML bytes -> gzip
    AbletonRackWriter.cs     # M2
    DawExportService.cs      # chain -> report; chain -> zip (ZipArchive); README text
    DawExportAccess.cs       # flag resolution incl. guests
  Endpoints/DawExportEndpoints.cs ★   # GET /daw-export/enabled, POST /versions/{id}/rack/daw-export
  DTOs/DawExportDtos.cs ★
  Program.cs                  # services + api.MapDawExportEndpoints()
  Spectr.Bff.csproj           # <EmbeddedResource Include="DawAssets\**\*" />
components/bff/src/Spectr.Data/Migrations/<ts>_AddDawExportFlag.cs ★
components/bff/tests/Spectr.Bff.Tests/DawExport/ ★
  AbletonMappingTests.cs  WebAudioCompressorTests.cs  AbletonPresetWriterTests.cs
  DawExportServiceTests.cs  DawExportEndpointsTests.cs  Golden/*.xml  Golden/*.txt
components/frontend-spectr-v2/src/features/daw-export/ ★
  DawExportDialog.tsx (+ .module.css)  api.ts  types.ts  matchLabels.ts
  __tests__/DawExportDialog.test.tsx  __tests__/matchLabels.test.ts
components/frontend-spectr-v2/src/features/listen-rack/{RackTabV2.tsx,ListenRackPage.tsx}   # button + 2 lines
components/frontend-spectr-v2/src/features/results/PresetChainModal.tsx                     # footer button
components/bff/README.md, CLAUDE.md, docs/runbook.md, PRPs/deferred-work.md                  # docs
```

### Ordered tasks

**1. Owner: save the templates (once).** In Live 11.3.x on Windows, in an empty set:
1. Drag each stock device from the browser onto an audio track without touching a control: EQ Eight,
   Compressor, Saturator, Utility, Limiter.
2. On each device's title bar click the save (disk) icon and name the preset `SPECTR template`. Live puts
   them under `Documents\Ableton\User Library\Presets\Audio Effects\<Device>\SPECTR template.adv`.
3. For milestone 2: select the Utility, press Ctrl+G to group it into an Audio Effect Rack, save the rack
   as `SPECTR rack template` (lands in `…\Presets\Audio Effects\Audio Effect Rack\`).
4. Run `python -I scripts/daw-calibration/import_templates.py "<User Library>\Presets\Audio Effects"`.
   It gunzips each file, checks the root is `<Ableton MinorVersion="11.0_…">` with the expected device tag
   and that all pointee-like ids are 0, scrubs paths, fails on any leftover personal string, writes
   `DawAssets/ableton-live11/*.xml`, and prints the template's `Type`, `Model`, `LookAhead` and `Lookahead`
   values. The raw `.adv` files stay in the User Library; they are never copied into the repo.

If the owner is away, the build can start Tasks 2–7 against a provisional EQ Eight template imported from
the owner's existing `User Library\Defaults\Audio Effects\EQ Eight.adv`, but nothing ships until all five
real templates are in.

**2. `RackChain.cs`.** Parse `chain` defensively: `order` strings (dedupe, ignore unknown ids for mapping
but keep them for `notExported` if their module is enabled), per-module numbers via `TryGetDouble`, reject
NaN/Infinity (400 `invalid_chain`), clamp to the `data.ts` ranges, missing params take `state.ts` defaults,
at most 8 EQ bands. Modules absent from `order` are appended in `DEFAULT_ORDER`.

**3. `WebAudioCompressor.cs`.** Port from the Blink source (read it first; the shape is):
```csharp
// thresholdLin = db2lin(T); kneeEndLin = db2lin(T + knee); slope = 1 / ratio
// kneeCurve(x,k) = x < thresholdLin ? x : thresholdLin + (1 - exp(-k*(x - thresholdLin))) / k
// k = binary search (0.1 .. 10000, 15 steps) so the dB slope of kneeCurve at kneeEndLin equals `slope`
// saturate(x,k)  = x < kneeEndLin ? kneeCurve(x,k)
//                : db2lin(lin2db(kneeCurve(kneeEndLin,k)) + slope * (lin2db(x) - (T + knee)))
// makeup = pow(1 / saturate(1, k), 0.6)                      // "empirical/perceptual tuning"
public static double MakeupDb(double thresholdDb, double kneeDb, double ratio);
public static double StaticOutDb(double inDb, double thresholdDb, double kneeDb, double ratio); // incl. makeup
```
Tests: ratio 1 → 0 dB makeup; threshold 0 → 0 dB; makeup rises as threshold falls; `StaticOutDb` equals
input below threshold plus makeup; default node values (−24, 30, 12) give a fixed number pinned in the test
after the first run and cross-checked once against a browser (`OfflineAudioContext`, 1 kHz sine at
−60 dBFS, measure output level: documented in the test's comment).

**4. `AbletonMapping.cs`.** One pure function per module returning
`DeviceSettings(string Template, string FileLabel, IReadOnlyList<(string XPath, string Value)> Values,
Match Match, List<string> Notes, List<Clamp> Clamped)` or `null` when the module does nothing (D6). All
notes are the exact sentences from "What". Tests per module: an expected-use case with hand-computed
values, a do-nothing case, a clamp case (EQ −18 dB, knee 30, mono-maker 30 Hz, trim into Saturator's
Output above 0), and bad input (band type `allpass`, negative Q).

**5. `AbletonPresetWriter.cs`.**
```csharp
byte[] Write(string templateName, IEnumerable<(string XPath, string Value)> values)
{
    var (declaration, doc) = Templates.Load(templateName);     // embedded resource, PreserveWhitespace
    foreach (var (path, value) in values)
    {
        var el = doc.Root!.XPathSelectElement(path)             // e.g. "Eq8/Bands.3/ParameterA/Gain/Manual"
                 ?? throw new DawExportTemplateException(path);  // template drift fails loudly, never silently
        el.SetAttributeValue("Value", value);
    }
    // declaration line + doc (formatting disabled, same newline as template) -> GZipStream
}
```
Tests: unchanged template is byte-identical after gunzip; structure check (same tag sequence, ids all 0,
only listed attributes differ); `de-DE` culture; a missing path throws; golden files; no personal strings.

**6. `DawExportService.cs` + endpoint.** `BuildReport(chain)` and `BuildZip(chain, name, songName)`.
Zip entries under `spectr-<slug>-chain/`, numbered in chain order; README.txt lists, per device, the
SPECTR value and the device value for every parameter, the notes, the not-exported modules with their
numbers, and the same "how to use it" lines as the dialog. Endpoint:
```csharp
// POST /api/versions/{versionId}/rack/daw-export[?preview=true]   (.AllowGuest() if owner decision 3 stands)
if (!await access.IsEnabledAsync(user, ct)) return Results.NotFound();
if (!await OwnsVersion(db, versionId, user.UserId(), ct)) return Results.NotFound();   // AsNoTracking is fine: no write
// rate limit: IRateLimiter.CheckAsync(actor, ip, "daw_export", 30, 1 min) -> 429 via ErrorEnvelope
// body > 64 KB or not an object -> 400 invalid_chain; format != "ableton-live" -> 400 unsupported_format
// report.Devices.Count == 0 -> preview: 200 with empty devices; download: 422 daw_export_empty
// log one structured line: daw_export {format, devices, notExported, guest} (no chain contents)
return preview ? Results.Ok(report) : Results.File(zipBytes, "application/zip", $"spectr-{slug}-chain.zip");
```
`DawExportAccess.IsEnabledAsync`: config `DawExport:Enabled` → flag `daw_export_enabled`; value `true`
enables everyone including guests; a user-id list enables only those users; anything else is off.
Endpoint tests (Postgres-gated, mirror `RackPresetEndpointsTests`): owner zip contains the expected entry
names and each `.adv` gunzips to XML with the right root; foreign version 404; flag off 404; empty chain
422; malformed 400; preview JSON shape; guest allowed (or 403 if the owner closes it); the inventory row.

**7. Migration `AddDawExportFlag`.** `INSERT INTO feature_flags (name, value, updated_at) VALUES
('daw_export_enabled','false', now()) ON CONFLICT DO NOTHING;` and the matching delete in `Down()`. Set
`DawExport__Enabled=true` in `appsettings.Development.json` only.

**8. Frontend.** `features/daw-export/`: `useDawExportEnabled()`, `previewDawExport(versionId, body)`,
`downloadDawExport(versionId, body, filename)` (POST with bearer header → blob → anchor click; copy the
shape of `downloadArrangeFile`). `DawExportDialog` props `{ open, onOpenChange, versionId, chain, name,
songName, onOpenDawPlan? }`; it requests the preview when opened and whenever `chain` changes while open.
`matchLabels.ts` maps `same|measured|close|approximate` to the four labels. `RackTabV2` gets an optional
`dawExport?: { versionId: string; songName: string }` prop and owns the open state; the chain is built
from `rs` at click time (`{ order: rs.order, modules: rs.mod, masterBypass: rs.masterBypass }`), so it is
always the live rack. `PresetChainModal` gets optional `versionId` and renders the button in a footer.
Tests: the four states; the request body equals the rack state at the moment of the click (change a knob
after mount, then click); hidden when the flag query says off; clamp lines render both numbers.

**9. Owner: calibration and the Live check (one sitting, about 40 minutes).**
1. `python scripts/daw-calibration/make_signals.py` writes `output/bff/<date>_daw-calibration/calib_in.wav`
   (44.1 kHz, 24-bit stereo): a 20 Hz–20 kHz log sweep at −12 dBFS; 1 kHz sine steps from −40 to 0 dBFS in
   2 dB steps, 1 s each; pink noise in the left channel only at −18 dBFS; a 1 kHz sine at −30, −18, −6 dBFS.
2. With the dev stack running, the script also posts ten fixed chains to the export endpoint and unpacks
   the presets as `C01 … C10`: bell +6 dB 1 kHz Q 1.4; bell −12 dB 3.5 kHz Q 4; low shelf +6 dB 120 Hz
   with high shelf −4 dB 8 kHz; high-pass 40 Hz q 0.7; compressor −24 dB 4:1 knee 6; compressor −24 dB
   12:1 knee 30; width 1.5; width 0.5 with mono-maker 120 Hz; saturator tanh drive 0.5 mix 1; trim −3 dB
   then limiter −1 dB.
3. In Live 11: new set at 44.1 kHz, ten audio tracks, the same `calib_in.wav` clip on each at bar 1, all
   faders at 0 dB, master empty. Drag `C01` onto track 1, `C02` onto track 2, and so on. Check each device
   opened without a warning and shows the README's numbers.
4. File › Export Audio/Video, Rendered Track: **All Individual Tracks**, 44.1 kHz, 24-bit, no dither, no
   normalise. Put the ten files in the same output folder.
5. `python scripts/daw-calibration/compare.py <folder>` aligns each bounce to the input, renders the same
   chain through SPECTR's maths (biquads with the spec's coefficients via `scipy.signal.lfilter`, the
   compressor's static curve, the M/S matrix) and prints, per chain, the worst error against the tolerance
   in the mapping table, plus suggested values for `bellQScale`, `cutQScale`, `kneeIsCentered`, `widthLaw`.
6. Put the suggested values into `calibration.json`, regenerate goldens, repeat 2–5 once. When every `[T]`
   line passes, set `verified: true`, `liveVersion`, `measuredOn`, and paste the table of errors into a
   "Post-execution" section at the end of this PRP. If a line cannot be brought inside tolerance, its
   device's label stays "Close match" or "Approximate" and the note says what differs; do not widen a
   tolerance to make it pass.
7. By ear: load song "46" v1 in the Listen rack with a Coach Mix applied, export, drop the presets on the
   master of that song's set, and A/B the bounce against the browser.

**10. DAWproject (designed, not built: see D10).** If approved later: `DawProjectWriter.cs` writes a zip
with `metadata.xml` and `project.xml`: `<Project version="1.0"><Application name="SPECTR" version="…"/>
<Structure><Channel role="master" audioChannels="2" id="id0"><Devices><Equalizer deviceRole="audioFX"
deviceName="EQ" …><Band type="bell" order="0"><Freq unit="hertz" value="…"/><Gain unit="decibel" …/>
<Q unit="linear" …/><Enabled value="true"/></Band>…</Equalizer><Compressor …><Threshold unit="decibel"/>
<Ratio unit="linear"/><Attack unit="seconds"/><Release unit="seconds"/><OutputGain unit="decibel"/>
<AutoMakeup value="false"/></Compressor></Devices></Channel></Structure></Project>`. Validate against
`Project.xsd` in a test. Screen wording: "Other DAWs (DAWproject): EQ and compressor only. Checked in
Bitwig Studio; other hosts may ignore the devices." Add `"dawproject"` to `formats` only after someone
has opened a file in a host.

**11. Docs.** `components/bff/README.md`: the endpoint, the templates, how to re-import after a Live
update. `CLAUDE.md`: two BFF key routes and one gotcha line (templates are filled, never authored).
`docs/runbook.md`: turning the flag on. Strike the deferred-work line. Archive the PRP after the owner
check.

### Integration points

```yaml
DATABASE: one migration seeding feature_flags.daw_export_enabled = 'false'. No tables, no columns.
STORAGE:  none. Files are built in memory per request (well under 100 KB) and never stored.
CONFIG:   DawExport:Enabled (env DawExport__Enabled) overrides the flag; true in Development only.
ROUTES:   GET /api/daw-export/enabled ; POST /api/versions/{versionId}/rack/daw-export[?preview=true]
QUEUES:   none. No worker change, no pipeline change: run_pipeline and its golden snapshots are untouched.
GUESTS:   POST is .AllowGuest() (owner decision 3) + one FrozenMarkers row. Cost per call: about 5 ms CPU.
```

## Validation Loop

```powershell
# dev loop
./scripts/test-changed.ps1 -Only bff,frontend
cd components/bff
dotnet build
dotnet test --filter "FullyQualifiedName~DawExport"                      # mapping + writer: no Postgres needed
dotnet test --filter "FullyQualifiedName~DawExport|FullyQualifiedName~GuestGuard|FullyQualifiedName~RackPreset"
dotnet ef database update --project src/Spectr.Data --startup-project src/Spectr.Bff
cd ../frontend-spectr-v2
npx tsc -b
npm run lint
npx vitest run src/features/daw-export src/features/listen-rack src/features/results/__tests__
# calibration tooling
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'
& $py -m ruff check scripts/daw-calibration
& $py -I scripts/daw-calibration/compare.py --self-test     # SPECTR maths vs known values, no Live files needed
# checkpoint
$env:SPECTR_PYTHON = $py; ./scripts/test-changed.ps1 -Full
```

Live pass: start the stack per `docs/STARTUP.md`, open a song in the Listen rack, tick two fixes, move one
EQ band by hand, click **Take to your DAW**, confirm the dialog shows the moved band's value, download,
unzip, and check with `python -I -c "import gzip,sys;print(gzip.open(sys.argv[1]).read()[:300])" "1 EQ
Eight.adv"`. Then the guest demo: same flow from `/` → demo → Listen. Then Task 9 in Live.

### Tests summary (expected / edge / failure per unit)

| Unit | Expected | Edge | Failure |
|---|---|---|---|
| `RackChain` | Coach Mix chain parses | reordered chain; missing params take defaults; 9 bands → 8 | NaN, string for a number, non-object |
| `WebAudioCompressor` | pinned default-node makeup | ratio 1, knee 0, threshold 0 | ratio < 1 clamps |
| `AbletonMapping` | each module's hand-computed values | every clamp; do-nothing modules; `mono` true; hp/lp Q in dB | unknown band type, unknown curve |
| `AbletonPresetWriter` | goldens; byte-identical unchanged template | `de-DE` culture; LF and CRLF templates | missing XPath throws; personal string in template fails |
| `DawExportService` | zip names and order; README numbers | only non-exportable modules on → empty | template resource missing |
| Endpoint | zip, preview | guest; flag as user list | 404 foreign, 422 empty, 400 malformed, 429 |
| Dialog | four states | chain edited after mount | preview 500 → Failed state |

Real material to check against: the owner's Live 11.3.11 install; the set and mix of song "46"
(`data/audio/als/2d18d82c-…/project.als`, 45 EQ Eights and 67 Compressors of the owner's own to compare
ranges with); `calib_in.wav` bounces from Task 9.

## Final checklist

- [ ] Five templates imported, scrubbed, committed; enum values printed by the import match `calibration.json`
- [ ] Mapping, writer, service, endpoint and dialog tests green; goldens reviewed by a human once
- [ ] No personal path in any shipped byte (test)
- [ ] Flag seeded `false`; Development config on; guest marker row added (or guests closed)
- [ ] `./scripts/test-changed.ps1 -Full` green
- [ ] Owner: presets load in Live 11 without warnings; calibration recorded; `verified` set honestly
- [ ] Existing DAW Plan and JSON export unchanged; README, CLAUDE.md, runbook updated; deferred-work line struck

## Anti-patterns

- Don't write device XML from strings, and don't add, remove or renumber elements inside a device.
- Don't read or write an `.als` here. This feature never opens a set.
- Don't export the stored draft or the server's proposal when the user is looking at a live rack.
- Don't call a device "same" because the numbers are the same. The label comes from the mapping table.
- Don't hide a clamp. Both numbers go on screen and in the README.
- Don't widen a tolerance to pass calibration, and don't set `verified` without the Live bounces.
- Don't put per-stem or sidechain advice into the master chain files.
- Don't add a worker actor, a table or stored files for this.
- Don't save templates from Live 12.

## Out of scope

- Writing into the user's set, or building a set (PRPs/arrange-als-export.md owns set writing).
- Per-stem / per-track presets (`coach_meta.targets`). They stay in the written plan. Note: the frontend
  type `FixRackCoachMeta` does not declare `targets` and no screen renders them today; fixing that is its
  own small task.
- Glue Compressor, Gate, Auto Filter, Delay, Reverb and the other creative modules.
- Live 10 and Live 12-native templates; other DAWs' native preset formats; plug-in formats.
- Fitting a wide Web Audio knee with an optimiser (the simple rule plus an honest label ships first).
- Replacing the browser's compressor with one that matches Live.
- Usage analytics beyond one log line.

## Risks

- **The owner's Live check is the only proof.** Tests show the XML is a template with new numbers; only
  Live shows it loads. The flag stays off until then.
- **EQ Eight may not be an RBJ bell.** If calibration cannot bring it inside ±0.5 dB with one Q scale, the
  label stays "Close match". The feature is still useful; the claim is smaller.
- **Compressor is approximate by nature.** If users read "Take to your DAW" as "sounds identical", the
  compressor is where that breaks. The row label and the README say it first.
- **Cross-platform and Live 12 loading are untested.** One Mac or Live 12 user's report could force a
  template change.
- **Composed racks (M2) may be rejected.** Planned for: M1 does not depend on it.

## Confidence

**7/10** for one-pass success of milestone 1 up to the owner check. The file format risk is low: the
structure was read from Live's own files, ids are all zero in presets, and the writer only changes
attribute values in a saved template. The points lost are for things code cannot settle: the three enum
orders, EQ Eight's bell shape and Utility's width law (all resolved by Task 9, which needs the owner and
Live), and the build being blocked until Task 1 is done. Milestone 2 alone is 5/10; DAWproject is not
scored because it is not built.
