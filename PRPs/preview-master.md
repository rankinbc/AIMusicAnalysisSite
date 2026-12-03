name: "Preview master — a mastered copy of your own mix, compared at matched loudness"
description: |
  From a version's mix (and, if the user picks one, a reference track from their library or an earlier
  version of the same song), the server renders ONE mastered file at a chosen loudness target. The user
  compares Original and Master at the same loudness, reads a plain report of what the master did and what it
  could not fix, and may download the file. Port of the owner's own code:
  C:\claude-workspace\TranceFinisher\tools\master.py (the sound) wrapped in the structure of
  C:\Users\badmin\projects\TranceGen\server\hum2trance\master.py (the engineering).

**Status: DRAFT, written 2026-12-02. Decision 1 answered YES by the owner on 2026-12-02; the build itself is
not yet scheduled.**

---

## Owner decisions needed

| # | Decision | Default if the owner says nothing |
|---|---|---|
| 1 | **A rendered, downloadable file.** `PRPs/automix-verified-chain.md` recorded the owner's 2026-10-04 decision "No rendered file". | **RESOLVED 2026-12-02: yes.** The owner reversed it: "I want to be able to give the user an improved track back so they will want to use my product." Handing back processed audio is now wanted, for the master and for the fixes (see `PRPs/improved-track-download.md`). |
| 2 | Who may run it and what it costs. | `ASSUMED:` registered, non-guest accounts with the `master_enabled` flag (seeded `false`; same grammar as `arrange_enabled`: `false` / `true` / comma-separated user ids). Price `credit_cost_master` seeded `10`, Pro included (price 0), plus `master_daily_limit` seeded `10` renders per user per 24 h for everyone, because with `credits_enabled=false` (today's prod state) the price does nothing and the count is the only brake. Guests and anonymous visitors: closed. |
| 3 | Which worker pool renders it. | `ASSUMED:` the existing `arrange` queue (one thread, its own process). Reason in "Queue" below. |
| 4 | How many masters are kept, and in what format. | `ASSUMED:` one per version (a new one replaces the old), 24-bit FLAC at 44.1 kHz, no MP3 copy. About 70–90 MB for a 7-minute song. |
| 5 | Tone-match strength and the default loudness. | `ASSUMED:` at most ±3 dB in any range (TranceGen's value; TranceFinisher used ±4), default target Gentle −11 LUFS, default tone "leave it alone". |
| 6 | Retention. | `ASSUMED:` the master is a full-quality copy of the user's audio, so the nightly sweep deletes it together with the version's raw audio. |

## Goal

On a new page `/master/$versionId`: pick a loudness target (Streaming −14, Gentle −11, Club −9 LUFS) and
optionally a track whose overall tone to lean toward; wait one to two minutes; flip between **Original** and
**Master** with **Same loudness** on by default; read what the master did and what it could not fix; download
the FLAC. No grade, no score, and the user's mix and report are never changed.

## Why

- A producer cannot judge a mix against released music at mix level: the released track is louder and wins.
  A quick master at a known loudness is the fair way to hear "is this mix ready?" and to take it to the car.
- The honest part is the product: where the tone match hit its limit ("this gap is better fixed in the
  mix") and how much of the song the limiter had to work. Both point back at the mix, which is what SPECTR
  coaches. It fits the standing rules: additive, audio-file first (a plain mix upload is enough), numbers
  shown and the producer decides.
- The DSP exists twice in the owner's own projects and is pure numpy/scipy, so nothing new is installed.

## Which source to port (compared 2026-12-02 by reading and running both)

Both were run on a synthetic 7-minute stereo mix (kick + noise, about −21 LUFS in, Club −9 target) in the
worker venv:

| | TranceFinisher `tools/master.py` | TranceGen `hum2trance/master.py` |
|---|---|---|
| Tone match | 84 bands, each 1/3 octave wide at 1/9-octave steps, 28.9 Hz–17.3 kHz (`1000*2**(arange(-46,38)/9)`), Welch `nperseg=32768`, zeroed at 1 kHz, 9-point moving average (= 1 octave), `clip(d,-4,4)`, `firwin2(8191,…)` | 6 bands `(20,80)…(8000,20000)`, mean removed, cap `TONE_MAX_DB=3.0`, `firwin2(4097,…)` |
| Low end | Butterworth 2nd-order high-pass 22 Hz; side channel 2nd-order high-pass 120 Hz (causal) | no rumble filter; side channel 4th-order zero-phase high-pass 120 Hz (`MONO_BELOW_HZ`) |
| Soft clip | knee: untouched below 0.755 (−2.4 dBFS), tanh above, bounded at 1.51 (`thr = 10**(-0.5/20)*1.6`) | `tanh(x·g)/g`, `CLIP_DRIVE_DB=1.0`: bends the whole signal and bounds it at 0.89 |
| Limiter | 4× oversampled peaks in blocks of 32 (8 input samples), min-hold 25 blocks, 80 ms release, box smooth; ceiling `CEIL_DB=-1.3` sample peak, "lands at about −1.0 to −1.1 dBTP" (not guaranteed) | per-sample gain, 5 ms lookahead, program-dependent release, measured overshoot trimmed so −1.0 dBTP always holds |
| Gain search | bisection 0…24 dB, 14 steps, pyloudnorm | starts at `target − input`, bisection −30…+30, `SEARCH_STEPS=11`, own BS.1770 meter |
| Report | prints tone curve, bands at the cap, limiter >3 dB share and max | JSON: input/output LUFS, LRA, true peak, gain, max reduction, `ab_gain_db` |
| Proven by | the owner's ears on real songs (`references/reference_master.flac`, masters 51_2/51_3) | 8 unit tests + 6 API tests on synthetic audio ("Nothing here is real music") |
| Measured, 7 min | 181 s (tone 21 s + 7 search steps × 22.7 s) | 240 s; **1.87 GB peak memory on a 2-minute file** (float64, per-sample arrays) |
| Measured behaviour | limiter >3 dB on 24% of the song at +14 dB gain | limiter max reduction only 1.5 dB at +14.3 dB gain: the tanh clip did the loudness |

**Recommendation: port TranceFinisher's signal chain inside TranceGen's structure.**

- Sound (clip, limiter, fine tone curve, rumble filter): TranceFinisher. It is the chain the owner has
  judged by ear on real mixes; its limiter keeps block-rate arrays, so memory stays bounded; its knee clip
  leaves the body of the mix untouched; and its report already holds the two honesty numbers this feature
  is about. TranceGen's whole-signal tanh would make "how hard did the limiter work" read near zero while
  the clip did the work, which is the opposite of honest.
- Structure (taken from TranceGen): small named functions, a preset table, the search starting at
  `target − input` (the chain only removes loudness), silence and short-file handling, the input/output
  measurement block, `ab_gain_db`, a JSON-safe report, the measured-overshoot trim that guarantees the
  ceiling, the steeper zero-phase side filter ("so 60 Hz is mono, not nearly"), and its test file as the
  model for ours.
- Four deliberate changes, each with a test: (a) tone cap ±3 dB (decision 5); (b) the curve is zeroed on
  its **median** instead of the single 1 kHz band, because overall level is absorbed by the gain search
  anyway and one odd band at 1 kHz would otherwise shift every other band toward the cap and fill the
  "could not fix" list with false entries; (c) a guarded secant search (3–5 evaluations instead of 7–14),
  since neither source is fast enough as written; (d) the share of the song that was soft-clipped is
  reported next to the limiter share.

## What (user-visible behaviour, state by state)

Entry points (only when `GET /api/versions/{id}/master` says `enabled`): a **Preview master** button in
`SongHeader` (current version) and a **Preview master** item in `VersionRowMenu`, beside Arrange's.

Page `/master/$versionId`, heading **Preview master**, one line under it on every state:
"A quick master of your mix, to judge the mix by and to play in the car. It is not a replacement for a
mastering engineer."

| State | What the user sees |
|---|---|
| Loading | skeleton |
| Not available | "Preview master isn't available on this account." If a master already exists it is still shown with its player and download (losing the flag never locks a user out of their file). |
| Guest (direct URL) | "Create a free account to make a preview master." No entry points are rendered for guests. |
| Audio gone | "This version's audio is no longer stored, so there is nothing to master. Upload the mix again as a new version." |
| Setup | **Loudness** (three cards, one selected): "Streaming · −14 LUFS · Closest to what streaming services play back." / "Gentle · −11 LUFS · Louder, with room left for the drums." (default) / "Club · −9 LUFS · Loud. Expect the limiter to work." **Tone**: "Leave my mix's tone alone" (default) / "Lean toward a reference: [library reference titles]" / "Lean toward an earlier version: [v1, v2…]". Helper text: "Tone matching nudges the overall balance toward the other track, by at most 3 dB in any range. Bigger gaps are reported, not forced." Button **Make preview master** with the cost label ("10 ◆" or "Included"; hidden when credits are off) and "Takes about a minute or two." |
| Rendering | "Making your preview master… This usually takes one to two minutes. You can leave this page." (polls every 2 s) |
| Ready | The player, the report, **Download master (FLAC, 24-bit)**, **Make another** ("This replaces the current preview master."), **Delete**. |
| Failed | the reason in plain words + **Try again**; when credits were charged: "Your credits were returned." |

**Player (Ready).** Two buttons, **Original** and **Master** (keys `A` to flip, Space to play/pause), one
seek bar, and a switch **Same loudness**, on every time the page opens (never remembered as off).
- On: "The master is turned down 6.9 dB so both play equally loud. You are comparing tone and punch, not
  volume." (When the original is the louder one: "Your mix is turned down 2.1 dB so both play equally loud.")
- Off: "Playing at real levels. Louder nearly always sounds better at first. Switch Same loudness back on
  to judge fairly."
- The download is always the file at its real level.

**Report (Ready).** Two short lists built from measured numbers; no colours beyond the neutral text, no grade.

*What this master did*
- "Loudness: −17.8 → −11.0 LUFS (target −11)." Not reached: "Loudness: −17.8 → −10.2 LUFS. It could not
  reach −9 cleanly."
- "Loudest peak: −1.0 dBTP (ceiling −1)."
- "Gain added: +6.9 dB."
- "Bass below 120 Hz was made mono, and rumble below 22 Hz removed."
- "Tone: left as it is." or "Tone leaned toward *Reference title*: +2.1 dB around 60–90 Hz, −1.4 dB around
  3–5 kHz." (the up-to-three largest moves of 1 dB or more)

*What it could not fix*
- Per capped range: "Around 40–70 Hz your mix sits 7.2 dB below *Reference title*. The master added 3 dB;
  the rest is better fixed in the mix." ("above" / "removed" for the other direction.)
- "The limiter pulled back more than 3 dB for 24% of the song (deepest: 4.6 dB)." At or above 10% it adds:
  "That is a lot of limiting. A quieter target, or taming the loudest drum hits in the mix, will sound cleaner."
- "Peaks were rounded off on 3% of the song." (only when ≥ 1%)
- Input already loud (input within 1 LU of the target or louder): "This file is already at −8.2 LUFS, so it
  looks mastered. A preview master works best from a mix with headroom."
- Nothing to say: "Nothing stood out: the limiter rarely worked and no tone gap reached the 3 dB limit."

Failure sentences (exact, tested): "This mix is silent." · "This mix is too short to master (under 10
seconds)." · "This mix is longer than 12 minutes, which the preview master can't handle yet." · "The mix
file for this version is missing." · "The track chosen for tone matching couldn't be read, so nothing was
made." · "Making the master took too long and was stopped." · "The master couldn't be made (…)."

### Success Criteria

- [ ] `master_array` on the synthetic kick-and-noise mix lands within ±0.3 LU of each preset's target with
      true peak ≤ −1.0 dBTP (+0.05), measured with the phase-1 meters.
- [ ] `ab_gain_db` applied to the louder side puts Original and Master within 0.5 LU of each other.
- [ ] Tone match: every band's move is within ±3 dB; a reference that is 8 dB brighter above 5 kHz yields
      capped ranges with `wanted_db` near 8 and `applied_db` 3; a level-only difference yields a flat curve.
- [ ] The report's limiter share and clip share match direct recomputation from the gain curve.
- [ ] Output file is FLAC `PCM_24`, 44.1 kHz, stereo; rendering twice gives identical samples.
- [ ] A 7-minute stereo file renders in under 150 s on the dev machine with peak memory under 2 GB
      (recorded in the PRP after Task 1). `run_pipeline` goldens are untouched.
- [ ] Worker: `render_master` rides `arrange`, stores the object, sets the row `ready` with the report; a
      time-out or crash leaves the row `failed` (give-up hook), never `processing` forever.
- [ ] BFF: owner-scoped; guests blocked by GuestGuard with no inventory edit; flag, busy, no-audio, daily
      limit and insufficient-credits answers; a failed render is refunded exactly once.
- [ ] Deleting the version, the song or the account, and the retention sweep, each remove the stored object.
- [ ] Frontend: every state in the table renders; Same loudness is on by default and sets the right gains.
- [ ] `./scripts/test-changed.ps1 -Full` green.
- [ ] **The owner listens**: SPECTR's master of a real mix against TranceFinisher's master of the same mix
      and reference (Task 12). Tests cannot settle the sound; this is required before "done".

## All Needed Context

### Documentation & References

```yaml
# Code being ported (outside this repo: copy and adapt, never import)
- file: C:\claude-workspace\TranceFinisher\tools\master.py
  why: ref_curve (lines 22-30), tone_match (33-40), limit (43-57), the search + report lines (81-88).
       These are the constants to carry over; see "Constants" below.
- file: C:\claude-workspace\TranceFinisher\tools\audiolib.py
  why: load() resamples to 44.1 kHz stereo float32; true_peak_db is a plain 4x resample_poly max.
- file: C:\Users\badmin\projects\TranceGen\server\hum2trance\master.py
  why: master_array (169-222) is the shape of our entry point: report dict, silence branch, ab_gain_db.
       true_peak_envelope (64-77) shows chunked 4x oversampling with a 64-sample pad (bounded memory).
       mono_below (48-55) and the overshoot trim in limit (108-110) are taken as they are.
- file: C:\Users\badmin\projects\TranceGen\server\tests\test_master.py
  why: The test model: pink() and kick() synthetic mix, per-stage tests, preset targets, A/B match,
       silence/short, reference tone. Port the fixtures; note they use 48 kHz to exercise resampling.

# This repo: analysis
- file: components/analysis/src/audio_analysis/arrange/audio_io.py
  why: load_44k(path) -> (channels, samples) float32 at 44.1 kHz, MP3 via converters.to_wav; as_stereo.
       Reuse both. Raises ValueError when undecodable.
- file: components/analysis/src/audio_analysis/phases/phase1_universal.py   # lines 266-300
  why: integrated_lufs(y, sr) and true_peak_dbtp(y, sr): the conformance-tested meters. They take
       (channels, samples). Use them for every reported number so the master report agrees with the analysis.
- file: components/analysis/src/audio_analysis/arrange/render.py
  why: How a renderer is laid out here (pure array function + thin file function), and why Arrange writes
       seeded-TPDF 16-bit: PRPs/arrange-trust-and-hear-the-change.md D4 ("an 8-minute 24-bit FLAC is about
       1.5x the size, and the reel and flip matter most on phones"). Its _limit holds a splice to the
       source's own sample peak; it is not a loudness limiter. Do not reuse it.
- file: components/analysis/tests/arrange/synth.py + test_render.py          # synthetic-audio test style

# This repo: worker
- file: components/worker/app/arrange_actor.py
  why: THE pattern. _load_render / _render / _store_render = short tx, DSP with no tx, short tx;
       object_store.resolve_local / cleanup_local / put_file / delete_object; tmp file + os.replace.
- file: components/worker/app/arrange_lib/persist.py        # mark_*_failed helpers, json_safe, utc_now
- file: components/worker/app/runlog/hooks.py               # lines 163-174: @on_give_up for the arrange actors
- file: components/worker/app/dramatiq_app.py               # line 77: actor module imports; 127: declare_queue("arrange")
- file: components/worker/tests/test_actor_queues.py        # EXPECTED_QUEUES: add render_master -> "arrange"
- file: components/worker/tests/arrange/conftest.py + test_render_actor.py   # sqlite db fixture + fake package
- file: components/worker/app/account_deletion_actor.py     # lines 75-84: arrange render keys SQL (add ours)
- file: components/worker/app/retention_actor.py            # _version_keys (112), _load_candidates (432), run_sweep (498)

# This repo: BFF
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.Messages.cs   # lines 71-134
  why: charge before rows are tracked, 402 envelope, usage_events row, refund on save or enqueue failure.
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.Media.cs      # StreamRender: MediaDelivery.ServeAsync
- file: components/bff/src/Spectr.Bff/Endpoints/ArrangeEndpoints.cs            # MessagePriceAsync (221-230), error helpers
- file: components/bff/src/Spectr.Bff/Services/ArrangeAccess.cs                # Resolve() flag grammar, VersionAsync, RenderKeysForVersionsAsync
- file: components/bff/src/Spectr.Bff/Endpoints/JobEndpoints.cs                # ~line 312: refund on read of a failed job (the pattern for ours)
- file: components/bff/src/Spectr.Bff/Services/CreditPricing.cs                # add Master; flag credit_cost_master
- file: components/bff/src/Spectr.Bff/Services/MediaDelivery.cs                # ServeAsync(…, downloadName:) local-first, else presigned 302
- file: components/bff/src/Spectr.Bff/Program.cs                               # lines 135-143: the ?t= whitelist
- file: components/bff/src/Spectr.Bff/Endpoints/VersionEndpoints.cs            # ~418 DeleteVersion key collection
- file: components/bff/src/Spectr.Bff/Endpoints/SongEndpoints.cs               # ~281 song delete key collection
- file: components/bff/src/Spectr.Data/Migrations/20261124223643_AddArrange.cs # lines 196-225: flag seed SQL, Down()
- file: components/bff/src/Spectr.Data/Entities/ArrangeRender.cs + ArrangeModelConfig.cs   # entity + config style
- file: components/bff/tests/Spectr.Bff.Tests/ArrangeTestKit.cs + ArrangeMediaTests.cs + ArrangeMessagesTests.cs
- file: components/bff/tests/Spectr.Bff.Tests/GuestGuardInventoryTests.cs      # must pass UNCHANGED

# This repo: frontend
- file: components/frontend-spectr-v2/src/features/arrange/useAbPlayer.ts
  why: The flip recipe (seek the hidden element ahead by a measured lead, await 'seeked', play, 20 ms
       equal-power crossfade, pause the old side), one AudioContext on the first gesture, the ?t= src set
       once, createMediaRetry on a stream error. It is 502 lines and tied to the cut-list position map
       and the Seam Reel: MIRROR it in a small new hook, do not extend it.
- file: components/frontend-spectr-v2/src/features/arrange/abReel.ts            # equalPowerCurves (reuse)
- file: components/frontend-spectr-v2/src/features/listen/media-retry.ts        # createMediaRetry (reuse)
- file: components/frontend-spectr-v2/src/features/arrange/api.ts               # query keys, polling, useArrangeEnabled
- file: components/frontend-spectr-v2/src/features/arrange/dawPlanExport.ts     # downloadArrangeFile, slugify (reuse)
- file: components/frontend-spectr-v2/src/routes/_app/arrange.$versionId.tsx    # thin route shell with key={versionId}
- file: components/frontend-spectr-v2/src/features/song/{SongConsole,SongHeader,VersionRowMenu}.tsx   # onArrange wiring to copy

# Related plans
- file: PRPs/automix-verified-chain.md                  # the 2026-10-04 "No rendered file" decision
- file: PRPs/archive/2026-11-25_arrange-m1-m3.md        # D9 (own pool), D10 (FLAC), deletion rules
- file: PRPs/listen-dsp-rack-capabilities.md            # the Listen rack already calls itself a "mastering / loudness preview"
```

### Constants carried over (quote these in `master/config.py`)

```python
SR = 44100
PRESETS = {"streaming": -14.0, "gentle": -11.0, "club": -9.0}      # TranceGen PRESETS; ceiling -1.0 dBTP
CEILING_DBTP = -1.0
LIMIT_INTERNAL_DB = -1.3   # TranceFinisher CEIL_DB: block-level ceiling at 4x; the overshoot trim guarantees -1.0
HIGHPASS_HZ = 22.0         # butter(2, 22, "high"), causal sosfilt            (TranceFinisher tone_match)
MONO_BELOW_HZ = 120.0      # side: butter(4, 120, "high") with sosfiltfilt     (TranceGen mono_below)
CLIP_THR = 10 ** (-0.5 / 20) * 1.6      # 1.5105; knee at CLIP_THR/2 = 0.755  (TranceFinisher limit)
LIMIT_BLOCK = 32           # samples at 4x = 8 input samples
LIMIT_LOOKAHEAD_BLOCKS = 12             # min-hold over 2*12+1 blocks (4.5 ms), box smooth over 12
LIMIT_RELEASE_S = 0.08
TONE_CENTRES = 1000 * 2 ** (np.arange(-46, 38) / 9)   # 84 centres, 28.9 Hz .. 17.3 kHz
TONE_BAND_OCT = 1 / 3      # each band spans c*2**(-1/6) .. c*2**(1/6)
TONE_SMOOTH = 9            # moving average over 9 centres = 1 octave, edge-padded by 4
TONE_MAX_DB = 3.0          # decision 5 (TranceFinisher: 4.0)
TONE_FIR_TAPS = 8191
WELCH_NPERSEG = 32768
SEARCH_TOL_LU = 0.1; SEARCH_MAX_EVALS = 7; GAIN_LO_DB, GAIN_HI_DB = -30.0, 24.0
HARD_LIMIT_DB = 3.0        # "worked hard" = more than 3 dB of reduction      (TranceFinisher report line)
HARD_SHARE_NOTE_PCT = 10.0 # provisional: the owner's ears decide
MIN_SECONDS, MAX_SECONDS = 10.0, 720.0
SILENT_LUFS = -70.0        # the phase-1 meter's sentinel
MASTER_VERSION = 1         # bump whenever the same input would give different samples
```

### Current tree (the parts this touches)

```
components/analysis/src/audio_analysis/arrange/{audio_io,render}.py     # reused / read
components/worker/app/{arrange_actor.py, arrange_lib/, runlog/hooks.py, dramatiq_app.py,
                       account_deletion_actor.py, retention_actor.py}
components/shared/aimusic_shared/{models.py, models_arrange.py}
components/bff/src/Spectr.Bff/{Endpoints/Arrange*.cs, Services/ArrangeAccess.cs, Services/CreditPricing.cs}
components/bff/src/Spectr.Data/{Entities/Arrange*.cs, ArrangeModelConfig.cs, AppDbContext.cs, Migrations/}
components/frontend-spectr-v2/src/{features/arrange/, features/song/, routes/_app/arrange.$versionId.tsx}
```

### Desired tree (★ new)

```
components/analysis/src/audio_analysis/master/ ★
  __init__.py        # MASTER_VERSION, PRESETS, MasterError, master_array, master_file
  config.py          # the constants above
  tone.py            # tone_curve(x, ref) -> ToneCurve; tone_fir(curve); capped_ranges(curve)
  dynamics.py        # highpass, mono_below, soft_clip, limit (block-rate, chunked 4x), LimitStats
  chain.py           # master_array (prepare once, search, measure, report), master_file (load, write PCM_24)
components/analysis/tests/master/ ★
  __init__.py, synth.py (pink, kick, mix fixtures), test_tone.py, test_dynamics.py, test_chain.py
components/worker/app/master_actor.py ★          # render_master(master_id, attempt)
components/worker/app/master_lib/persist.py ★    # load_inputs, store_ready, mark_failed
components/worker/app/{runlog/hooks.py, dramatiq_app.py, account_deletion_actor.py, retention_actor.py}  # small edits
components/worker/tests/master/ ★                # conftest.py (db + fake_am), test_render_master_actor.py
components/worker/tests/test_actor_queues.py     # +1 actor
components/shared/aimusic_shared/models_master.py ★ ; shared/tests/test_master_orm.py ★
components/bff/src/Spectr.Data/Entities/VersionMaster.cs ★ ; MasterModelConfig.cs ★ ;
                       Migrations/<ts>_AddVersionMasters.cs ★ ; AppDbContext.cs (DbSet + Configure call)
components/bff/src/Spectr.Bff/Endpoints/MasterEndpoints.cs ★       # 5 routes
components/bff/src/Spectr.Bff/Services/MasterAccess.cs ★           # flag, price, daily count, key collection
components/bff/src/Spectr.Bff/DTOs/MasterDtos.cs ★
components/bff/src/Spectr.Bff/Services/{CreditPricing,DramatiqTasks}.cs ; Program.cs (MapMasterEndpoints, DI)
components/bff/src/Spectr.Bff/Endpoints/{VersionEndpoints,SongEndpoints}.cs   # key collection on delete
components/bff/tests/Spectr.Bff.Tests/MasterEndpointsTests.cs ★ ; MasterDeletionTests.cs ★
components/frontend-spectr-v2/src/routes/_app/master.$versionId.tsx ★
components/frontend-spectr-v2/src/features/master/ ★
  MasterPage.tsx (+ .module.css)   # state switch
  MasterSetup.tsx                  # loudness cards, tone source, cost label
  MasterPlayer.tsx                 # Original / Master, Same loudness, seek bar
  MasterReport.tsx                 # the two lists
  useMasterAb.ts                   # two <audio> + gains + flip (mirrors useAbPlayer's recipe)
  masterReport.ts                  # pure: report -> lines ; matchGains(abGainDb, matched)
  api.ts, types.ts
  __tests__/{masterReport,matchGains}.test.ts, MasterPage.test.tsx, MasterPlayer.test.tsx
components/frontend-spectr-v2/src/features/song/{SongConsole,SongHeader,VersionList,VersionRowMenu}.tsx  # entry points
CLAUDE.md, docs/STARTUP.md (#3c), docs/runbook.md      # see Task 12
```

### Known Gotchas & Library Quirks

```text
# Axis order. The ported maths is written for (frames, 2); SPECTR's loaders and meters use
#   (channels, samples). Keep the ported code in (frames, 2) and convert at exactly two places:
#   x = load_44k(path).T on the way in, integrated_lufs(y.T, SR) / true_peak_dbtp(y.T, SR) for meters.
#   A wrong transpose gives silently wrong LUFS (CLAUDE.md pyloudnorm gotcha).
# Memory. Neither source fits a one-thread worker as written: TranceGen peaked at 1.87 GB on a 2-minute
#   file; TranceFinisher upsamples the whole song at once (about 600 MB for 7 minutes, per search step).
#   Rules for the port: float32 throughout; 4x oversampling in 10 s chunks with a 64-sample pad
#   (TranceGen true_peak_envelope); limiter gain kept at block rate and only interpolated when applied.
# The release loop in TranceFinisher's limit is a Python for-loop over blocks (2.3 million for 7 minutes,
#   about 1 s). Keep it: vectorising it means changing the release shape, and the sound is what is proven.
# The tone FIR has 8191 taps: use fftconvolve(mode="same") (zero delay). A mix shorter than the FIR is
#   refused earlier by MIN_SECONDS.
# The soft clip is bounded at 1.51, so the limiter can never show much more than about 5 dB of reduction;
#   past that the clip does the work. That is why the clip share is part of the report.
# Loudness of the search steps must come from the same meter as the reported numbers (phase-1
#   integrated_lufs). If Task 1 shows it is the memory or time problem, port TranceGen's streaming
#   Loudness class for the search only and add a test that it agrees with the phase-1 meter within 0.1 LU.
# 24-bit needs no dither (quantisation noise sits near -144 dBFS). Convert yourself:
#   np.round(np.clip(y, -1, 1) * 8388607).astype(np.int32) << 8, then sf.write(..., subtype="PCM_24").
#   Writing float and letting soundfile convert is also exact at 24-bit, but the explicit form is what
#   the determinism test pins.
# numpy<2 venv: $env:SPECTR_PYTHON='C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'.
# Not a pipeline phase. run_pipeline output is guarded byte-identical by the golden snapshots; this is a
#   separate package and a separate actor (the Arrange prep is the precedent). Do not import master/ from
#   pipeline.py or any phase.
# Dramatiq: actors are sync def; TimeLimitExceeded is a BaseException, so the row needs an @on_give_up
#   hook; never hold a transaction open during the render (3-phase pattern).
# EF: snake_case columns; jsonb as string + TypeName; write-path lookups must be TRACKED (one
#   AsNoTracking in a join makes the whole query no-tracking and SaveChanges drops the update).
# A new mutating /api route is closed to guests by default (GuestGuard). Add no AllowGuest marker;
#   GuestGuardInventoryTests must pass without an edit.
# The ?t= audio whitelist is: path starts with /api/versions/ (or /api/arrange/proposals/) AND ends with
#   /audio. GET /api/versions/{id}/master/audio already matches: no Program.cs change for it.
# References: song_versions.reference_path is a legacy column that nothing in the BFF writes any more.
#   The live "reference the user uploaded" is a reference_tracks row (user-owned, file_path), linked to an
#   analysis by analysis_jobs.reference_id. Tone sources read reference_tracks, not reference_path.
# The original stream is the user's upload as stored (maybe MP3, maybe 48 kHz); the master is 44.1 kHz
#   FLAC decoded from the worker's own decode of that upload. On MP3 uploads the two can sit a few tens of
#   milliseconds apart in the browser. The flip crossfades over 20 ms, so this is heard as a tiny skip at
#   worst; do not try to correct it.
# Shared demo assets (audio/demo/) are never deleted: always delete through DeleteUnlessSharedAsync /
#   is_shared_key, even though master keys live under audio/master/.
# Other sessions have uncommitted edits in runlog/hooks.py, dramatiq_app.py and arrange files: add new
#   functions in their own hunks, never reformat, and stage only this PRP's paths when committing.
```

## Implementation Blueprint

### Data models and structure

```python
# audio_analysis.master (public API)
class MasterError(ValueError): ...            # str(exc) is the user-facing sentence
def master_array(x: np.ndarray, *, preset: str, reference: np.ndarray | None = None,
                 tone_name: str | None = None) -> tuple[np.ndarray, dict]:
    """x, reference: (frames, 2) float32 at 44.1 kHz. Returns (master, report). Pure."""
def master_file(mix_path: str, out_path: str, *, preset: str, reference_path: str | None = None,
                tone_name: str | None = None) -> dict:      # loads with load_44k, writes FLAC PCM_24
```

```jsonc
// report (version_masters.report jsonb, served verbatim in snake_case)
{ "master_version": 1, "preset": "gentle", "target_lufs": -11.0, "ceiling_dbtp": -1.0,
  "input":  { "integrated_lufs": -17.8, "true_peak_dbtp": -3.2, "seconds": 421.3 },
  "output": { "integrated_lufs": -11.0, "true_peak_dbtp": -1.0, "seconds": 421.3,
              "sample_rate": 44100, "bit_depth": 24 },
  "gain_db": 6.9, "target_reached": true, "ab_gain_db": -6.8,      // input − output: add to the MASTER to match
  "tone": null | { "name": "Reference title", "max_db": 3.0,
                   "curve": [ { "hz": 28.9, "db": 1.2 }, … 84 points … ],          // applied (capped)
                   "moves":  [ { "lo_hz": 60, "hi_hz": 90, "db": 2.1 } ],           // up to 3, |db| ≥ 1
                   "capped": [ { "lo_hz": 40, "hi_hz": 70, "wanted_db": 7.2, "applied_db": 3.0 } ] },
  "limiter": { "max_reduction_db": 4.6, "share_over_3db_pct": 24.0, "share_any_pct": 61.0 },
  "clip": { "share_pct": 3.1 },
  "low_end": { "highpass_hz": 22.0, "mono_below_hz": 120.0 },
  "notes": [ "already_loud" ] }               // codes only; the frontend owns the sentences
```

```sql
-- version_masters: at most one row per version (EF canonical; mirror in aimusic_shared/models_master.py)
id uuid pk, song_version_id uuid not null unique references song_versions(id) on delete cascade,
user_id uuid not null,                       -- who asked (charge/refund owner); ownership still derives via songs
preset varchar(16) not null,                 -- streaming | gentle | club
tone_source varchar(16) not null default 'none',   -- none | reference | version
tone_reference_id uuid null references reference_tracks(id) on delete set null,
tone_version_id uuid null references song_versions(id) on delete set null,
tone_name varchar(200) null,                 -- snapshot of the title/label shown in the report
status varchar(16) not null,                 -- pending | processing | ready | failed
error text null, attempt int not null default 1, refunded_attempt int not null default 0,
storage_key text null, master_version int null, report jsonb null, seconds double precision null,
requested_at timestamptz not null, completed_at timestamptz null
-- feature_flags seed (idempotent, same migration):
--   ('master_enabled','false'), ('credit_cost_master','10'), ('master_daily_limit','10')
-- storage key: audio/master/{versionId}/m{MASTER_VERSION}.flac
```

```ts
// features/master/types.ts (camelCase envelope; report passed through verbatim)
export type MasterPreset = 'streaming' | 'gentle' | 'club';
export interface MasterDto { id: string; preset: MasterPreset; toneSource: 'none'|'reference'|'version';
  toneName: string | null; status: 'pending'|'processing'|'ready'|'failed'; error: string | null;
  refunded: boolean; report: MasterReport | null; seconds: number | null; requestedAt: string; }
export interface MasterStateDto { enabled: boolean; hasAudio: boolean; price: number; creditsEnabled: boolean;
  rendersLeftToday: number; master: MasterDto | null;
  references: { id: string; title: string }[];            // the user's library references that have a file
  versions: { id: string; label: string }[]; }            // OTHER versions of this song with audio
```

### Queue: why `arrange`

A master is one to two minutes of single-threaded numpy with a few hundred MB of arrays. That rules out
`coach`/`ai` (four-thread interactive pool for I/O-bound LLM calls) and `maintenance`. On
`analysis-paid`/`analysis-free` it would wait behind a multi-minute analysis and, worse, hold one up. The
`arrange` pool is already "one thread, own process, renders the user's own audio", both features are
flag-gated and low volume, and a new pool would cost another resident Python process on the prod host plus
a compose service, a launcher window and a STARTUP.md entry. The price: an Arrange song prep queued behind
a master waits up to two minutes. If that is ever felt, moving is one constant plus a `declare_queue` and a
new worker service. `render_master` therefore declares `queue_name="arrange"`.

### Ordered tasks

**Task 1 — Measure before porting (30 minutes, no product code).** In
`output/master/2026-12-xx_port-baseline/`, run TranceFinisher's `master.py` chain on one real 7-minute mix
from the dev library with `references/reference_master.flac`; record wall time, peak memory and the printed
report. This is the by-ear and by-number baseline for Task 12. Write the three numbers into this PRP.

**Task 2 — `master/config.py`, `tone.py`.**
```python
def tone_curve(x, ref) -> ToneCurve:                       # x, ref: (frames, 2) float32
    f, Px = welch(x.mean(1), SR, nperseg=min(WELCH_NPERSEG, len(x))); _, Pr = welch(ref.mean(1), …)
    band = lambda P: [10*log10(P[(f >= c*2**(-1/6)) & (f < c*2**(1/6))].mean() + 1e-30) for c in TONE_CENTRES]
    d = band(Pr) - band(Px)
    d = convolve(pad(d, 4, mode="edge"), ones(9)/9, "valid")   # smooth FIRST …
    d -= median(d)                                              # … then zero on the median (change b)
    return ToneCurve(centres=TONE_CENTRES, wanted=d, applied=clip(d, -TONE_MAX_DB, TONE_MAX_DB))
def tone_fir(curve):   # firwin2(TONE_FIR_TAPS, [0, *centres, SR/2]/(SR/2), 10**([a0, *applied, aN]/20))
def capped_ranges(curve):  # merge adjacent centres with |wanted| >= TONE_MAX_DB - 0.01 into
                           # {lo_hz, hi_hz, wanted_db (largest magnitude in the run), applied_db}
def top_moves(curve):      # up to 3 runs of same-sign |applied| >= 1 dB, largest first
```
Reference shorter than `MIN_SECONDS` or silent → `MasterError("The track chosen for tone matching couldn't
be read, so nothing was made.")`.

**Task 3 — `master/dynamics.py`.**
```python
def highpass(x):      # sosfilt(butter(2, HIGHPASS_HZ, "high", fs=SR, output="sos"), x, axis=0)
def mono_below(x):    # mid/side; side = sosfiltfilt(butter(4, MONO_BELOW_HZ, "high", …)); guard short input
def soft_clip(y):     # k = CLIP_THR/2; where |y| > k: sign(y)*(k + k*tanh((|y|-k)/k)) else y
                      # also returns share of samples with any channel above k
def limit(y) -> tuple[np.ndarray, LimitStats]:
    # 1. pk[blocks]: 4x resample_poly of y in 10 s chunks (+64-sample pad each side), abs, max over
    #    LIMIT_BLOCK samples and both channels. Never hold the whole upsampled song.
    # 2. req = minimum(1, 10**(LIMIT_INTERNAL_DB/20) / maximum(pk, 1e-9))
    #    req = minimum_filter1d(req, size=2*LA+1, mode="nearest")
    # 3. release loop (as ported): cur = t if t < cur else t + (cur - t)*rel,
    #    rel = exp(-(LIMIT_BLOCK/4) / (LIMIT_RELEASE_S*SR))
    # 4. g = minimum(uniform_filter1d(g, size=LA, mode="nearest"), req)
    # 5. gs = interp(arange(len(y)), arange(nb)*(B//4) + B//8, g); out = y * gs[:, None]
    # 6. overshoot = true_peak_dbtp(out.T, SR) - CEILING_DBTP; if > 0: out *= 10**(-overshoot/20)
    # stats: max_reduction_db = -20*log10(g.min()); share_over_3db_pct = 100*mean(g < 10**(-3/20));
    #        share_any_pct = 100*mean(g < 10**(-0.1/20))
```

**Task 4 — `master/chain.py`.**
```python
def master_array(x, *, preset, reference=None, tone_name=None):
    if preset not in PRESETS: raise MasterError("Unknown loudness target.")
    secs = len(x)/SR
    if secs < MIN_SECONDS: raise MasterError("This mix is too short to master (under 10 seconds).")
    if secs > MAX_SECONDS: raise MasterError("This mix is longer than 12 minutes, which the preview master can't handle yet.")
    in_lufs = integrated_lufs(x.T, SR); in_tp = true_peak_dbtp(x.T, SR)
    if in_lufs <= SILENT_LUFS: raise MasterError("This mix is silent.")
    pre = highpass(x)
    curve = tone_curve(x, reference) if reference is not None else None
    if curve is not None: pre = fftconvolve per channel with tone_fir(curve), mode="same"
    pre = mono_below(pre).astype(np.float32)                 # everything gain-independent is done ONCE
    pre_lufs = integrated_lufs(pre.T, SR)
    def render(g): y, clip_share = soft_clip(pre * 10**(g/20)); out, st = limit(y); return out, st, clip_share
    def loud(g):   out, st, cs = render(g); return integrated_lufs(out.T, SR), (out, st, cs)
    # guarded secant (change c): the chain only removes loudness, so g0 undershoots or lands
    g0 = clip(target - pre_lufs, GAIN_LO_DB, GAIN_HI_DB); L0, best = loud(g0)
    lo, hi = (g0, None) if L0 < target else (None, g0)
    g1 = clip(g0 + 1.5*(target - L0), …)
    for _ in range(SEARCH_MAX_EVALS - 1):
        if abs(L - target) <= SEARCH_TOL_LU: break
        evaluate g1; update the bracket [lo, hi]; keep the evaluation closest to target as `best`
        next g = secant step from the last two points; if it leaves the bracket, or the slope is
                 under 0.05 LU/dB, or no bracket yet → bisect (or step +3 dB toward the missing side)
        stop early when g is pinned at GAIN_HI_DB / GAIN_LO_DB
    target_reached = abs(L_best - target) <= 0.3
    out_lufs/out_tp measured on the final array; ab_gain_db = round(in_lufs - out_lufs, 2)
    notes: "already_loud" when in_lufs >= target - 1.0
    return out, report (rounded, json-safe: no numpy scalars)
```
`master_file`: `x = load_44k(mix).T` (a `ValueError` from the loader becomes `MasterError("The mix file for
this version is missing.")` only for not-found; other decode errors pass their message through as today's
Arrange prep does), same for the reference, call `master_array`, write `PCM_24` FLAC to `out_path` (which
must not exist: write to a temp name and let the actor `os.replace`).

**Task 5 — Analysis tests** (`tests/master/`, synthetic only; port `pink`/`kick` from TranceGen's tests).
- expected: each preset within ±0.3 LU and ≤ −1.0 dBTP; `ab_gain_db` matches within 0.5 LU; PCM_24 44.1 kHz
  stereo; two runs identical; mono input accepted.
- tone: brighter reference → positive moves above 5 kHz, all `|applied| ≤ 3`; +8 dB shelf → a capped range
  with `wanted_db ≈ 8`; reference = the mix at a different level → curve flat within 0.2 dB, `capped == []`;
  a narrow 1 kHz bump in the mix does not push other bands to the cap (the median change).
- dynamics: `mono_below` test and `soft_clip` linear-below-knee test ported from TranceGen; limiter holds
  −1.0 dBTP on loud noise and returns the input untouched (`max_reduction_db == 0`) on quiet input; stats
  equal a direct recomputation from the block gains.
- edge: input already at −8 LUFS with target −14 → negative `gain_db`, note `already_loud`, positive
  `ab_gain_db`; a mix that cannot reach −9 inside `GAIN_HI_DB` → `target_reached False`, no exception.
- failure: silent, 3-second, 13-minute (synthesised at low cost: assert on the length check before any DSP),
  unknown preset, unreadable reference → each `MasterError` sentence exactly.
- search: counts evaluations with a spy; ≤ `SEARCH_MAX_EVALS`.

**Task 6 — DB.** `VersionMaster` entity + `MasterModelConfig` (unique index on `song_version_id`, the three
FKs), `DbSet<VersionMaster> VersionMasters`, migration `AddVersionMasters` (table + flag seed with
`ON CONFLICT (name) DO NOTHING`; `Down()` drops the table and deletes the three flags). Mirror in
`aimusic_shared/models_master.py` (kept out of `models.py`, as `models_arrange.py` is) with status constants;
`shared/tests/test_master_orm.py` builds it on sqlite.

**Task 7 — Worker.** `master_lib/persist.py`: `load_inputs(master_id, attempt)` (returns None when the row is
gone or `attempt` is stale; resolves the mix key and the tone key: `reference_tracks.file_path` or the other
version's `file_path`; flips `pending → processing`), `store_ready(master_id, attempt, key, report, seconds)`
(no-op when the row is gone or the attempt is stale, and then returns the key so the actor deletes the
orphan object), `mark_failed(master_id, attempt, error)`.
```python
@dramatiq.actor(actor_name="render_master", queue_name="arrange", max_retries=1, time_limit=600_000)
def render_master(master_id: str, attempt: int) -> None:
    inputs = persist.load_inputs(mid, attempt)            # None → log + return
    key = f"audio/master/{inputs.version_id}/m{int(am.MASTER_VERSION)}.flac"
    dest = Path(LOCAL_ROOT)/key; tmp = dest.with_name(f"{dest.stem}.{uuid4().hex[:8]}.part.flac")
    try:
        mix, f1 = object_store.resolve_local(inputs.mix_key, LOCAL_ROOT)        # missing → MISSING_MIX
        ref, f2 = resolve_local(inputs.tone_key, LOCAL_ROOT) if inputs.tone_key else (None, None)
        report = am.master_file(mix, str(tmp), preset=inputs.preset, reference_path=ref,
                                tone_name=inputs.tone_name)
        os.replace(tmp, dest)
    except am.MasterError as exc: persist.mark_failed(mid, attempt, str(exc)); return
    except FileNotFoundError:     persist.mark_failed(mid, attempt, MISSING_MIX); return
    except Exception as exc:      logger.exception(…); persist.mark_failed(mid, attempt, f"The master couldn't be made ({type(exc).__name__})."); return
    finally: object_store.cleanup_all([f1, f2]); tmp.unlink(missing_ok=True)
    if object_store.s3_enabled(): object_store.put_file(key, dest, "audio/flac")
    orphan = persist.store_ready(mid, attempt, key, persist.json_safe(report), report["output"]["seconds"])
```
`runlog/hooks.py`: `@on_give_up("render_master")` → `mark_failed(…, "Making the master took too long and was
stopped." if timed out else describe(reason, exc))`. `dramatiq_app.py`: import the module beside the arrange
ones. `test_actor_queues.py`: `"render_master": "arrange"`. `account_deletion_actor.py`: add
`SELECT m.storage_key FROM version_masters m JOIN song_versions v … JOIN songs sg … WHERE sg.user_id = :uid`.
`retention_actor.py`: when a version's raw audio is purged, also delete its master object and its
`version_masters` row (one extra query per purged version, through `is_shared_key`). Actor tests with a
fake `am` (pattern: `tests/arrange/conftest.py`): ready path stores key + report; `MasterError` → failed with
the sentence; missing mix; stale attempt stores nothing; row deleted mid-render → object removed; give-up hook.

**Task 8 — BFF.** `MasterAccess`: `IsEnabledAsync` (config `Master:Enabled` → flag `master_enabled`, parsed
with `ArrangeAccess.Resolve`; guests false), `PriceAsync` (copy of `MessagePriceAsync` reading
`prices.Master`), `RendersLast24hAsync` (count of `usage_events` with `EventType == "master_render"`),
`KeysForVersionsAsync`. `CreditPricing`: `Master` (config `Credits:Prices:Master`, flag `credit_cost_master`,
default 10) appended as the LAST record member. `DramatiqTasks.RenderMaster = "render_master"`.

| Route | Behaviour |
|---|---|
| `GET /api/versions/{id}/master` | Owner (404 otherwise). Returns `MasterStateDto`. Not flag-gated: `enabled` carries the flag. **Refund on read**: when `status == failed` and `refunded_attempt < attempt`, call `RefundChargeAsync(userId, $"master:{row.Id}:{attempt}", $"reversal:master:{row.Id}:{attempt}")`, set `refunded_attempt = attempt` (tracked row), invalidate entitlements. Idempotent on the key, never mints credits. |
| `POST /api/versions/{id}/master` | Body `{ preset, toneSource, toneId? }`. In order: owner 404 → flag 403 `master_disabled` → body 400 `master_request_invalid` → `RawAudioPurgedAt != null` 409 `master_no_audio` → tone source checks (reference owned by the user with a `FilePath`, else 404 `reference_not_found`; version in the SAME song, not this one, not purged, else 400) → 409 `master_busy` when the row is `pending`/`processing` and `requested_at` is under 20 minutes old (older = stale, taken over) → 429 `master_daily_limit` → charge (`ChargeAsync(userId, price, $"master:{rowId}:{nextAttempt}", $"spend:master:{rowId}:{nextAttempt}", null, ct)`, 402 `insufficient_credits` envelope) → upsert the row (`attempt++`, `pending`, clear error/report, keep `storage_key` until the worker overwrites it) + a `master_render` usage event, one `SaveChanges` → enqueue `[rowId, attempt]` on `arrange`. Save or enqueue failure → mark failed (`queue_unavailable`), refund, 503 `master_queue_unavailable`. Returns 202 `{ masterId }`. Closed to guests by GuestGuard. |
| `GET /api/versions/{id}/master/audio` | Owner; 404 unless `ready` with a key; `MediaDelivery.ServeAsync` with Range. Authenticates by header or `?t=` (existing whitelist). Not flag-gated. |
| `GET /api/versions/{id}/master/download` | Same checks; `downloadName: "{song-slug}-v{n}-preview-master-{preset}.flac"`, `rangeProcessing: false`. |
| `DELETE /api/versions/{id}/master` | Owner; 409 `master_busy` while rendering; removes the row, then the object via `DeleteUnlessSharedAsync`. 204. |

`VersionEndpoints.DeleteVersion` and the song delete in `SongEndpoints` add
`MasterAccess.KeysForVersionsAsync` to the keys they already collect before the cascade. Tests
(`MasterEndpointsTests`, `MasterDeletionTests`; factory sets `Master:Enabled=true`): another user's version
404; guest 403 from GuestGuard; flag off 403 but GET still returns the existing master; each 4xx above;
happy path enqueues `render_master` on `arrange` with `[id, 1]`; second POST after ready → `attempt == 2`;
enqueue failure refunds; failed row refunded once across two GETs (credit-economy tests opt in with
`UseSetting`, as the Arrange message tests do); audio 200 and 206 with `?t=`; download has the attachment
name; version/song delete removes the object; `GuestGuardInventoryTests` unchanged and green.

**Task 9 — Frontend data.** `api.ts`: `masterKeys.state(versionId)`, `useMasterState` (polls every 2 s while
`pending`/`processing`), `useMakeMaster`, `useDeleteMaster` (both invalidate the state query: never-stale
rule), `masterPaths.audio/download`. `masterReport.ts` (pure): `matchGains(abGainDb, matched)` →
`{ original, master }` linear gains (`matched` false → 1/1; `ab < 0` → master `10**(ab/20)`; `ab > 0` →
original `10**(-ab/20)`; never above 1), `masterDidLines(report)`, `masterCouldNotLines(report)`,
`hzRange(lo, hi)` ("40–70 Hz", "3–5 kHz"). Unit tests cover every sentence in "What" including the
nothing-stood-out and already-loud cases, and null/absent fields render nothing (never grade absent data).

**Task 10 — Frontend player and page.** `useMasterAb({ originalUrl, masterUrl, gains })`: two
`<audio preload="auto" crossOrigin="anonymous">` → `MediaElementSource` → `GainNode` → destination in one
`AudioContext` created in the first click handler; `flip()` follows useAbPlayer's recipe with an identity
time map and ramps each side to its `gains` value instead of 1; `setGains` ramps the audible side over
20 ms when Same loudness is toggled; `withToken` and `createMediaRetry` as in Arrange; returns a memoised
handle (the `useAudioGraph` rule). `MasterPlayer`, `MasterSetup`, `MasterReport`, `MasterPage` (the state
table), route `master.$versionId.tsx` (thin shell, `key={versionId}`), entry points in
`SongConsole`/`SongHeader`/`VersionList`/`VersionRowMenu` copied from the `onArrange` wiring and gated on
the state query's `enabled` (guests: not rendered). CSS Modules; utility classes `.card`, `.btn`, `.pill`,
`.mono`; no inline styles. Component tests: each state; default switch on; clicking Master calls `flip`;
Make posts the chosen preset and tone; Delete asks first.

**Task 11 — Full gates.** `./scripts/test-changed.ps1 -Full`; apply the migration locally.

**Task 12 — Real-audio check + docs.**
- Script `output/master/<date>_real-check/check.py`: SPECTR master of the Task 1 mix with the same
  reference at Club −9; write the FLAC and the report beside TranceFinisher's; print both sets of numbers.
- **Owner check (required):** on `/master/…` for that song, flip Original/Master with Same loudness on, then
  compare SPECTR's download with TranceFinisher's master in the car or on monitors. Also run one MP3 upload
  (flip alignment), one already-mastered upload (the already-loud line), and one mix from another genre
  with a library reference (does the "could not fix" list read true?). Record the result in a
  "Post-execution" note here; tune `HARD_SHARE_NOTE_PCT` and `TONE_MAX_DB` from it.
- Docs: CLAUDE.md (new "Preview master" section, BFF key routes, worker actor roster, queue topology line
  for `arrange`), `docs/STARTUP.md` #3c (a master stuck on "Making your preview master…" = the arrange
  worker), `docs/runbook.md` (the three flags and how to turn it on), analysis README. Archive this PRP.

### Integration Points

```yaml
DATABASE:
  - migration: AddVersionMasters (table version_masters + 3 feature_flags rows, idempotent)
  - mirror: components/shared/aimusic_shared/models_master.py
CONFIG:
  - Master:Enabled (env Master__Enabled) overrides the master_enabled flag (tests use it)
  - Credits:Prices:Master overrides credit_cost_master
  - no new env vars on the worker; STORAGE_LOCAL_ROOT / S3_* as today
QUEUE:
  - render_master on "arrange" (dev window "SPECTR Worker - arrange", prod worker-arrange); no new pool
ROUTES:
  - Program.cs: api.MapMasterEndpoints(); builder.Services.AddScoped<MasterAccess>()
  - frontend: routes/_app/master.$versionId.tsx (auth-gated by _app)
STORAGE:
  - audio/master/{versionId}/m{MASTER_VERSION}.flac — deleted by: DELETE master, version delete, song
    delete, account deletion actor, retention sweep (with the raw audio)
METERING:
  - usage_events.event_type = "master_render" (daily limit source; shows on the Usage dashboard)
  - credit ledger keys: spend:master:{rowId}:{attempt} / reversal:master:{rowId}:{attempt}
```

## Cost and limits

- **Compute:** no LLM call. Expected 60–120 s of one worker thread for a 7-minute song after the search
  change (baseline as written: 181 s and 240 s). Actor time limit 10 minutes; songs over 12 minutes refused.
- **Memory:** target under 2 GB peak for 12 minutes; Task 1 and a Task 5 measurement confirm it. If the
  prod host cannot spare that beside the other pools, lower `MAX_SECONDS` rather than raise swap.
- **Storage:** about 10–12 MB per minute of 24-bit FLAC (loud masters compress poorly), one per version.
  A user with 20 seven-minute versions who masters all of them holds roughly 1.6 GB; the retention sweep
  and the daily limit bound it.
- **Guests / anonymous:** cannot run it, see it or stream it. Nothing is added to the demo snapshot.

## Validation Loop

```powershell
$py = 'C:\Users\badmin\.venvs\spectr-worker\Scripts\python.exe'; $env:SPECTR_PYTHON = $py

# Level 1 — style
& $py -m ruff check components/analysis/src/audio_analysis/master components/worker/app components/shared

# Level 2 — units (no services needed)
& $py -m pytest -q components/analysis/tests/master
& $py -m pytest -q components/analysis/tests/test_pipeline.py            # goldens still byte-identical
& $py -m pytest -q components/worker/tests/master components/worker/tests/test_actor_queues.py components/worker/tests/arrange/test_hooks_and_wiring.py
& $py -m pytest -q components/shared/tests
cd components/bff; dotnet build
dotnet test --filter "FullyQualifiedName~Master|FullyQualifiedName~GuestGuard|FullyQualifiedName~Arrange"   # Postgres up
dotnet ef database update --project src/Spectr.Data --startup-project src/Spectr.Bff
cd ../frontend-spectr-v2; npx tsc -b; npm run lint
npx vitest run src/features/master src/features/song

# Dev loop while iterating / checkpoint before "done"
./scripts/test-changed.ps1
./scripts/test-changed.ps1 -Full
```

Level 3 — live pass: start the stack per `docs/STARTUP.md` (`./scripts/start-spectr.ps1`), set
`UPDATE feature_flags SET value='true' WHERE name='master_enabled'` on the dev DB, open a song →
**Preview master** → Gentle → Make. Check: the arrange worker window logs `render_master … ready`; the file
exists under `data/audio/master/<versionId>/m1.flac`; the page flips with no gap; Same loudness changes the
level you hear; the download opens in a player and reads −11 LUFS / ≤ −1 dBTP in the analysis of a re-upload;
deleting a throwaway version removes the file.

## Final validation Checklist

- [ ] Owner decision #1 recorded as yes (with the date) at the top of this file
- [ ] Analysis, worker, shared, BFF and frontend tests above pass; `test-changed.ps1 -Full` green
- [ ] Golden snapshots unchanged; no import of `audio_analysis.master` from the pipeline
- [ ] `GuestGuardInventoryTests` green without an edit
- [ ] Every sentence on screen matches the "What" section; no grade, score or colour-coded verdict
- [ ] Refund-once and delete-everywhere paths tested
- [ ] Task 1 numbers and the Task 12 owner check written into this file
- [ ] CLAUDE.md, STARTUP.md, runbook updated; PRP archived

## Anti-patterns to avoid

- Don't make it louder by default in the A/B: Same loudness is on at every page open.
- Don't add a grade, a score, a "mastering quality" label, or the word "professional".
- Don't change the user's mix file, the analysis, or `final_json`; don't feed the master back into analysis.
- Don't put this inside `run_pipeline` or on the `ai`, `coach` or analysis queues.
- Don't port TranceGen's whole-signal tanh or its per-sample float64 limiter; don't upsample the whole song at once.
- Don't "improve" the release loop or the clip shape without the owner listening: the sound is the port.
- Don't raise the tone cap to make a gap disappear; report the gap.
- Don't extend `useAbPlayer.ts`; don't route the master through the Listen rack's `<audio>` element.
- Don't expose `storage_key` in a DTO; don't serve the file without the owner check.
- Don't claim it "sounds right" from tests; only the owner's check settles that.

## Overlap with existing plans

- **`PRPs/automix-verified-chain.md` (ON HOLD):** the decision conflict in "Owner decisions needed" #1. No
  code overlap: AutoMix needs a server version of the *browser rack* (eq, comp, limiter, ms, trim) that
  matches Web Audio; this PRP builds a fixed mastering chain that matches nothing in the browser. The
  metering helpers and the actor/storage shape here would be reusable by AutoMix later.
- **`PRPs/arrange-trust-and-hear-the-change.md`:** owns Arrange's render v2 (`_limit`, seeded TPDF 16-bit).
  Reused: `audio_io.load_44k`. Not reused: its limiter (holds a splice to the source's sample peak) and its
  16-bit decision (made for phone streaming of the Seam Reel; a master is made to be downloaded).
- **`PRPs/archive/2026-11-25_arrange-m1-m3.md`:** the pattern for every layer. Its follow-up "sweep_retention
  for renders of never-kept proposals" is still open: Arrange renders are not in the retention sweep today.
  This PRP covers masters only and leaves that gap as it is.
- **`PRPs/listen-dsp-rack-capabilities.md`:** describes the Listen rack as "mainly a mastering / loudness
  preview" with a browser limiter. The two must not be confused on screen: the rack is live, adjustable
  and never leaves the browser; the preview master is a fixed server chain with a report and a file. This
  PRP adds nothing to the rack and does not load the master into it.

## Out of scope

- An MP3 copy for car stereos that cannot play FLAC (the worker image has ffmpeg; MP3 padding would also
  misalign the A/B, so it could only ever be a download).
- More than one stored master per version; comparing two targets side by side.
- Manual EQ, a custom LUFS target, a switch for the mono-bass step, stem-aware mastering.
- The legacy `song_versions.reference_path` as a tone source; references the user has not uploaded.
- Masters of Arrange proposals; feeding a master into analysis as a new version ("Save as version").
- Guests, the demo account, anonymous visitors.
- Retention for Arrange renders (existing gap, noted above).

### Out of scope here, planned separately

**Rendering the Fix Rack / Coach Mix chain to a downloadable file.** No longer ruled out (owner, 2026-12-02).
It is its own plan, `PRPs/improved-track-download.md`, because it needs a server-side processor for the rack
modules and a parity check against the browser audition. That plan reuses this one's render actor, storage,
level-matched A/B and limits, so build this one first.

## Risks

- **The decision itself** (#1). Until it is a yes this is a document, not a build.
- **Sound.** Proven on one producer's trance mixes against one reference. Other genres, sparse acoustic
  mixes and already-mastered uploads will behave differently; the report tells the truth about it, but the
  owner's check in Task 12 must include at least one non-trance mix.
- **Tone matching to a different song** is a blunt tool. The ±3 dB cap, the 1-octave smoothing and the
  "leave it alone" default keep it safe; the wording says "lean toward", not "match".
- **Worker memory and the shared pool.** A master and an Arrange prep cannot run at once. Watch
  `LLEN dramatiq:arrange` after launch.
- **Expectation.** A file called "master" invites release use. The fixed line under the heading and the
  word "preview" in the button, the page title and the file name carry that; do not shorten them.

## Confidence

**7/10** for one-pass success once decision #1 is a yes. Every layer has a close, working precedent in
Arrange, and the DSP is a port with real constants and a ported test model. The points off: the limiter
must be restructured for bounded memory without changing its sound (new code, judged only by ear), the
search change is new, and the charge / refund-on-read / stale-takeover path in the POST has more branches
than its Arrange model.
