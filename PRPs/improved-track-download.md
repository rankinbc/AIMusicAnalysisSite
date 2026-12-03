name: "Get your improved track — a clip of your song with the recommended fixes, then the whole song from the rack"
description: |
  Milestone 1 (for everyone who can see a report, first-time visitors included): as soon as an analysis is
  done, the report offers a short clip of the visitor's OWN song with the recommended mix-bus fixes applied.
  They flip between the original clip and the improved clip at matched loudness, read exactly which fixes
  are in it and why, and download it. The clip is made in the visitor's browser by the Listen audio engine
  running in an OfflineAudioContext; nothing is uploaded and nothing new is stored.
  Milestone 2 (signed-in users): the full-length file for the chain the user has auditioned and edited on
  the Listen rack, made the same way, then uploaded, measured and stored on preview-master's pipeline.
  One engine in both milestones: the server never re-implements the rack.

**Status: DRAFT, written 2026-12-02, revised the same day after an owner correction. Not approved for build.**

Owner context (2026-12-02): (1) the earlier "No rendered file" decision is reversed: "I want to be able to
give the user an improved track back so they will want to use my product." (2) On the first draft's guest
default (closed, pre-made demo file only): "No they should be able to download a clip of their song with the
AI recommended improvements based on the findings after an analysis." The standing rule "no automatic changes
to the user's mix" keeps its meaning: the upload is never altered or replaced; the clip and the file are
extra audio the user chooses to play and download.

---

## Owner decisions needed

| # | Decision | Default if the owner says nothing |
|---|---|---|
| 1 | **Who gets the clip.** | `ASSUMED:` everyone who can open a report: a first-time visitor from `/analyze` (who is a guest account with a real version, see "What was verified"), a demo guest, a registered user. Listening AND downloading are free, with no account, no credit price and no count limit (a re-make costs the server nothing). |
| 2 | **Which fixes go in.** | `ASSUMED:` only the fixes the measurement rules attach to findings (`source = rule_engine`, aimed at the whole mix). They exist for every analysis the moment the report opens and cost no LLM budget. Fixes from LLM specialists arrive later and only for some accounts; they are left to Milestone 2 (the rack). **Wording consequence:** these fixes are rule-based, not written by a language model, so the screen says "recommended fixes", not "AI". If the owner wants the word AI on screen, the clip must wait for specialist fixes and spend guest LLM budget; not recommended. |
| 3 | **Clip length and part.** | `ASSUMED:` 45 seconds (flag `improved_clip_seconds`), the loudest sustained part of the song by the report's own loudness-over-time data; the user can pick another part on a computer. |
| 4 | **Where it is made.** | `ASSUMED:` in the visitor's browser, both milestones. M1 uploads and stores nothing. Reasons in "Where the audio is made". |
| 5 | **Sign-up line under the clip (guests only).** | `ASSUMED:` one quiet sentence, no modal, no gate: "This clip is free to keep. An account adds the whole song with these fixes, and the rack where you can change them." |
| 6 | **Turning it on.** | `ASSUMED:` flag `improved_clip_enabled` seeded `false` like every new feature, switched to `true` after the phone check in Task 6. |
| 7 | **Milestone 2: who, cost, format.** | `ASSUMED:` registered accounts only, flag `improved_enabled` seeded `false`, `credit_cost_improved` 5 (Pro included), `improved_daily_limit` 10; one file per version, FLAC 24-bit at the upload's rate, deleted with the raw audio; refused on touch devices for songs over 4 minutes. |
| 8 | **Peaks above full scale (both).** | `ASSUMED:` never clipped: the audio is turned down until its highest sample sits at −1 dBFS and the screen says by how much. |

## Goal

**M1.** On the report, a card **Hear your mix with the recommended fixes**: a 45-second clip of the visitor's
song, **Original** / **With fixes** at the same loudness, the list of fixes with their numbers and the finding
each one answers, and **Download clip**. No rack, no audition, no account needed.
**M2.** On `/listen-rack/$versionId`, **Get your improved track**: the whole song with the rack as heard, on
its own page with the same comparison, a measured report and a FLAC download.
No grade, no score, no "improved by N%" anywhere.

## Why

- The first upload is the moment a visitor decides. A report tells them what is wrong; a clip of their own
  song lets them hear the difference in half a minute, on the phone they are holding.
- The fixes already exist for every analysis (rule engine + deterministic solvers) and the engine that plays
  them already exists. The clip is those two things joined, at zero server cost.
- Trust: every fix in the clip is listed with its number and the finding it comes from, and a report with
  nothing fixable says so instead of inventing a change.

## What was verified in the code (2026-12-02)

**The open funnel is a guest account, not an anonymous job.** `features/anon-analyze/AnalyzePage.tsx` (header
comment, Task G5): an upload on `/analyze` mints a guest (`startDemo()`), uploads through the ordinary
`useMixUpload`, and lands on the real signed-in results route with the full report. The `/api/anon/*`
endpoints still exist in the BFF but no frontend code calls them ("stay (unused by this page now) for a later
cleanup"); they have no audio route. So every visitor with a report has a version row,
`GET /api/versions/{id}/audio` (header or `?t=`) and `GET /api/reports/{jobId}/verdicts`. Nothing anonymous
needs building.

**A fix chain exists after every analysis with no user action and no LLM.** `tasks_dramatiq.analyze_audio_job`
Phase C2 calls `verdict_lib/degraded.run_rule_engine_for_analysis`, which runs `evaluate_problems` and then
`solve_lib.router.merge` (lines 132–147): every fixable, routed Problem gets a `Fix` with a `dsp_chain`, and
the rows are persisted (`source = "rule_engine"`). `VerdictDto` carries `Fix`, `Source`, `Fixable`,
`Headline`, `PriorityScore`, `Confidence`, `Dismissed`. What the deterministic solvers can emit
(`solve_lib/solvers.py`, whole-mix tier):

| Finding (slug) | Fix |
|---|---|
| clipping | limiter, ceiling from the genre profile (clamped −6…0 dB), release 100 ms, lookahead 2 ms |
| loudness (only when too loud) | gain cut down to the target |
| mud_buildup / congested_mix | bell cut at 300 Hz (sized from the band gap, or −2.5 dB) |
| harsh_upper_mid | −3 dB bell at 3.5 kHz |
| dull_no_air / thin_low_end | +3 dB high shelf at 10 kHz / +3 dB low shelf at 80 Hz |
| sub_rumble | high-pass at 30 Hz |
| over_widened / phantom_width / negative_correlation | width 60–90% (+ bass mono) |
| sub_mono_compatibility | bass mono below the genre crossover |

**No solver emits a compressor.** The automatic chain only ever uses `eq`, `limiter`, `ms`, `trim`. Dynamics
findings (`over_compression`, `loudness_war`) are deliberately unrouted; stem findings target a stem.
The other two chain sources are not automatic: `generate_fix_rack` (Coach Mix) is on-demand, rides the `ai`
queue, may call an LLM, and guests are capped at `guest_fix_racks_max` (2); LLM specialists are on-demand or
Triage-routed. Neither is used by the clip.

**The browser can already turn those fixes into a rack chain:** `listen-rack/combineFixes.ts`
(`combineFixes`, `fixWeight`; the mirror of `solve_lib/weighted_merge`) and `fixToRackPatch.ts`
(`isApplyable`). That is what the Listen "Plan" tab does when fixes are ticked.

**The engine** (`features/listen/`): 13 reorderable `EffectUnit`s built by `buildInsertChain(ctx)`, each in an
equal-gain dry/wet wrapper; params are written with `AudioParam.value` (no ramps); default order
`djfilter, eq, gate, comp, sat, bitcrusher, ms, pan, tremolo, delay, reverb, limiter, trim`. `eq` is 8
`BiquadFilterNode`s; `limiter`, `gate`, `bitcrusher` are our own AudioWorklets; `comp` is the native
`DynamicsCompressorNode`; `ms` is a 4-gain matrix plus a low-pass mono-maker; reverb's impulse response is
filled with `Math.random()`. The pitch shifter sits after the chain.

**Data for choosing the part:** `phase1.loudness_timeline.short_term` = `{ t: [s…], lufs: […] }`, up to 150
three-second windows (`phase1_universal._windowed_loudness`), already drawn by `LoudnessTimelineCard`.

## Where the audio is made

### Milestone 1: browser clip vs server clip

| | Browser renders the clip | Server renders the clip at analysis time |
|---|---|---|
| Parity with the Listen rack | Same code, same result | A second implementation. For this chain it could be exact: biquads are fully specified, the limiter is our own algorithm, width and trim are gains. No compressor is involved. |
| Ready when the report opens | A few seconds after the card is shown (see numbers below) | Yes |
| Server cost | None: no DSP, no job, no storage, no deletion or retention to cover | A Python port of four modules to keep in step with the engine; 3–5 s on the batch worker for every analysis whether or not anyone listens; two stored clips per analysis, plus deletion/retention for them |
| Phone | Needs `OfflineAudioContext` + an AudioWorklet (only when a limiter is in the chain) to work in mobile Safari and Chrome | Plain `<audio>`, nothing to go wrong |
| Moving the clip to another part | Free | A new job each time |
| Abuse | Nothing to abuse | Bounded by the analysis caps that already exist |

**Recommendation: the browser.** A clip removes every objection the first draft had against browser rendering:
- Memory: 45 s + 2 s lead-in of stereo float32 is 17 MB in and 17 MB out. The only large allocation is the
  one-off decode of the song (about 21 MB per minute at 44.1 kHz), freed as soon as the clip is cut. A WAV
  the visitor has just uploaded is not decoded whole at all: the clip's bytes are sliced out of the local
  `File` (Task 2).
- Time: rendering 47 s offline is well under a second for EQ/width/trim; with the limiter worklet (about
  440 comparisons per frame at 5 ms lookahead, 2 M frames) a few seconds on a phone.
- Upload: none. Storage: none. The download is a 12 MB WAV written by the browser.
- So the phone refusal and the 111 MB upload are gone for M1. They remain for M2 only.

The server-rendered clip stays the documented fallback if Task 6's phone check fails on a browser that
matters. Parity would then be a test, not a property; the honest wording, should it ever ship, is one line
under the clip: "Made on our server with the same settings. In Listen your browser makes the sound itself,
so it can differ very slightly." Do not build it speculatively.

**How much parity still matters in M1.** The visitor has not auditioned anything, so "it matches what you
heard" is not the claim. The claims are: these fixes, with these numbers, were applied; and the same fixes
ticked in Listen sound the same. The first is checked by G1–G3 below; the second holds by construction and
is recorded by P1.

### Milestone 2: the full-length file (unchanged from the first draft)

The user approves a sound through Web Audio, and the rack as heard can hold any of the 13 modules, including
the native compressor. What the spec pins for `DynamicsCompressorNode`: a fixed 0.006 s look-ahead, k-rate
params and their ranges, identity below the threshold, a straight ratio line above the knee, and an
automatic makeup gain of (1 / curve(1.0))^0.6 that is **always on** underneath our own `makeupDb`. What it
leaves to the browser: the knee's shape ("MUST be monotonically increasing"), the attack and release
envelopes (an "adaptive release" is allowed), the detector. Chromium's implementation
(`third_party/blink/renderer/platform/audio/dynamics_compressor.cc`): peak detector on the max of both
channels with a 2.5 ms release, knee `thr + (1 − e^(−k(x−thr)))/k` with `k` from a 15-step bisection,
envelope rate recomputed every 32 frames, adaptive release from a 4th-order polynomial through release zones
0.09 / 0.16 / 0.42 / 0.98, an asin/sin gain warp, a `0.006 × sampleRate` pre-delay. Also specified but easy
to miss: low-pass and high-pass biquads read Q **in dB**; `WaveShaperNode` 2x/4x oversampling filters are
left to the browser. A live quirk the file must keep: with compressor `mix` below 1 the dry lane is not
delayed, so dry and wet sum 6 ms apart.

| Route | Verdict |
|---|---|
| (a) Port Chromium's compressor to Python, scipy for the rest | Rejected: Chrome-only match, drifts with browsers, 13 modules to copy, `sat` 2x and reverb can never match |
| (b) Replace the native compressor with our own worklet + "the same" Python | Rejected: changes how every saved compressor setting sounds; two languages match only by test |
| (c) Headless Chromium in the worker | Rejected: +~400 MB image and ~0.5 GB per render on the 2 vCPU / 4 GB host; a no-sandbox browser decoding user audio on the server |
| (d) **The user's browser renders, then uploads** | **Chosen.** The server (preview-master's `render_master` on `arrange`) checks, measures, stores and serves |

Differences between live and file that remain, and their handling: live context at the sound card's rate vs
the file's own rate (measured by P2; if it fails, the follow-up is opening the live context at the file's
rate); dynamics state starts fresh at 0:00 (inherent); LFOs and the random reverb tail (dialog says so);
latency of compressor and limiter left as heard; pitch, speed and stem deck not rendered and listed.

### Checks (Playwright, Chromium, Vite dev server only: `playwright.parity.config.ts`)

Signals (`playwright/parity/signals.ts`, seeded): 10 s log sweep at −12 dBFS; pink bursts 500 ms on/off at
−30/−18/−6 dBFS; an 8 s kick loop peaking −1 dBFS; stereo noise over mono bass; optional real excerpt from
`PARITY_MIX=<path>` (never committed).

| Check | What | Tolerance | Gate for |
|---|---|---|---|
| G1 | A chain with nothing active returns the input | residual ≤ −120 dB | M1 |
| G2 | Each solver fix alone, sweep in: measured gain at the fix frequency vs `eqResponse.ts`; limiter output never above its ceiling; width change equals `msGains` | ±0.1 dB; 0 samples over | M1 |
| G3 | Two renders of the same input | sample-identical | M1 |
| G4 | **Phones, by hand:** current iOS Safari and Android Chrome make a clip from a chain that includes the limiter, play both sides, download it | works | M1 (before the flag is turned on) |
| P1 | Live `AudioContext({sampleRate: 44100})` fed by a buffer source on a 128-frame boundary, `chainOut` captured by a test recorder worklet, vs the offline render | ≤ −80 dB without `comp`, ≤ −60 dB with it; reverb, wobble, tremolo on level only (±0.5 dB) | M2 (recorded in M1 for the four modules) |
| P2 | Offline at 48 kHz vs 44.1 kHz, typical Coach Mix chain, eight display bands | ±0.2 dB to 12 kHz, ±0.5 dB above, ±0.1 dB overall | M2 |
| P4 | Firefox and Safari render the M2 chain; residual vs Chromium recorded | not a gate | M2 |

Results go to `output/frontend/<date>_rack-parity/results.json` and into "Post-execution" here. P1 captures of
the Coach chain are committed as small 16-bit fixtures (`components/analysis/tests/fixtures/rack_parity/`)
so a later server port (the on-hold AutoMix) has ground truth.

## What (user-visible behaviour)

### M1: the clip card on the report

Placed in `ReportView` beside `SendToListenCard`. Shown when `GET /api/improved/config` says the clip is on and
the version's audio is still stored. The fix list appears with the report; audio work starts automatically
only when the song is still in this browser from the upload just made, otherwise on one tap (it has to load
the song first).

| State | Shown |
|---|---|
| Fixes found, not made yet | Heading **Hear your mix with the recommended fixes**. "A 45-second clip of your song with the fixes below applied. Your upload is not changed." The fix list. Button **Make the clip** (absent when it starts by itself). |
| Working | "Loading your song…" → "Applying the fixes…" (a few seconds) |
| Ready | **Original** / **With fixes** buttons, play/pause, a seek bar over the clip, the line "Clip: 2:14–2:59, the loudest part of the song.", the switch **Same loudness** (on every time), the fix list, "What changed in this clip", **Download clip (WAV, 24-bit)**. On a computer also **Pick another part** (a 45-second window dragged along the loudness strip, then **Make the clip**). |
| Nothing to apply | "No clip for this one. None of the findings in this report can be fixed with a single move on the whole mix, so there is nothing honest to apply." When other findings exist: "What the report found needs work inside the mix. It is listed under Findings." |
| Only a level change | "The only recommended change is turning the level down 3.2 dB. That changes how loud it is, not how it sounds, so there is no clip to compare." |
| Audio gone | "This version's audio is no longer stored, so a clip can't be made." |
| Failed | "The clip couldn't be made in this browser. Try again, or open the report on a computer." + **Try again** |

**The fix list** (one row per finding that has a fix; plain words, the number, the finding):
- "Cut 2.5 dB around 300 Hz · for *Low-mid build-up*"
- "Cut 3 dB around 3.5 kHz · for *Harsh upper mids*"
- "Raise the highs 3 dB from 10 kHz up · for *Dull top end*"
- "Remove rumble below 30 Hz · for *Sub rumble*"
- "Limiter holding peaks at −1.0 dB · for *Clipping*"
- "Stereo width to 90%, bass mono below 100 Hz · for *Unstable stereo image*"
- "Turn the level down 3.2 dB · for *Louder than the target*" with the note "Not audible with Same
  loudness on."
When two fixes land on the same control the row says so: "Combined with the fix above into one cut of 3.4 dB."
(from `combineFixes`' change log). A finding the user dismissed is left out. Under the list, when there are
findings with no whole-mix fix: "Not in this clip: 3 findings that need work inside the mix (see Findings)."

**Same loudness** (on): "The clip with fixes is turned down 0.6 dB so both play equally loud. You are
comparing tone, not volume." Off: "Playing at real levels. Louder nearly always sounds better at first."
The download is always at its real level.

**What changed in this clip** (numbers, only lines that have a value): "Loudness: −9.8 → −10.4 LUFS." ·
"Highest peak: +0.3 → −1.0 dBFS." · per band that moved 0.5 dB or more, "Low mids (250–500 Hz): −1.9 dB." ·
the safety line when it applied: "These fixes pushed peaks to +1.2 dBFS, more than a file can hold. The clip
was turned down 2.2 dB so nothing clips." Band names: Sub 20–80, Bass 80–250, Low mids 250–500, Mids
500–1.5 k, Upper mids 1.5–4 k, Presence 4–8 k, Highs 8–12 k, Air 12–20 k.

**Fixed line under the card:** "This is your mix with the fixes listed above, nothing else. It is not a remix
and not a master." Guests also see decision 5's sentence. Registered users with M2 on see a link
**Change these fixes in Listen**. When `upload_stage.limited` exists and is true: "This upload already looks
limited: its peaks are flattened. The fixes still apply, but they work best on a mix with headroom."

Download name: `{song-slug}-with-fixes-clip.wav`.

### M2: the full-length file from the rack

**Listen toolbar** (`RackTabV2` `Toolbar`, beside the DAW button): **Get your improved track**. Hidden for
guests, when `improved_enabled` is off and on the mock route; disabled when nothing is switched on ("Nothing
is switched on in your rack, so the file would be the same as your mix.") or the rack is bypassed.

**Dialog** (reads the rack at the click, never the autosaved draft): title **Get your improved track**; "Your
mix with the settings you are hearing right now, as a file. Your upload is never changed."; **In this file**
(one line per active module, in order: "EQ · 4 bands", "Compressor · 2:1 at −18 dB", …); **Not in this file —
do these in your DAW** (fixes flagged `notApplicable`: per-stem, sidechain, multiband; "Pitch and speed
changes"; "Stem solo, mute and volume"); notes when true (already limited; "Effects that move over time
(reverb, delay, tremolo, filter wobble) start from the beginning of the song in the file, so they will not
line up exactly with what you heard."; "Your limiter is off. If these settings push peaks above full scale,
the file is turned down so nothing clips, and you will be told by how much."); "Made in your browser by the
same audio engine you are listening through, so the file matches what you hear. It takes about a minute.
Keep this tab open."; **Make improved track** with the cost. Steps: "1 of 3 · Applying your settings…" →
"2 of 3 · Sending the file… 42%" → "3 of 3 · Measuring what changed…". Refusals: "Making the file needs a
computer for a song this long. Open this page on a laptop or desktop." · "Your browser ran out of memory
making this file. Close other tabs and try again, or use a computer." · "This song is longer than 12
minutes, which can't be made into a file yet." · "You've made 10 improved tracks today. Try again tomorrow."

**Page `/improved/$versionId`**, heading **Your improved track**; fixed line "Your mix with the settings you
chose applied. It is not a remix and not a master: the balance between instruments, and anything listed
under 'Not in this file', is still yours to do." States: none yet / measuring / ready / failed ("The file
your browser made doesn't match this version, so it wasn't kept." · "The file your browser made couldn't be
read." · "The file never arrived." · "Measuring took too long and was stopped.", with "Your credits were
returned." when charged). Ready: preview-master's player with the second button **Improved** and Same
loudness on; **What changed** as in M1 but measured by the server (LUFS, dBTP, eight bands, "Stereo: the
sides are 0.8 dB quieter overall, and 14 dB quieter below 120 Hz."); the two lists as stored; buttons
**Download improved track (FLAC, 24-bit)** · **Take the settings to your DAW** · **Make it loud enough for
the car** ("Runs the preview master on this file.") · **Make again** · **Delete**.

### Success Criteria

- [ ] M1: a report with fixable whole-mix findings shows the clip card to a guest from `/analyze`, a demo
      guest and a registered user; both sides play, Same loudness matches them within 0.5 LU, the download
      is a 24-bit WAV of the clip length.
- [ ] M1: every row in the fix list traces to a `rule_engine` verdict with a fix; a report with none shows
      "No clip for this one"; a trim-only report shows the level-only state. No clip is ever made from an
      empty chain.
- [ ] M1: no new mutating endpoint, no stored object, no worker job; `GuestGuardInventoryTests` unchanged.
- [ ] G1–G3 pass; G4 recorded; the browser loudness meter agrees with phase 1 within 0.1 LU on the fixtures.
- [ ] M2: P1 and P2 pass; a matching upload becomes a FLAC with a report, a mismatching one is refused with
      its sentence; refund once; version/song/account deletion and the sweep remove FLAC and staged WAV.
- [ ] `run_pipeline` goldens untouched; `./scripts/test-changed.ps1 -Full` green.
- [ ] **The owner listens** on a phone and on monitors (Tasks 6 and 13).

## All Needed Context

```yaml
# Fixes that exist after every analysis
- file: components/worker/app/verdict_lib/degraded.py          # 92-160: evaluate_problems -> solve merge -> persist
- file: components/worker/app/solve_lib/solvers.py             # 47-160: every whole-mix fix and its numbers
- file: components/worker/app/solve_lib/router.py              # ROUTE_TABLE; dynamics deliberately unrouted
- file: components/worker/app/solve_lib/rack_schema.py         # DspOp type -> module; param names
- file: components/bff/src/Spectr.Bff/DTOs/VerdictDtos.cs      # VerdictDto: Fix (json), Source, Fixable, Dismissed, PriorityScore, Confidence
- file: components/bff/src/Spectr.Bff/Endpoints/VerdictEndpoints.cs   # GET /api/reports/{jobId}/verdicts (readable by guests)

# Frontend: fixes -> chain -> sound
- file: components/frontend-spectr-v2/src/features/listen-rack/combineFixes.ts   # combineFixes(fixes, base) -> { mod, changeLog }; fixWeight
- file: .../features/listen-rack/fixToRackPatch.ts              # isApplyable(ops); op -> module mapping
- file: .../features/listen-rack/eqResponse.ts                  # predicted EQ curve (knows lp/hp Q is in dB): G2's reference
- file: .../features/listen/useAudioGraph.ts                    # 245-308 topology; 396-457 defaults + patch per module (eq enabled ref is TRUE, line 212)
- file: .../features/listen/audio/{composer,worklets,EffectUnit,state}.ts + effects/*.ts   # all typed (ctx: AudioContext)
- file: .../features/listen/audio/dsp/fft.ts                    # band levels for "What changed"
- file: .../features/listen/chainApply.ts                       # Chain { order, modules, masterBypass }: the shared payload type
- file: .../features/listen/README.md                           # "engine done + frozen": Task 1 is the declared exception
- file: .../features/results/ReportView.tsx                     # ~488: SendToListenCard; the clip card goes beside it
- file: .../features/results/panels/LoudnessTimelineCard.tsx    # phase1.loudness_timeline.short_term reader
- file: .../features/anon-analyze/AnalyzePage.tsx + startGuestUpload.ts   # where the local File is in hand
- file: .../hooks/useMixUpload.ts                               # returns UploadResponse (versionId): remember the File here
- file: .../features/arrange/abReel.ts (equalPowerCurves), dawPlanExport.ts (downloadArrangeFile, slugify)   # reuse
- file: components/frontend-spectr-v2/playwright.public.config.ts   # precedent for a second Playwright config
- file: components/bff/src/Spectr.Bff/Services/ArrangeAccess.cs  # Resolve(): flag grammar false / true / ids
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.cs   # GET /api/arrange/enabled: the pattern for /improved/config

# Milestone 2
- file: PRPs/preview-master.md      # table version_masters, render_master on "arrange", MasterAccess, MediaDelivery routes,
                                    # useMasterAb / MasterPlayer, deletion hooks, refund-on-read. M2 EXTENDS these.
- file: .../features/listen-rack/{rackState,rackBindings,listenFixes,useFixOverlay,RackTabV2,ListenRackPage}.tsx?
- file: .../features/upload/attachment-upload-helpers.ts + bff UploadEndpoints.cs (AttachmentInit)   # presigned PUT, 501 -> proxy
- file: components/analysis/src/audio_analysis/phases/phase1_universal.py   # integrated_lufs, true_peak_dbtp (266-300)

# Public references
- url: https://webaudio.github.io/web-audio-api/#OfflineAudioContext
- url: https://webaudio.github.io/web-audio-api/#filters-characteristics      # biquad formulas, Q in dB for lp/hp
- url: https://webaudio.github.io/web-audio-api/#DynamicsCompressorNode       # M2: what is and is not specified
- url: https://chromium.googlesource.com/chromium/src/+/main/third_party/blink/renderer/platform/audio/dynamics_compressor.cc
- doc: ITU-R BS.1770-4 (K-weighting filter + gating) for the browser loudness meter
```

### Desired tree (★ new)

```
components/frontend-spectr-v2/src/features/listen/audio/
  EffectUnit.ts, composer.ts, worklets.ts, effects/*.ts   # Task 1: BaseAudioContext types + offline options
  resolveState.ts ★  engineVersion.ts ★
components/frontend-spectr-v2/src/features/improved/ ★
  renderRack.ts            # (AudioBuffer, Chain) -> AudioBuffer through the offline engine
  clipSource.ts            # get the clip's input: local File (WAV byte slice / decode) or fetch + decode
  clipSourceCache.ts       # rememberUploadedFile(versionId, file) / take: one entry, a File handle only
  wavSlice.ts              # parse a PCM WAV header, slice [start, end) frames into a small WAV, pure
  sniffSampleRate.ts       # WAV / FLAC / MP3 header -> Hz (fallback 44100), pure
  pickClipWindow.ts        # loudness timeline -> { startS, seconds, reason }, pure
  recommendedChain.ts      # verdicts -> { fixes, chain, notes, state }, pure (wraps combineFixes)
  describeFix.ts           # op + finding -> the sentence, pure
  chainActivity.ts         # which modules change the signal + their lines, pure (shared with the DAW export dialog)
  lufs.ts                  # BS.1770 integrated loudness on Float32 channels, pure
  compareClips.ts          # loudness, peak, eight-band change, matchGains, pure
  encodeWav.ts             # 24-bit WAV Blob in 1 s parts + peak + safety gain, pure
  useClipAb.ts             # two AudioBufferSourceNodes, equal-power flip, Same-loudness gains
  ImprovedClipCard.tsx (+ global .rdx rules), api.ts, types.ts
  __tests__/*.test.ts(x)
  # M2: GetImprovedDialog.tsx, ImprovedPage.tsx, uploadRender.ts, deviceGate.ts, improvedReport.ts
components/frontend-spectr-v2/playwright.parity.config.ts ★ ; playwright/parity/{signals.ts,render-checks.spec.ts,rack-parity.spec.ts} ★
components/frontend-spectr-v2/src/routes/_app/improved.$versionId.tsx ★                     # M2
components/bff/src/Spectr.Bff/Endpoints/ImprovedEndpoints.cs ★                                # M1: GET /api/improved/config only
components/bff/src/Spectr.Data/Migrations/<ts>_AddImprovedClipFlags.cs ★                      # M1: 2 flag rows
components/bff/tests/Spectr.Bff.Tests/ImprovedConfigTests.cs ★
# M2 (on preview-master): MasterEndpoints.Improved.cs ★, ImprovedDtos.cs ★, <ts>_AddImprovedTracks.cs ★,
#   audio_analysis/master/improved.py ★ + tests, master_actor.py / master_lib/persist.py branch, Improved*Tests.cs ★
```

### Known Gotchas

```text
# OfflineAudioContext is a BaseAudioContext. Every unit factory and makeDryWet are typed (ctx: AudioContext):
#   widen the TYPE only; nothing they call is missing offline.
# composer.reorder() and worklets.materialize() use window.setTimeout and ramps at ctx.currentTime. Offline,
#   currentTime is 0 until startRendering, so a ramp scheduled then fades the first 10 ms in. The offline build
#   wires the final order directly and swaps worklet nodes in with NO duck before rendering.
# If addModule fails, live units stay pass-through silently. Offline that would hand over a clip without the
#   limiter while the list says it is there: the offline build must THROW.
# Only load the worklet modules a chain needs. A chain with no limiter/gate/bitcrusher must not touch
#   audioWorklet at all (fewer things to break on phones; most clips are EQ only).
# decodeAudioData resamples to its context's rate: decode on a throwaway OfflineAudioContext at the file's
#   own rate (sniffSampleRate), capped at 48 kHz.
# Lead-in: render [start - 2 s, start + clip] and drop the first 2 s, so filters and the limiter have settled.
#   20 ms fade in/out on BOTH clips. Cut the original clip from the same decoded buffer, same frames.
# Loudness matching uses lufs.ts on the two clips (not the whole-song number from the report).
# The loudness-trim fix is real but inaudible under matching: keep it in the chain and the download, say so
#   in its row, and never let a trim-only chain produce a clip.
# Verdict rows can arrive a moment after the report opens (Phase C2 runs after the analysis commits): the
#   card waits for the verdict query, and for "rule_engine" rows it never waits for specialists (inFlight).
# Use ONLY Source == "rule_engine" (or "rule_engine.<slug>" in Specialist) with fix.target.type master/bus.
#   Specialist verdicts are mislabelled in places (degraded._hydrate comment): check both fields like the worker.
# ReportView's `.rdx *` reset zeroes margin/padding of CSS-module components inside it: write `.rdx .imp-*`
#   global rules for the card (project memory: rdx-reset-beats-css-modules).
# The audio URL embeds the access token (?t=): read the token at click time; never cache the URL.
# AudioContext for PLAYBACK needs a user gesture (the Original / With fixes button). Rendering offline does not.
# A browser render is float32 and may exceed 1.0. encodeWav measures the sample peak: above 1.0, scale by
#   0.891/peak (-1 dBFS); at or below 1.0, leave untouched. Apply the same gain to what is played.
# "Peak" on the M1 card is the highest SAMPLE (dBFS), not true peak: do not label it dBTP.
# M2 only: reverb IR is Math.random(); version_masters becomes unique on (song_version_id, kind); the improved
#   FLAC keeps the upload's rate (transcode with soundfile in blocks, never via load_44k); allow 0.5 s on
#   duration for MP3 padding; add &v={attempt} to audio URLs; no GuestGuard marker.
# Other sessions have uncommitted edits in this tree: add new hunks, never reformat, stage only these paths.
```

## Implementation Blueprint

### Data

```ts
// features/improved/types.ts
import type { Chain } from '../listen/chainApply';
export interface ImprovedConfigDto { clipEnabled: boolean; clipSeconds: number; fullEnabled: boolean; }
export interface ClipFix { verdictId: string; problemId: string | null; finding: string;   // the headline
  line: string; note: string | null; module: 'eq'|'limiter'|'ms'|'trim'; }
export type ClipPlan =
  | { state: 'ready'; fixes: ClipFix[]; chain: Chain; notInClip: number; mergeNotes: string[] }
  | { state: 'none'; notInClip: number }
  | { state: 'level_only'; gainDb: number };
export interface ClipWindow { startS: number; seconds: number; reason: 'loudest' | 'middle' | 'whole' | 'picked'; }
export interface ClipCompare { lufsBefore: number; lufsAfter: number; peakBeforeDbfs: number; peakAfterDbfs: number;
  bands: { loHz: number; hiHz: number; changeDb: number }[]; abGainDb: number; safetyGainDb: number; }
```

```sql
-- M1 migration AddImprovedClipFlags (idempotent)
INSERT INTO feature_flags (name, value) VALUES ('improved_clip_enabled','false'), ('improved_clip_seconds','45')
  ON CONFLICT (name) DO NOTHING;
-- M2 migration AddImprovedTracks (on top of preview-master's AddVersionMasters)
ALTER TABLE version_masters
  ADD kind varchar(16) NOT NULL DEFAULT 'master',   -- master | improved
  ADD source varchar(16) NOT NULL DEFAULT 'mix',    -- master rows: mix | improved
  ADD recipe jsonb NULL,                            -- chain, applied_fix_ids, in_file, not_in_file, engine_version,
                                                    -- browser, sample_rate, peak_dbfs, safety_gain_db
  ADD upload_key text NULL;                         -- staged browser WAV, cleared when the FLAC is stored
-- preset nullable; unique index becomes (song_version_id, kind); status gains 'awaiting_upload'
INSERT INTO feature_flags (name, value) VALUES
  ('improved_enabled','false'), ('credit_cost_improved','5'), ('improved_daily_limit','10') ON CONFLICT (name) DO NOTHING;
-- keys: audio/improved/{versionId}/upload-{attempt}.wav (staging) ; audio/improved/{versionId}/i{IMPROVED_VERSION}.flac
```

### Milestone 1 tasks

**Task 1 — Engine: an offline-safe build (additive; live behaviour unchanged).**
- Widen `ctx: AudioContext` → `BaseAudioContext` in `makeDryWet`, the 13 `effects/*.ts`, `worklets.ts`,
  `composer.ts`.
- `buildInsertChain(ctx, opts?: { order?: EffectId[]; offline?: boolean; worklets?: EffectId[] })`: with
  `order`, wire it at construction. With `offline`, `ready` registers only the processor modules for the ids
  in `worklets` (none → resolves at once), then calls `materialize(true)` on those units, and **rejects** on
  failure. `registerWorklets(ctx, only?)` gains the optional filter; the live call passes nothing.
- `materialize?(immediate?: boolean)` in `createWorkletEffect`: immediate = build the node, swap, push
  params, synchronously, no ramps, no timer.
- `resolveState.ts`: `resolveEngineState(modules): EffectParamMap` = the hook's defaults overlaid with the
  chain's module objects (eq default `{ bands: copy of EQ_BANDS_DEFAULT, enabled: true }`); unknown ids ignored.
- `engineVersion.ts`: `ENGINE_VERSION = 1`, bumped on any audible DSP change. Update the listen README.
- Tests: `resolveState.test.ts`; all existing listen tests pass untouched.

**Task 2 — Render and source.**
```ts
// renderRack.ts
export async function renderRack(input: AudioBuffer, chain: Chain): Promise<AudioBuffer> {
  const ctx = new OfflineAudioContext(2, input.length, input.sampleRate);
  const order = fullOrder(chain.order);                         // known ids, missing ones appended in DEFAULT_ORDER
  const state = resolveEngineState(chain.modules);
  const worklets = (['gate','bitcrusher','limiter'] as const).filter((id) => state[id].enabled);
  const ic = buildInsertChain(ctx, { order, offline: true, worklets });
  await ic.ready;                                               // throws if a needed worklet failed
  for (const id of order) ic.units[id].applyParams(state[id]);
  const src = ctx.createBufferSource(); src.buffer = input;
  src.connect(ic.chainIn); ic.chainOut.connect(ctx.destination); src.start(0);
  return ctx.startRendering();
}
// clipSource.ts
export async function loadClipInput(versionId, audioUrl, win: ClipWindow, leadInS = 2): Promise<{ buffer: AudioBuffer; leadFrames: number }> {
  const file = takeUploadedFile(versionId);                     // set by useMixUpload's callers; may be null
  let bytes: ArrayBuffer;
  if (file && isPcmWav(await file.slice(0, 4096).arrayBuffer())) bytes = await wavSlice(file, win.startS - leadInS, win.startS + win.seconds);
  else bytes = await (file ?? await (await fetch(audioUrl)).blob()).arrayBuffer();     // whole file, compressed or remote
  const rate = Math.min(48000, sniffSampleRate(bytes));
  const decoded = await new OfflineAudioContext(2, 1, rate).decodeAudioData(bytes);
  return cut(decoded, win, leadInS);                            // a new small stereo buffer; the big one is dropped
}
```
`wavSlice`: walk RIFF chunks to `fmt ` and `data` (PCM 16/24/32-int or 32-float, 1–2 channels; anything
else returns null → whole-file path), compute byte offsets on frame boundaries, read with `file.slice`, and
prepend a fresh 44-byte header. Tests for each pure file: expected, edge (window past the end clamps; mono;
odd `LIST` chunk before `data`; WAVE_FORMAT_EXTENSIBLE), failure (truncated header, non-PCM).

**Task 3 — Which fixes, which part, which words** (all pure, all unit-tested).
```ts
// recommendedChain.ts
export function planClip(verdicts: VerdictDto[]): ClipPlan {
  const rule = verdicts.filter((v) => isRuleEngine(v) && !v.dismissed);
  const usable = rule.filter((v) => v.fix && isWholeMix(v.fix.target) && isApplyable(v.fix.dsp_chain));
  const notInClip = rule.filter((v) => !usable.includes(v)).length;
  if (usable.length === 0) return { state: 'none', notInClip };
  const { mod, changeLog } = combineFixes(usable.map((v) => ({ ops: v.fix.dsp_chain,
      weight: fixWeight({ impact: v.priorityScore, confidence: v.confidence }) })));       // base = MODULE_DEFAULTS
  const active = activeModules(mod);                                                        // chainActivity.ts
  if (active.length === 0) return { state: 'none', notInClip };
  if (active.every((id) => id === 'trim')) return { state: 'level_only', gainDb: mod.trim.gainDb };
  return { state: 'ready', chain: { order: [...DEFAULT_ORDER], modules: pick(mod, active), masterBypass: false },
           fixes: usable.flatMap(describeFix), notInClip, mergeNotes: changeLog };
}
// pickClipWindow.ts
//  1. duration <= seconds            -> { 0, duration, 'whole' }
//  2. short_term timeline with >= 4 points: slide a `seconds`-wide window over t[] (step = the series' own hop),
//     score = mean of lufs inside it, ignore windows starting in the first 5 s; best -> 'loudest';
//     start = t[best] - 1.5 (the series stamps window centres), clamped to [0, duration - seconds]
//  3. otherwise                      -> start = 0.4 * duration - seconds / 2, 'middle'
```
`describeFix(op, headline)` produces the sentences in "The fix list" (frequencies as "300 Hz" / "3.5 kHz",
one decimal on dB, width as a percentage). Tests cover every solver op type, a dismissed verdict, a
specialist verdict (ignored), a stem-target fix (counted in `notInClip`), two EQ fixes that merge, trim only,
nothing at all; window: a quiet intro then a loud section, flat timeline, missing timeline, short song.

**Task 4 — Measure and encode in the browser.** `lufs.ts`: K-weighting (the two BS.1770 biquads computed for
the buffer's rate), 400 ms blocks at 75% overlap, −70 LUFS absolute and −10 LU relative gates. Test against
`integrated_lufs` from phase 1: a script under `output/frontend/<date>_lufs-fixture/` writes six seeded
signals and their Python readings to `__tests__/fixtures/lufs.json`; the vitest must agree within 0.1 LU.
`compareClips.ts`: loudness before/after, sample peaks, eight-band change via `dsp/fft.ts` (Hann, 8192,
50% overlap, power averaged), `abGainDb = before − after`, `matchGains(abGainDb, matched)` (never above 1;
if preview-master is built first, import its copy instead). `encodeWav.ts` as in the gotchas.

**Task 5 — Card, player, config.**
- BFF: `GET /api/improved/config` (authorised, readable by guests; `clipEnabled` via `ArrangeAccess.Resolve`
  on `improved_clip_enabled`, config override `Improved:ClipEnabled`; `clipSeconds` clamped 15–90;
  `fullEnabled` false until M2). Migration with the two rows. `ImprovedConfigTests`: flag grammar, guest
  can read, clamp.
- `useClipAb({ original, fixed, gains })`: one `AudioContext` created in the first click; two looping
  `AudioBufferSourceNode`s started together, each through a `GainNode`; `flip()` crossfades 20 ms with
  `equalPowerCurves`; `setMatched` ramps the audible side; `seek` restarts both at the offset; memoised
  handle; closes the context on unmount.
- `ImprovedClipCard` (state table above) mounted in `ReportView` with `versionId`, `jobId`, `phase1`, the
  verdict query and the song name. Auto-start only when `clipSourceCache` holds this version's file.
  `rememberUploadedFile` is called where `useMixUpload` resolves (AnalyzePage, UnifiedUploadDialog).
  Analytics through the existing `capture()`: `improved_clip_made`, `improved_clip_downloaded`,
  `improved_clip_none` (no audio, no fix content in the event).
- Component tests: each state; rows equal the plan; Same loudness on by default and sets the gains; trim row
  carries its note; guest sees decision 5's line and no Listen link; nothing renders when the flag is off.

**Task 6 — M1 checks.** `playwright.parity.config.ts` + `render-checks.spec.ts` (G1–G3; also P1 for
eq/limiter/ms/trim, recorded). Then G4 by hand on a current iPhone and an Android phone, through the real
`/analyze` flow with a WAV and an MP3: note time to clip, that both sides play, that the download opens.
**If G4 fails on either, do not turn the flag on; report, and consider the server-clip fallback.**
Owner check: one real mix with mud and clipping findings, on a phone and on monitors: is the difference
audible, true to the list, and not worse? Record under "Post-execution".

**Task 7 — M1 gates and docs.** `./scripts/test-changed.ps1 -Full`. Docs: CLAUDE.md (new section; correct the
stale "Listen DSP chain" and "Anon funnel" paragraphs), `docs/runbook.md` (the two flags, how to turn the
clip on), frontend README.

### Milestone 2 tasks (start only after preview-master is built)

**Task 8 — Analysis `master/improved.py`.** `finalize_improved(upload_wav, original_path, out_flac) -> report`:
require PCM_24, 2 channels, 44.1/48 kHz, length within 0.5 s of the original, not silent (each failure is a
`MasterError` with its sentence); meters via `load_44k` + phase-1 `integrated_lufs` / `true_peak_dbtp`;
eight-band Welch change; side-level change overall and below 120 Hz (None for a mono original); transcode
in 65536-frame blocks to FLAC `PCM_24` at the native rate; sha256 of the upload; note `near_identical`.
Report: `{ improved_version, input{…}, output{…, sample_rate, bit_depth}, ab_gain_db, bands[8], stereo,
upload_sha256, notes }`. Tests on synthetic audio: +3 dB low shelf; identical file; bass-mono copy; 48 kHz
kept; failures (16-bit, mono, 2 s short, silent, a text file); determinism.

**Task 9 — DB + worker.** Migration above, entity/config/mirror, preview-master's "find the master" queries
filter `kind = 'master'`. `render_master` branches on `kind == "improved"`: resolve staged WAV + mix, call
`finalize_improved`, store `audio/improved/{versionId}/i{N}.flac`, clear `upload_key`, delete the staged
object; failures and the give-up hook as preview-master ("Measuring took too long and was stopped."); the
retention sweep also removes `awaiting_upload` rows older than 24 h with their staged object.
`MasterAccess.KeysForVersionsAsync` returns `storage_key` and `upload_key`, so every existing deletion path
covers both. Actor tests mirror the master's.

**Task 10 — BFF** (`MasterEndpoints.Improved.cs`, owner-scoped, no guest marker).

| Route | Behaviour |
|---|---|
| `GET /api/versions/{id}/improved` | State DTO; flips `awaiting_upload` older than 30 min to failed ("The file never arrived."); refund-on-read |
| `POST /api/versions/{id}/improved` | Body `{ chain, appliedFixIds, inFile, notInFile, client{engineVersion, browser, sampleRate, seconds, bytes, peakDbfs, safetyGainDb} }` ≤ 64 KB. 404 → 403 `improved_disabled` → 400 `improved_request_invalid` (chain shape, via the DAW PRP's `RackChain` when it exists; `seconds` ≤ 720; `bytes` ≤ 250 MB; rate 44100/48000) → 409 `improved_no_audio` → 409 `improved_busy` → 429 `improved_daily_limit` → upsert (`attempt++`, `awaiting_upload`). Returns a presigned PUT URL, or `{ mode: "proxy" }` when storage is local. No charge yet. |
| `PUT …/improved/upload?attempt=n` | Proxy fallback, 250 MB cap |
| `POST …/improved/complete` | Object must exist → charge (`spend:improved:{rowId}:{attempt}`, 402 envelope) → `pending` + `improved_render` usage event → enqueue `render_master [rowId, attempt]` on `arrange`; failure → failed, refund, 503 |
| `GET …/improved/audio`, `…/download`, `DELETE …/improved` | As the master routes; `{song-slug}-v{n}-improved.flac`; delete removes FLAC and staged WAV |

Tests: foreign 404; guest 403 on every mutating route with the inventory test unchanged; each 4xx; charge
only at complete; refund once; 200/206 with `?t=`; version and song delete remove both keys.

**Task 11 — Frontend.** `deviceGate` (touch device and song over 240 s → needs a computer), `uploadRender`
(mirror `attachment-upload-helpers`), `GetImprovedDialog` (decode the WHOLE song, `renderRack`, `encodeWav`,
begin → upload → complete → navigate; body equals the rack at the click), `ImprovedPage` + route,
`improvedReport.ts`, `MasterPlayer` gains `resultLabel`. The clip card's **Change these fixes in Listen**
link appears once `fullEnabled`.

**Task 12 — The loud finish.** `POST /api/versions/{id}/master` accepts `source: "mix" | "improved"`; the
worker reads the improved FLAC; the master report gains `"source"`; master setup shows "Master from: Your
mix / Your improved track" when one exists.

**Task 13 — M2 gates.** `rack-parity.spec.ts` (P1, P2; **if P1 fails with `comp`, stop: M2's premise is
false**), P4 by hand, full gates, owner by-ear check of the download against the live rack, docs, archive.

### Integration Points

```yaml
M1  DATABASE: 2 feature_flags rows.  ROUTES: GET /api/improved/config.  QUEUE / STORAGE / CREDITS: none.
    FRONTEND: ImprovedClipCard in ReportView; rememberUploadedFile in the two upload entry points.
M2  DATABASE: AddImprovedTracks (4 columns, index, 3 flags).  QUEUE: render_master on "arrange" (no new actor).
    ROUTES: 6 under /api/versions/{id}/improved; routes/_app/improved.$versionId.tsx.
    STORAGE: audio/improved/{versionId}/… deleted by DELETE, version/song delete, account actor, sweep, failed job.
    METERING: usage_events "improved_render"; ledger spend:improved:{rowId}:{attempt} / reversal:improved:…
```

## Cost, limits and abuse

- **M1 server cost: none.** No job, no LLM call, no object, no row. The only traffic is the audio the
  listener already streams, and not even that when the file is still in the browser. So there is nothing
  for `GuestLimits` to meter and no deletion or retention to cover. What bounds a guest is unchanged and
  upstream of this feature: `guest_uploads_max` (2), `guest_analyses_max` (6), the per-IP hourly cap and the
  24 h guest lifetime. One plan per analysis by construction: the same findings give the same chain.
- **M1 on the visitor's device:** a few seconds; under 50 MB working memory for a local WAV; one transient
  decode of the song otherwise (about 150 MB for 7 minutes).
- **M2:** browser 20–60 s and 0.5–1 GB of tab memory; upload about 16 MB per minute of song; server 15–30 s
  of the `arrange` thread and under 1 GB; one FLAC per version (10–12 MB per minute). Closed to guests.

## Validation Loop

```powershell
cd components/frontend-spectr-v2
npx tsc -b; npm run lint
npx vitest run src/features/improved src/features/listen src/features/listen-rack src/features/results
npx playwright test -c playwright.parity.config.ts playwright/parity/render-checks.spec.ts     # G1-G3 (M1)
cd ../bff; dotnet build
dotnet test --filter "FullyQualifiedName~ImprovedConfig|FullyQualifiedName~GuestGuard"
dotnet ef database update --project src/Spectr.Data --startup-project src/Spectr.Bff
cd ../..; ./scripts/test-changed.ps1 ; ./scripts/test-changed.ps1 -Full
# M2 adds:
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'; $env:SPECTR_PYTHON = $py
& $py -m pytest -q components/analysis/tests/master components/analysis/tests/test_pipeline.py
& $py -m pytest -q components/worker/tests/master components/worker/tests/test_actor_queues.py components/shared/tests
cd components/frontend-spectr-v2; npx playwright test -c playwright.parity.config.ts            # + P1, P2
cd ../bff; dotnet test --filter "FullyQualifiedName~Improved|FullyQualifiedName~Master|FullyQualifiedName~GuestGuard"
```

Live pass, M1 (stack per `docs/STARTUP.md`; `improved_clip_enabled` = `true` on the dev DB): in a private
window open `/analyze`, drop a WAV with known mud; when the report opens the card lists the fixes and makes
the clip by itself; flip, toggle Same loudness, download, open the WAV in a player. Reload the page: the card
now needs one tap and loads the song. Repeat with an MP3, with a clean mix ("No clip for this one"), and on
the demo song as a demo guest.

## Final validation Checklist

- [ ] G1–G3 numbers and the G4 phone notes recorded here; owner listened
- [ ] Every fix row traces to a finding; no clip from an empty or trim-only chain
- [ ] M1 added no mutating route, no stored object, no worker code; `GuestGuardInventoryTests` untouched
- [ ] No Python or .NET code re-implements a rack module (both milestones)
- [ ] Live engine behaviour unchanged (existing listen tests untouched; manual: reorder still ducks)
- [ ] On-screen sentences match "What"; no grade, score, percentage, "AI" or "professional"
- [ ] M2: P1/P2 recorded; refund-once, delete-everywhere and staging-sweep tested
- [ ] Goldens unchanged; `test-changed.ps1 -Full` green; docs updated; PRP archived

## Anti-patterns to avoid

- Don't put a fix in the clip that has no finding behind it, and don't make a clip when there is nothing to fix.
- Don't call the rule-based fixes "AI" on screen; don't spend guest LLM budget to make a clip.
- Don't run `generate_fix_rack` or a specialist automatically for the clip.
- Don't write a server-side EQ or limiter "as a fallback" before G4 has actually failed.
- Don't gate the clip download behind sign-up, a modal or a count; don't nag.
- Don't make the comparison louder by default; don't remember Same loudness as off.
- Don't clip, normalise or limit silently; the only automatic gain is the stated safety turn-down.
- Don't change a live engine default, the limiter loop or the compressor node; don't seed the reverb here.
- Don't replace, re-analyse or overwrite the upload; don't add a clip or file as a version automatically.
- M2: don't render from the autosaved draft or the server's proposal; don't open any route to guests.

## Overlap with existing plans

- **`PRPs/preview-master.md`:** **not a prerequisite for Milestone 1.** M1 touches none of its code (its A/B
  hook is media-element based; the clip uses two in-memory buffers). `matchGains` is a ten-line pure helper
  that whichever plan is built first owns. **It is a prerequisite for Milestone 2**, which extends its
  table (`kind`, `source`, `recipe`, `upload_key`; unique index on `(song_version_id, kind)`), actor,
  access service, routes and player, and adds the `source` option that makes its master the loud finish.
  If M2 must come before it, build its Tasks 6–8 and 10 here with the `kind` column from the start.
- **`PRPs/take-fixes-to-your-daw.md`:** same `Chain` payload and the same does-nothing rule (its D6): one
  frontend helper, `chainActivity.ts`, for both. Its button sits beside M2's on the Listen toolbar. A natural
  small follow-up, not in this plan: a **Take these settings to your DAW** button on the clip card posting
  the clip's chain to its endpoint.
- **`PRPs/automix-verified-chain.md` (ON HOLD, stays on hold):** would produce a chain; loaded into the rack
  it flows through M2 unchanged. Its scipy renderer is route (a), rejected here for user-facing audio; if
  revived for server-side verification it can test against the fixtures Task 13 commits.
- **`PRPs/export-check-mix-or-master.md`:** supplies `upload_stage.limited` for one note; read with `?.`.
  Its change to the loudness rules (no loudness finding at mix stage) would simply remove the trim row.
- **`PRPs/listen-dsp-rack-capabilities.md`:** describes the 13 modules as shipped; nothing changed.
- **`PRPs/arrange-trust-and-hear-the-change.md`:** source of `equalPowerCurves` and the flip recipe.
- **`PRPs/archive/2026-06-27_solve-deterministic-fix-rack.md`, `…_listen-plan-apply-fixes-*.md`,
  `2026-06-28_wire-solve-tier-into-pipeline.md`:** own the solvers, `combineFixes` and the fix overlay.
  Read-only here. Any change to a solver's numbers changes the clip, which is correct.

## Out of scope

- A server-rendered clip (fallback only, see Task 6); clips from specialist or Coach Mix fixes; an "AI" label.
- Storing clips, sharing links, a clip of the demo pre-made on the server.
- Per-stem, sidechain, multiband and dynamics fixes in any render; pitch, tempo, stem-deck mixes.
- M2 for guests or on phones for long songs; local-only full-length download; FLAC/MP3 encoding in the browser.
- True-peak metering in the browser; picking another part on a phone; byte-range loading of remote files.
- Removing the unused `/api/anon/*` endpoints.

## Risks

- **Phone browsers (G4).** `OfflineAudioContext` with an AudioWorklet in mobile Safari is the least-travelled
  path here. Most clips need no worklet (EQ only); a clipping finding brings the limiter. If it fails, the
  choice is a main-thread limiter pass using the same `limiterMath` for the offline render, or the server
  clip. Unknown until measured.
- **The fixes themselves.** The clip makes the solvers' judgement audible for the first time to every
  visitor: fixed moves like "−3 dB at 3.5 kHz" will sometimes sound worse than the original. The A/B is
  honest about that, which is the point, but the owner should hear several real mixes before the flag goes on.
- **"AI recommended."** The owner's sentence says AI; the default clip is rule-based and the screen does not
  say AI (decision 2). If that is not acceptable, the feature changes shape and cost.
- **Subtle or absent difference.** A 2.5 dB cut is hard to hear on a phone speaker, and many reports will
  have nothing whole-mix-fixable. The honest states cover it; expectations should match.
- **A returning visitor on mobile data** must load the whole song (a WAV can be 70+ MB) before a clip exists.
  It is one tap and says so; byte-range loading is the follow-up.
- **The "frozen" engine is edited** (types and an offline option). Live behaviour is meant to be identical.
- **M2:** stands on an unbuilt PRP; P1 with the native compressor is unmeasured; the 48 vs 44.1 kHz gap (P2);
  upload size; "improved" is a strong word carried only by the fixed line and the numbers.

## Confidence

**Milestone 1: 7/10.** No server pipeline, pure functions for every decision, and the fix-to-chain and
engine code already exist. Points off for the offline worklet boot, a new browser loudness meter that must
agree with the Python one, and phone behaviour that only a real device can confirm.
**Milestone 2: 6/10**, as in the first draft: it depends on preview-master, the begin/upload/complete flow
has many states, and its central claim is unproven until P1 and the owner's ears.
