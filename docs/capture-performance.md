# Capture throughput and HUD localization

## Single-picture decoding (2026-11-28)

The tracker and shadow-capture tools now use normal decoding for each one-picture
attempt. `VideoSession` and the separate `exp_tracker.capture` research CLI keep their
keyframe-only default for continuous-reading comparisons (`--full-decode` overrides it).
The screenshot reader, OCR, validation and scheduling rules are unchanged.

Local Windows comparison, two captures per mode on six live streams: four affected
streams returned their first picture in 7.65 s with keyframe-only decoding versus
1.70 s with normal decoding. FFmpeg CPU per attempt averaged 0.145 versus 0.160 CPU-s.
Two already-fast streams stayed around 1.5 s, with CPU increasing from 0.090 to
0.156 CPU-s. These are FFmpeg-only measurements, not total tracker CPU or VPS capacity.
All 24 saved clips produced identical first RGB pictures in both modes. A generated
B-frame fixture reproduced the delay without Twitch; a fixture without B-frames did not.

The original continuous-reading CPU saving in [live capture](live-capture.md)
is a different workload: every one-picture attempt otherwise pays its startup delay again.
These are local measurements; the production rollout observations are recorded below.

## Decoder shutdown comparison and decision (2026-11-28)

**Decision: force-stop the software FFmpeg decoder when a capture session closes.**
The accepted picture is already a complete in-memory byte string. FFmpeg writes only
pictures to our pipe, so there is no recording file or trailer to preserve. Streamlink
still receives graceful termination with the existing two-second fallback. Both children
are waited for, reader threads are joined, and pipes are closed. This also applies when
capture fails or startup is interrupted; no abandoned decoder is allowed to continue.

Two approaches were implemented privately and compared with the original shutdown:

- **Drain:** continue reading and discarding decoder pictures during graceful exit,
  without replacing the returned snapshot; retain the existing timeout and kill fallback.
- **Force:** kill only FFmpeg immediately, keeping Streamlink termination and all
  existing bounded waits, process reaping and pipe/thread cleanup.

Local WSL Ubuntu / Python 3.12.3 / FFmpeg 8.1.3 development build, 36 alternating-order
attempts: an owned 8-second 720p B-frame fixture with both decoding modes, plus two live
streams with normal decoding. Each source/mode/strategy had three trials. Some trials
ran while the Windows regression suite was active. This is a short local comparison,
not a production throughput or hardware-capacity benchmark.

| Mean closing time | Original | Drain | Force |
| --- | ---: | ---: | ---: |
| Generated fixture, keyframes only | 2.0085 s | 0.1661 s | 0.0022 s |
| Generated fixture, normal decoding | 0.5562 s | 0.5915 s | 0.0013 s |
| Two live streams, normal decoding (6 attempts per strategy) | 0.4228 s | 0.4072 s | 0.4462 s |
| FFmpeg CPU per live attempt | 0.2256 CPU-s | 0.2198 CPU-s | 0.1401 CPU-s |

Both approaches removed the reproduced two-second decoder-output stall. Force avoided
more unnecessary decoder work; draining did not materially improve live total closing
time over force because Streamlink teardown dominated. The live timing differences are
small and noisy, so this does **not** establish a live closing-speed win for force.
The simpler force policy was selected for its prompt decoder stop and lower measured
decoder CPU. No new setting or CLI mode is added.

All 36 attempts reaped their children and joined their reader threads. All 18 generated
captures returned identical first-picture pixels across decoding and shutdown modes.
A further six-attempt check compared the exact implemented close method against frozen
original and draining implementations; cleanup and generated-picture equality passed.
Normal live pictures differ between attempts because the streams keep playing.

Validation on the implemented branch:

- Full Windows suite: **3,917 passed, 75 skipped, 1 expected failure**. Skips: 68 missing
  private live-crop cases, six Linux-only cases and one Windows symlink-permission case.
  Existing source fixtures were reused through worktree hard links, without relaxing
  fixture path-containment checks.
- All 206 recorded-frame OCR cases: **204 passed, 1 expected failure, 1 failed**. The
  144-second frame rejects its labelled zero-EXP pair; the same failure was reproduced
  on unchanged main and is already noted in [private test data](private-test-data.md).
- Native Linux selection: **48 passed, 1 failed, no skips**. It exercises real decoder
  cleanup, stalled inputs, preload byte parity, concurrent playback, forkserver recovery
  and the new fast-first-picture test. The local Python 3.12 forkserver crash/recovery
  failure at fresh-worker startup was also reproduced on unchanged main; an isolated
  branch rerun passed, but the final full selection reproduced the failure. This is
  separate from the decoder changes and is not silently reclassified as a skip.

The local comparison above made no VPS changes; the subsequent rollout is recorded
below. The force policy is specific to this picture-pipe decoder and must not be reused
unchanged for a recorder that needs to finish an output file.

## Production rollout observation (2026-11-28)

Capture revision `09c62aa` was fast-forwarded onto main and deployed to the existing
VPS. The 25 focused capture/cleanup tests passed on its Python 3.14 and FFmpeg 8.0.1
before service restart. Tracker restarted at 05:16:36 UTC; API at 05:16:50 because the
VPS also lacked an earlier main-branch API asset registration. No service configuration,
package installation, schema migration or capture-worker increase was needed.

Read-only baseline: 05:03:36-05:13:36 UTC, 611 attempts across 23 channels. Post-startup
observation: 05:17:36-05:26:38 UTC, 557 attempts across 22 channels, covering the first
300-second HUD-cache refresh. The live roster changed slightly; this is an observational
comparison, not a controlled A/B or a long-running capacity guarantee.

| Metric | Before | After |
| --- | ---: | ---: |
| Mean first-picture wait | 3.348 s | 1.671 s |
| Mean capture close | 0.953 s | 0.372 s |
| Mean whole attempt | 5.581 s | 3.193 s |
| Mean scheduling delay | 7.663 s | 0.049 s |
| Median frame gap | 21.436 s | 19.991 s |
| Frame-gap p95 | 33.183 s | 20.332 s |

The seven previously slow streams' mean first-picture waits fell from 7.27-7.76 s to
1.42-1.75 s. Six held mean gaps of 19.99-20.00 s. One temporarily entered the existing
60-second missing-HUD backoff and then resumed successful readings; its whole-window
mean gap was 25.99 s. Every post-window attempt acquired a frame; HUD, identity and
numeric uncertainty still reject readings normally and preserve the last accepted state.

Separate 30-second CPU samples: host busy 67.43% before versus 58.38% after; tracker
1.8125 versus 1.4486 cores; API 0.8587 versus 0.8698 core. Completed attempts in those
samples were 29 and 32, giving approximately 1.875 versus 1.358 tracker CPU-s per
completed attempt. These short samples include different work mixes and are not a
promise of a fixed CPU saving.

Both services remained active with no automatic restarts. The observed journal contained
no tracebacks, worker-startup failures or persistence failures. Public browser/API checks
returned HTTP 200; after the approximately six-minute cold publication rebuild, 20 live
readings were under 60 seconds old. The temporary preflight process reported during
startup had exited on the next check. The merged worktree and branch were removed only
after preserving private measurements and test reports in the main checkout.

No multi-hour soak or larger-roster capacity trial was performed. Existing broader OCR
and local Python 3.12 forkserver test limitations remain as documented above.

## Current CPU reductions

Continuous capture reuses the official batched Twitch status check to skip streams confirmed
offline or live outside MapleStory. Live status and category are checked together about once
a minute, independently of the 20-second capture interval. Newly live streams/category changes
may wait roughly a minute for detection, then normal capture scheduling applies. Missing keys,
API failures and expired/future status timestamps never block capture. A live stream with
an unknown category is still checked.
`--any-category` still skips confirmed offline streams. Local files are unaffected.

The level badge is read by a small digit model in about 0.4 ms; Tesseract's six or more level
passes run only on the few frames the model is unsure of. In a local A/B on five live streams the
mean level-read time fell from 0.6-1.5 s to 1-230 ms per frame ([badge digits](badge-digits.md)).

The coordinator now samples diagnostic CPU/memory once a second rather than 20 times a second.
Short-lived subprocess CPU and brief memory peaks can be missed more often; these sampled
statistics do not control OCR acceptance or scheduling. Use systemd CPU accounting for capacity
comparisons, rather than comparing the old and new sampled CPU totals directly.

The API homepage uses its existing player presenter rather than copying the entire card first.
Restart-cache signatures hash length-framed exact payload bytes instead of JSON-escaping another
copy of every payload. Source limits, closed-run memoization, restart verification and public
values are preserved. See [restart recovery](restart-recovery.md) for cache behavior.

Local synthetic CPU comparison (Windows, 2026-10-24): 16 channels with 359 attempts
each, unchanged as-of clock and identical homepage responses. Alternating before/after
batches of ten uncached presentations, 60 calls each, took a median **101.6 → 68.0 ms
CPU per homepage** (33% less). Hashing a 59-attempt open run, 8,000 calls each, took
**0.211 → 0.148 ms CPU per signature** (30% less). These measure the changed operations,
not total API CPU, live capture throughput or VPS savings. Temporary synthetic databases
were removed. A controlled before/after VPS benchmark remains a follow-up.

A read-only 15-minute observation of deployed revision `1743aa2` on the 4-vCPU VPS,
2026-10-25 01:31–01:46 UTC, found average host CPU **98.8%**: tracker **2.951 cores**,
API **0.984 core**, no retention job. Fifteen channels produced **433 frames from
434 attempts**, with no offline failures and one `source_ended`. Mean frame-capture
interval was **31.25 s**, p95 **42.39 s**. Earlier observations were roughly 49 s /
62 s with 16 frame-producing channels; the changing live mix makes this an
observational comparison, not a controlled A/B. The capture gate removed offline
attempts, but overall CPU remained saturated while more live frames were acquired.

The earlier throughput measurements below predate these changes.

## Uncompressed frame transfer (PPM)

FFmpeg now hands capture sessions binary PPM (raw RGB with a 15-byte header) instead of PNG.
The PNG encode was most of FFmpeg's work per capture. Frames are pixel-identical, so OCR inputs
are unchanged. `read_ppm` checks the exact header and the pixel limit before reading the body.
`frame_sha256` now hashes the PPM bytes: still a content hash of the decoded frame, but it no
longer matches hashes recorded before this change (only distinctness within a run is used).
`collect_hud_frames.py` still asks for PNG, because it saves FFmpeg's native files as fixtures.

Measured:

- **VPS, read-only `/proc` sampling, 2026-11-17, PNG code:** about 41 captures a minute. Each
  FFmpeg process used **0.6–1.4 CPU-s** (typically ≈1.0), about a quarter of tracker CPU. Over the
  same minute, the resident Tesseract workers used ≈2.4 CPU-s per capture, Streamlink ≈0.27 and
  the coordinator ≈0.3.
- **Workstation, the production command on three recorded 1080p Twitch clips, first frame then
  terminate:** median FFmpeg CPU **0.23–0.28 s with PNG, 0.08–0.11 s with PPM**. Python decode
  plus SHA-256 in the coordinator: 35–42 ms → 14–27 ms per frame.

Not measured: the VPS saving. If it scales like the workstation, the estimate is
≈0.6 CPU-s less per capture. The October estimate ("≈3 %, low value", in
[throughput research](throughput-architecture-research.md)) used a workstation-only FFmpeg figure.

## Region cache with layout-first scans (2026-11)

`--hud-cache-seconds N` (opt-in) now combines with `--resident-tesseract` layout-first scans and
the database roster. Per channel, a capture first reads a small box around the last **unique
full-frame** HUD (`adaptive_hud.CachedLocator`); full-frame scans use layout-first as before.
The whole frame is scanned again:

- at least every N seconds, and whenever the region finds 0 or ≥2 HUDs, different spacing,
  a moved EXP/level box or a changed frame size (the existing `same_layout` checks);
- while the character has no confirmed name, or its latest name read disagrees with it;
- after a capture that recommended holding its reading (name mismatch, pending switch,
  unverified numeric anomaly) or saw a level change or contradictory numbers;
- while the saved level guard is confirming any level above its floor. Only full-frame name
  reads vote: a skip or a level-up on a percentage-only HUD needs five within
  five minutes. Until 2026-11-21 only skips requested full frames, so a percentage-only
  level-up got one vote per periodic full scan and never confirmed. One stream was held at
  its old level for a whole stream. Replaying its 199 production frames with full-frame name reads
  confirmed the new level about 90 s in.
- while the latest capture's neural level reads above the floor. A percentage-only HUD shows no EXP
  numbers, so the level-change trigger above never fired, and a skip's vote chain could only start on
  a periodic full scan. Measured case (2026-11-26): an 83 to 89 skip; replaying 168 production frames
  confirmed it 4 times an hour with full scans instead of once. Cost: these captures were 428 of
  71,460 (0.6 %) in the 24 hours before, about 0.7 s each on the VPS.
- after a capture that raised an error.
- while a misread name still holds the character's frames. The hold clears only on a full-frame
  name read, and the capture's own name doubt asks for just one. Measured case (2026-11-26): one
  misread, then a blurry full-frame read, held a stream for 5 minutes until the next periodic scan.
  In the 24 hours before, 1,504 of 87,065 captures carried such a hold (most already rescan for
  their own name mismatch); 128 were held only by a stale misread.

Name evidence from a cached capture keeps `provenance.search = "cached_region"`, which
automatic character confirmation already ignores, so switches and discovery still rest on
full-frame scans. A cached capture never leases a layout worker; it takes pool workers call
by call, so 6 capture threads cannot deadlock on 4 native workers. Records carry
`hud_layout.path = "cached_region"`.

On 2026-11-18, the VPS kept capturing three streams while the level guard held
their readings. Periodic full scans were often farther apart than the two-minute
confirmation window, and intervening cached reads could replace a pending vote.
A disposable PC trial seeded with the last accepted levels confirmed all three
using consecutive full-frame name reads, then resumed regional scans. The VPS
logs establish the failure mode. Recovery with this change on the VPS is untested.

**Production evidence for the policy** (read-only query of the VPS database, last 24 hours,
2026-11-17): 43,620 captures over 42 streamers. 99.90 % of consecutive single-HUD captures
kept the EXP box within the cache tolerance; every streamer was ≥ 99.1 % stable; the
median shift was 0 px, p99 4.7 px. Only 17 frames (0.04 %) reported two HUDs, and all 17 were
one HUD found twice (EXP boxes a few pixels apart, one HUD before and after); none was a
second game client. Those frames are rejected today; the cache reads them.

**Paired replay** through the real `capture_attempt`, resident Tesseract, resident RapidOCR
and `IdentityCapture`, with a virtual 20 s clock and N = 300: full scan every frame versus
the cache, 441 frames (13 fresh live sequences of 18 frames at 20 s, plus the three sample
recordings at 80–140 s spacing). 345 frames took the cached path. Workstation wall time
850 s → 336 s for the whole attempt (2.5×). 9 frames differed:

| Outcome | Frames |
| --- | ---: |
| Cache recovered a reading the full scan rejected or missed (values checked against the pixels) | 5 |
| Same numbers, different separator character in raw text | 1 |
| Cache read malformed text where the full scan was clean (rejected, not stored) | 2 |
| Cache misread a percentage with a spurious leading `1`; the EXP-table check marks it `conflict` | 1 |

No incorrect value passed the EXP-table check in either mode. Crops taken from the last
full scan's geometry instead of the region's own boxes were tried and were worse (5
cache-only rejections against 4 recoveries), so the region geometry is kept.

**Local trial** (workstation, `msxp tracker` from this branch, a new database, 13 live streamers
at 20 s, `--workers 6 --stagger-capture --resident-neural --resident-tesseract
--hud-cache-seconds 300`, 30 minutes, saved crops on): 1,143 attempts, 855 recognized. 696
(81 %) took the cached path, with mean recognition **0.39 s** against 1.77 s for layout-first
selective and 2.39 s for full fallback. Each trial pair was bracketed by production's
readings of the same stream (read-only VPS query): 576 pairs, 2 outside the bracket, both by
under 0.02 % and both confirmed correct in their saved crops (the production frame was a
second or two older). 3 pairs failed the EXP-table check, all from one streamer's misread
level badge, one of them on a full scan.

**VPS rollout, 2026-11-18** (main `ddfd471`, `MSXP_CAPTURE_LIMITS=--hud-cache-seconds 300` in
`/etc/msxp/roster.env`, only `msxp-tracker` restarted at 08:48 UTC). Read-only `/proc` samples
(CPU-seconds per capture, from FFmpeg PIDs started) and read-only database queries:

| Per capture | 08:42 (PNG, no cache) | 09:06–09:09 (PPM + cache) |
| --- | ---: | ---: |
| Resident Tesseract workers | 2.62 s | 1.17 s |
| Coordinator with reaped FFmpeg children | 1.70 s | 0.54 s |
| Streamlink (forkserver children) | 0.26 s | 0.26 s |
| RapidOCR worker | 0.10 s | 0.12 s |
| **Tracker total** | **4.73 s** (2.84 cores at 36/min) | **2.09 s** (1.29 cores at 37/min) |

Capture gaps stayed at a 20 s median. Readings usable (strict or grammar-recovered) per
unique-HUD frame: 99.3 % in the hour before, 99.8 % after; no EXP-table conflict and no
backwards reading in either window. After the tracker restart the API took about 2¾ minutes
to publish new readings (every channel starts a new run). Separately, Ubuntu's 09:00
`needrestart` upgrade restarted `msxp-api`; it was fully fresh again about 6 minutes later.

Not measured yet: behaviour over many hours, busier rosters, or across stream restarts.

### Phase 2: fewer full scans (2026-11-18)

In production, full scans were about 28 % of captures but most of the remaining Tesseract CPU
(about 2.8 s each against 0.5 s cached). Two causes, both changed:

- **Region misses on still HUDs.** Two streamers' HUDs never moved (spacing within 0.2 px, EXP box
  within 1 px), yet about half their captures rescanned. The region read (sparse whole-crop OCR)
  sometimes missed or misplaced the `HP` label, which also shifts the derived level box. The region
  is now confirmed first with layout-first labels on the crop, the full scan's own method, then
  with the token read. On those streams plus four live sequences: 99/102 region hits against 90,
  0.10 s against 0.14 s CPU per check. Paired replay of 477 frames with the production repair
  logic (strict or grammar-recovered readings): 471 identical to a full scan, 1 recovered, 2 lost
  (a doubled opener and two `S` lookalikes, both rejected, none stored), and no differing value.
  The deployed region read had one differing value on those frames, which the EXP table rejected.
- **Streams without a Classic HUD.** In the missing-HUD backoff, 110 of 117 captures in 25 minutes
  found no HUD label and then ran full-page OCR on both pages (5.2 s wall each on the loaded VPS).
  Within the backoff, a label-less frame now skips that OCR, except once every 120 s
  (`MISSING_HUD_FULL_CHECK_SECONDS`), so every other one-minute recheck is a full check. On 16
  local no-HUD frames: 1.71 → 1.01 CPU-s for a skipped check, same result on all 16. A returning
  HUD that the label probes miss can wait up to about 120 s instead of 60 s.

A frame is also hashed once per capture (`Frame.sha256`), and region scans no longer search
`PATH` for Tesseract while the resident pool serves OCR.

Production reading quality in the 24 hours before: 82 of 41,965 HUD frames (0.20 %) stayed
unusable after grammar repair; the largest group is `%` read as `×`. No grammar change was made.

## Streamlink import preloading (automatic on Linux)

Linux network capture enables this automatically (`MSXP_PRELOAD_STREAMLINK=auto`).
Windows, macOS, file-only configurations and historical replay do not preload by default.
An empty database roster on Linux also preloads, ready for streamers added later.
Startup confirms `Preloaded Streamlink: fresh CLI children via Linux forkserver.`
To disable, set `MSXP_PRELOAD_STREAMLINK=0` or pass `--no-preload-streamlink` to
`multi_alpha.py` / `msxp tracker`; `1` or `--preload-streamlink` explicitly enables it.
Explicit enablement on unsupported systems still fails with an explanation.
Automatic mode falls back to ordinary CLI startup if the preload check fails, so
an unsupported environment does not stop capture; explicit enablement still fails preflight.
On the VPS, settings live in `/etc/msxp/msxp.env`; restart `msxp-tracker` after a change.
The API needs no restart. No packages are added.

The coordinator starts a separate Linux forkserver, imports the CLI/Twitch plugin
once, and requests a fresh playback child for every capture. The running tracker
is never forked. A startup guard refuses a preloader whose imports started extra
threads. The child receives the same command, current environment and working
directory. Its actual stdout/stderr file descriptors feed the existing relay,
so imported CLI globals cannot route video into the journal. Authenticated playback
continues through the existing private token-file launcher.

Streamlink arguments, rendition selection, bounded diagnostics, byte accounting,
FFmpeg command, PNG parser, frame timestamps/freshness, OCR and accounting are
unchanged. File inputs bypass the launcher. The existing scheduler still bounds
concurrent playback. Timeout/shutdown reaps children; PID identity checks also
allow cleanup if the forkserver dies before its playback child. Run headers record
`preloaded_streamlink: true`, including rotations and automatic character switches.
`--check` probes CLI support for a synthetic URL without connecting or writing a database.

Native validation on the VPS's Linux/Python 3.14 uses an automatically removed copy
of the code and synthetic loopback HLS. It verifies exact ordinary/preloaded HLS
bytes, identical decoded PNGs, three simultaneous distinct streams, fresh per-attempt
authentication environments, timeout/decoder cleanup, closed-launcher refusal,
forkserver crash/recovery and the real coordinator preflight. It does not capture
real Twitch video or change production services/configuration/data.

Validation: **3,253 passed, 75 skipped, 1 expected failure** on Windows. Of the skips,
69 are the existing missing-crop/Windows-permission cases; six exercise Linux-only
behavior. The native Linux run (Python 3.14.4, Streamlink 8.6.2) passes **35 tests**,
including those six, followed by the actual coordinator's successful offline preflight.

The later automatic-default change passes a full Windows run of **3,304 tests, with
75 skips and 1 expected failure**, plus a separately added historical-replay regression
test. The skips remain the 69 existing fixture/permission cases and six Linux-only cases.
Local Ubuntu/Python 3.12 validation passes **46 tests**, with two FFmpeg-dependent
checks skipped because that WSL environment has no FFmpeg. Tests cover Linux/network
defaults, Windows/macOS and local-file defaults, an empty database roster, environment
and CLI overrides, automatic fallback, and explicit-enable startup failure. The current
round was not deployed or tested on the VPS; the native VPS checks above describe the
earlier opt-in version.

### Startup benchmark

`tools/benchmark_streamlink_startup.py` compares ordinary CLI startup with a Linux
forkserver that imports Streamlink once, then creates a fresh child for each probe.
Every child runs the same Streamlink CLI entry point. It checks support for a synthetic
Twitch URL with `--can-handle-url-no-redirect`; it makes no Twitch requests, reads no
playback credentials and downloads no video. It measures imports separately from
the production pipe adapter and live network work.

Run from an existing Linux capture environment:

```sh
.venv/bin/python tools/benchmark_streamlink_startup.py --count 5
```

Local Ubuntu/WSL, Python 3.12.3, Streamlink 8.6.2, five paired probes: median startup
CPU **0.2108 → 0.0370 s** (82.4% less), wall **0.5146 → 0.1085 s**. Starting the
preloaded server and its first child took 0.7916 s wall, paid once. The temporary
Linux environment was removed. These are startup measurements on the workstation;
the VPS runs Python 3.14. These are not whole-tracker savings. Native synthetic
capture parity is verified as described above; actual Twitch CPU/cadence with the
flag enabled remains a live-trial follow-up.

## Earlier throughput work

Follows the [VPS deployment](vps-deployment.md) measurements (4 vCPU / 8 GB Ubuntu):
15 offline channels needed **13.43 s** of sequential work per attempt (capture 6.78,
HUD localization 4.58, neural 1.25, visual level 0.83). A requested 180 s cadence was
achieved at ≈202 s. One real Twitch channel needed 9.35 s and ≈9.8 sampled CPU-seconds.
This milestone asks what it takes to run **15 channels at ≈60 s** on that VPS.

Nothing was deployed, committed or pushed. No Twitch capture was started and no
production database was opened. All figures below are **workstation** measurements
(i7-13700K, Windows 11, Tesseract 5, RapidOCR 3.10.0) unless marked VPS.

## Three opt-in changes

All default to today's behaviour: `--workers 1` (the unchanged serial path, run inline
on the coordinator thread), no cache and one neural process per attempt. Without these
flags, `capture_attempt` receives exactly the arguments it did before; a test asserts
that. `deploy/msxp-tracker.service` is unchanged, so production changes only when flags
are added to its `ExecStart`. HUD caching stays opt-in; see
[region cache with layout-first scans](#region-cache-with-layout-first-scans-2026-11).

| Flag (`tools/multi_alpha.py`) | Effect | Accuracy |
|---|---|---|
| `--resident-neural` | One long-lived RapidOCR process (`shadow_rapidocr.py --serve`) replaces one process per attempt. Requests are serialized; a timeout, crash or oversized reply kills it and the next request starts a fresh one. | Identical: 22/22 crops gave the same text, raw scores and level fields as the one-shot worker. |
| `--hud-cache-seconds N` | Per channel, search a small box around the last **unique full-frame** HUD for up to N seconds, then rescan the full frame. Any doubt (0 or ≥2 candidates, different anchor spacing, EXP/level box moved more than 5 % of the spacing, level present/absent changed, frame size changed) rescans the full frame at once. | A **policy change**, see below. Off by default. |
| `--workers N` (1–8) | Up to N channels' attempts run at once, never two for one channel. 5–8 are accepted for experiments but **not yet performance-validated on the VPS**; see below. Due-time selection, deadline skipping, rotation, log writes, the single SQLite writer and status updates stay on the coordinator thread. | No OCR change. |

Two later opt-in flags, `--stagger-capture` (spread first captures; roster additions take
the widest free gap) and `--resident-tesseract` (isolated, reused libtesseract workers in
place of one CLI process per OCR call), are described in
[staggered capture and resident Tesseract](performance-integration.md).

Records from the region search carry `localization.candidates[0].search =
"cached_region"` and `full_frame_age_seconds`, so they can be separated in SQLite.

## Where HUD localization time goes

`adaptive_hud.locate()` runs Tesseract `--psm 11` twice over the whole frame, at
3840×2160 and 5760×3240 for a 1080p stream. Per frame on the workstation:

| Stage | 2× pass | 3× pass |
|---|---:|---:|
| Grayscale + bicubic resize + threshold | 0.03 s | 0.06 s |
| pytesseract temporary PNG write | 0.02–0.04 s | 0.05–0.08 s |
| Tesseract recognition | 0.44–0.90 s | 0.73–1.25 s |

Preprocessing is under 5 % of the cost; Tesseract on 27 megapixels is the rest
(mean full `locate()` **2.33 s** over 78 frames here, 4.6 s on the VPS). Rejected:

- BMP/PBM instead of PNG temporary files: saves ≤0.07 s and changes Tesseract's TSV.
- `-c tessedit_do_invert=0`: 16 % faster but changed tokens in 24 of 26 full-frame scans.
- Dropping the 3× pass: `locate()` documents that both scales are needed for uniqueness;
  not evaluated.

So the only large lever is giving Tesseract fewer pixels.

## Region search accuracy

Corpus: 78 private full frames, ignored and not committed. 55 frames from the three
sample recordings at 120–300 s spacing; the 12 adaptive-OCR challenge frames
(relocated, resized 0.5/0.75/1.25, two panels, hidden HUD, blank, embedded in a larger
stream); 5 sample screenshots; 4 cached-HUD synthetic negatives.

- **Full-frame refactor:** `locate(image)` output is byte-identical to HEAD on 78/78.
- **Same-frame region search** (seeded by that frame's own unique result): 53/61
  accepted, **0.354 s vs 2.395 s** for the full scan. In the 8 others the box finds 0, 2
  or a level-less candidate where the full frame found one, so it falls back. 44/53
  accepted boxes are pixel-identical; the rest differ by ≤4 px, the same jitter the
  full scan shows between consecutive Stream 2 frames.
- **Moved, resized, hidden, blank, two panels:** 23/24 seeded negative pairs fall back to
  the full frame and agree with it.
- **Sequential seeding** (previous recording frame seeds the next, 120–300 s apart):
  41/48 accepted. Neural EXP text and visual level were then read from both crops:
  - 36 frames where the full scan was also unique: 33 identical. 3 differ only in
    availability, never in value: the region crop read `2[3.51%]` where the full crop
    read malformed `2[3.51%1`; one level was read only from the region crop, and one
    only from the full crop.
  - **5 frames change decision from reject to accept.** On four Stream 2 frames the full
    scan finds no HUD although one Classic HUD is clearly visible (e.g. `173[46.51%]`,
    level 6, matching the visible panel). On Stream 3 at 1265 s the full scan reports
    two HUDs that are one panel split by a 10 px EXP-token offset (identical EXP box).
    The region readings look correct, but they **override what the full scan decided**.

**The counterexample from [cached HUD evaluation](cached-hud-evaluation.md) still
holds.** With a HUD added elsewhere in the frame (`synthetic-secondary`), the full scan
reports two HUDs, but the region search accepts the original. Within N seconds of the
last full scan, a competing HUD that appears elsewhere is **not detected**. The
mitigation is only the bound: every N seconds, and on any doubt, the full frame decides
again, and an ambiguous full scan clears the cache. The region keeps reading the HUD at
the validated position and scale. That HUD could only be swapped for another
character's at exactly the same place and scale, and full-frame scanning cannot detect
that swap either (identity is never verified).

The 2026-11 production measurements below found no real second HUD in 24 hours of captures;
see [region cache with layout-first scans](#region-cache-with-layout-first-scans-2026-11).

## Neural worker startup

One-shot `shadow_rapidocr.py` per attempt: **1.03–1.15 s** wall, of which 0.6 s is
import and model load, 0.16–0.20 s a cold first inference, and the rest interpreter
start and hashing 31 MB of models. The resident worker takes **0.057 s** (EXP only) /
**0.070 s** (with experimental level) per request after a ≈1.0 s first request. It holds
≈160 MiB resident ([cached HUD evaluation](cached-hud-evaluation.md)). Visual level OCR
(three to six Tesseract processes on small crops, 0.3 s here / 0.7–0.8 s on the VPS) is
unchanged; a resident Tesseract would need a new dependency.

## Coordinator matrix (workstation, 4 pinned P-cores)

15 local-video lanes (the three sample recordings, distinct start offsets), requested
60 s, 3 attempts each, `--continuous --max-attempts 3`. The process tree was pinned to
4 distinct P-cores. Each run used a new private database; 45/45 attempts were committed
in every run. Status mixes differ because each run seeks to different video times; they
are not an accuracy comparison. Local-video capture includes FFmpeg's real-time `-re`
wait after a seek, so it is not Twitch capture time.

| Run | Mean work | Capture | Localization (cached) | Neural | Level | Achieved / max interval | Skipped | CPU-s / attempt | Peak RSS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| a. baseline (serial) | 7.61 s | 3.54 | 2.60 | 1.14 | 0.48 | **115.2** / 116.7 s | 35 | 5.06 | 201 MiB |
| b. cache 300 s + resident | 4.74 s | 3.09 | 1.17 (0.39, 29/45) | 0.05 | 0.46 | 71.1 / 96.2 s | 11 | 2.41 | 328 MiB |
| c. b + 2 workers | 5.41 s | 3.56 | 1.37 (0.40, 25/45) | 0.05 | 0.45 | **57.6** / 64.0 s | 0 | 2.38 | 459 MiB |
| d. b + 4 workers | 5.51 s | 3.35 | 1.64 (0.42, 21/45) | 0.07 | 0.48 | 58.8 / 62.3 s | 0 | 2.59 | 648 MiB |
| e. resident + 4 workers, no cache | 6.71 s | 3.53 | 2.65 | 0.08 | 0.50 | 59.8 / 61.9 s | 0 | 3.60 | 654 MiB |
| f. resident + 2 workers, no cache | 6.53 s | 3.55 | 2.55 | 0.06 | 0.44 | 60.2 / 62.3 s | 0 | 3.48 | 467 MiB |

The first interval of a run is counted from its start, so mean intervals slightly below
60 s are an artefact of that. With only 3 attempts per lane, the first attempt of every
lane is a full scan, which understates cache reuse; a long run approaches 4 of every 5
attempts with a 300 s refresh. CPU-seconds are 50 ms-sampled for the whole process
tree, so short-lived children are undercounted.

Readings:

- **Serial cannot reach 60 s for 15 channels**, even with both single-attempt
  optimizations (b: 71 s mean, gaps up to 96 s).
- **Two workers are enough here** with or without the cache (c, f). Four workers add
  memory and contention (localization slows from 2.55 to 2.65 s without the cache, and
  cached attempts from 0.40 to 0.42 s) for no cadence gain at this load.
- The cache roughly **halves CPU per attempt with the resident worker** (3.48 → 2.38).
  The resident worker alone saves ≈1.1 s wall and ≈1 CPU-s per attempt.

## Projected VPS capacity

The VPS was ≈1.9× slower per attempt in CPU (9.8 vs 5.06 CPU-s) and ≈1.6× slower in
non-capture work (6.65 vs 4.07 s). Applying those factors and keeping the VPS's measured
2.75 s Twitch capture gives estimates, **not measurements**:

| Configuration | Est. work / attempt | Est. busy time per worker per 60 s, 15 channels | Est. CPU, 15 channels @ 60 s |
|---|---:|---:|---:|
| Today (serial) | 9.4 s (measured) | 140 s, one worker: **fails** | ≈2.5 cores |
| Resident + 2 workers | ≈8.3 s | ≈62 s: **no headroom** | ≈1.7 cores |
| Resident + 3 workers | ≈8.3 s | ≈42 s | ≈1.7 cores |
| Cache 300 s + resident + 2 workers | ≈5.8 s | ≈44 s | ≈1.2 cores |
| Cache 300 s + resident + 3 workers | ≈5.8 s | ≈29 s | ≈1.2 cores |

Headroom matters more than the mean. A single skipped deadline at 60 s makes a 120 s
gap, which is the progress engine's continuity ceiling
([continuous alpha](continuous-alpha.md)). Workers should stay well under ≈70 % busy.

What is required for 15 channels at ≈60 s on the 4 vCPU VPS:

1. **Bounded parallelism is required in every configuration**, because Twitch capture
   alone is 15 × 2.75 s ≈ 41 s of mostly network waiting per minute. Benchmark
   `--workers 2` and `3` first; the cache stays disabled for that benchmark.
2. **`--resident-neural`**: no accuracy change, ≈1 CPU-s saved per attempt.
3. **`--hud-cache-seconds 300`** is a later, separate decision, only if the
   competing-HUD blind window is acceptable.
   It cuts total capture CPU by roughly a third, leaving room for the publisher.
   [VPS readiness](vps-readiness.md) shows the publisher saturating the GIL at 10+
   channels and 100 viewers. Capture adds 0.25 appends per second at 15 × 60 s, half the
   10 × 20 s load measured there.

Memory stays far below 8 GB (≈650 MiB peak with 4 workers here; VPS peaks run higher
than the workstation, single-channel 308 MiB).

## Shutdown, failures and integrity with workers

- Only the coordinator thread writes logs and SQLite, so the single-writer and
  run-rotation transactions are unchanged. Each channel has at most one attempt in
  flight, so attempt indices stay consecutive.
- A failed, timed-out or unavailable source occupies one worker for at most its
  existing timeouts. Other channels keep being scheduled.
- An unexpected exception in a worker is re-raised on the coordinator thread, as in
  the serial path.
- **Ctrl+C / SIGINT:** in-flight attempts are recorded as `operator_interrupted`, as a
  serial interrupt records the attempt it cuts short. Their late results are discarded
  without waiting. That keeps shutdown inside `TimeoutStopSec=60`, which must also
  cover the publisher's 30 s join. Their FFmpeg/Streamlink/Tesseract children end with
  the console Ctrl+C or with systemd's `KillMode=mixed` cleanup after the main process
  exits. The resident neural process is closed on exit.

## Worker counts above 4 (opt-in, not validated)

`--workers` accepts 1–8; the default stays 1. Counts 5–8 use the same scheduler, with
no other change. They are **not yet performance-validated on the VPS**, and nothing
here shows that 6 or 8 are faster, or safe for sustained real Twitch capture.

Reported VPS offline runs (4 vCPU / 8 GB, 15 channels reading one local video, 5
attempts each, `--workers 4`): the mean start-to-start was 59.8 s (max 60.5 s, 0 skips)
at a requested 60 s. It was 49.6 s (max 55.8 s, some skips) at 45 s, and 42.9 s
(max 50.0 s, 34 skips) at 30 s. All 75 attempts in the 30 s run succeeded at ≈1.9
cores mean, so the four worker slots, not the CPU, looked like the limit.

Expected costs at 6–8 workers, unmeasured:

- Up to N concurrent FFmpeg/Streamlink sessions (N Twitch connections at once) and N
  Tesseract processes.
- More memory.
- With `--resident-neural`, longer queues on the one serialized RapidOCR process. A
  request's neural timeout starts only when it reaches the process, so time spent
  waiting behind other workers is not counted.

## VPS benchmark commands

Run as **root** (`sudo -i`), from a **separate benchmark checkout**, never the production
`/opt/msxp/app`. It follows the production ownership model from
`deploy/install-ubuntu.sh`:

- code is root-owned and read-only to the service;
- only `private/` is `msxp:msxp 0750`;
- everything that runs or writes does so as `msxp`, so every database, log and summary
  is `msxp`-owned;
- `/opt/msxp` itself is not writable by `msxp`.

The installed venvs are reused read-only. Every benchmark gets a new database under the
benchmark checkout's `private/bench/`. Nothing here touches `private/vps/tracker.sqlite3`.

The configuration rewrite **refuses any non-`file` source**, so no Twitch connection is
possible. Relative video paths are resolved against `BASE`, the directory the original
offline configuration was written for, and are written out as absolute paths. Each
video must be a regular file readable by `msxp`. Production capture shares the same
4 vCPUs: stop `msxp-tracker` for clean numbers, or record that it was running.

```sh
# --- Once, as root. On Windows, after a commit is approved:
#   git bundle create msxp-perf.bundle feat/capture-performance   (then scp it to /root/)
git clone --branch feat/capture-performance /root/msxp-perf.bundle /opt/msxp/bench  # root:root code
cd /opt/msxp/bench
install -d -o msxp -g msxp -m 0750 private private/bench private/videos
sudo -u msxp ln -s /opt/msxp/app/private/rapidocr private/rapidocr  # Pinned neural venv, read-only reuse.
# The 15-channel offline config behind the 202 s measurement, and its videos if msxp
# cannot already read them where they are:
install -o msxp -g msxp -m 0640 /path/to/offline15.json private/bench/offline15.json
# install -o msxp -g msxp -m 0640 /path/to/*.mp4 private/videos/

# --- Each session, as root, in /opt/msxp/bench.
PY=/opt/msxp/app/.venv/bin/python
SRC=private/bench/offline15.json
BASE=/opt/msxp/app   # Relative "file" paths in SRC were written against this directory.
as_msxp() { sudo -u msxp env HOME=/opt/msxp PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1     PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1 "$@"; }

bench() {  # bench NAME [multi_alpha flags...]: new DB, 60 s cadence, 5 attempts per channel
  name=$1; shift
  as_msxp "$PY" - "$SRC" "$BASE" "$name" <<'EOF' || return 1
import json, os, sys
from pathlib import Path
source, base, name = sys.argv[1:]
config = json.load(open(source, encoding='utf-8-sig'))
config.update(database=f'private/bench/{name}.sqlite3', port=0)
for stream in config['streams']:
    if stream.get('source') != 'file':
        sys.exit(f"{stream.get('channel')}: only local-video sources may be benchmarked")
    path = Path(stream['file'])
    path = (path if path.is_absolute() else Path(base) / path).resolve()
    if not path.is_file() or not os.access(path, os.R_OK):
        sys.exit(f'{path}: missing or not readable by msxp')
    stream.update(file=str(path), interval=60)
with open(f'private/bench/{name}.json', 'x', encoding='utf-8') as handle:  # Never overwrite.
    json.dump(config, handle, indent=1)
EOF
  as_msxp "$PY" tools/multi_alpha.py --config "private/bench/$name.json" --continuous       --max-attempts 5 --exit-after-capture --public-only "$@" 2>&1 | as_msxp tee "private/bench/$name.log"
  run=$(sed -n 's/^Private capture logs: //p' "private/bench/$name.log")
  [ -n "$run" ] || { echo "$name: no run directory; read private/bench/$name.log" >&2; return 1; }
  as_msxp "$PY" tools/summarize_capture_run.py "$run" | as_msxp tee "private/bench/$name.summary.json"
}

# Cache stays off. Serial baseline first, then the resident worker with 2 and 3 workers.
# Repeat the best one with --retention-24h added. Its first prune runs at startup on the new, small DB;
# prune cost on a full-day database is not measured by this benchmark.
bench vps-a-serial
bench vps-b-resident    --resident-neural
bench vps-c-w2-resident --workers 2 --resident-neural
bench vps-d-w3-resident --workers 3 --resident-neural
# Separately, while vps-d runs:  uptime; top -b -n1 | head -20
```

Each run takes about 5–12 minutes: 5 rounds of 15 channels at 60 s, longer when serial.
Compare `mean_actual_interval_seconds`, `max_actual_interval_seconds`, the per-lane
`skipped deadlines=` lines in each `.log`, and the final `Resources:` line (sampled CPU,
peak RSS). Choose the smallest worker count with zero skipped deadlines and a maximum
interval well under 120 s. A rejected configuration writes nothing; fix it and rerun
the same NAME.
Afterwards, `rm -r /opt/msxp/bench` removes everything the benchmark created.

To adopt a result later, append the chosen flags to `ExecStart` in
`deploy/msxp-tracker.service` and change the channels' `interval` in
`private/vps/config.json`. Then use the normal controlled restart.

## Integration with 24-hour retention

Main at `ef53811` (retention merged, including `8ea4611`) was merged into this branch.
Git auto-merged everything except six hunks in `tools/multi_alpha.py`; nothing in the
later retention commits touches the coordinator. The resolution keeps both features:

- `schedule(..., maintain=None, workers=1)`, with `if maintain:maintain()` first in
  every pass of the scheduler loop. That is before the first dispatch and again after
  each completion or due-time wake.
- Both argument checks (`--workers`/`--hud-cache-seconds` and
  `--retention-24h requires continuous capture`), retention's `own(directory, database)`
  and `OperatorLog`, the N-worker monitor scope and message, and `maintain=maintain`
  together with `workers=args.workers` and the per-lane options.

Invariants, each covered by a test in `tests/test_capture_performance.py`:

- **Retention maintenance runs only on the coordinator thread.** `prune()` works inside
  the coordinator's SQLite connection and transaction. It temporarily rewrites
  `streamers.selected_character_id` there. Workers never touch the store.
- **Maintenance may overlap in-flight attempts.** Those runs remain in
  `httpd.active_run_ids`, which `prune(active_runs=...)` protects, and their logs are in
  `active_logs`. Only the coordinator rotates `lane['args'].output`. A forced mid-run
  prune with one attempt in flight leaves every attempt committed and every run
  finalized, and a restart on the same database works.
- **Ctrl+C during a prune** rolls back that transaction. In-flight attempts are recorded
  as `operator_interrupted` without waiting for them.

A long prune delays result collection and dispatch, not the in-flight work.
`coordinator_attempt_seconds` is measured in the worker. Scheduler delay and skipped
deadlines can grow for channels that fall due during a prune. Benchmark once with
`--retention-24h` on a realistically sized database copy.
Retention's `guard()` in `Diagnostics.append` rejects expired timestamps. Workers emit
seconds after capture, so it should not trigger; if it did, the lane would stop with
`persistence_failed`, as in the serial path.

`deploy/msxp-tracker.service` keeps main's `--retention-24h` and adds **no** performance
flags.

## Not done

- No real Twitch measurement of these changes. The only VPS figures are the
  offline 4-worker runs above; 5–8 workers are unmeasured.
- The region search was evaluated on 78 frames from three recordings, not on live
  stream cuts, overlays or long sequences at 60 s spacing.
- Twitch access-token and playlist request rates at 15 channels per minute are untested.

## 1440p HEVC playback, read at 1080p (2026-11-28)

Twitch lists a 1440p HEVC rendition only to a request that both advertises H.265 and
sends a playback token ([Turbo playback](twitch-turbo.md)). Streamlink advertises H.264
only by default, so `best` was 1080p H.264 even with the token; an earlier conclusion that
a channel offered no 1440p was wrong.

**Opt-in per streamer, off by default.** With the `capture_1440p` setting on, that
streamer's capture passes `--twitch-supported-codecs h264,h265` and FFmpeg area-scales
pictures taller than 1080 down to 1080. With it off, both commands are unchanged. The
setting lives in the roster's existing settings JSON, so there is no schema migration and a
row without it reads as off. Turn it on with `msxp streamer 1440p LOGIN` (`--off` to
revert), the admin page checkbox, or `"capture_1440p": true` in a JSON config. A database
roster applies the change without a restart. A 1080p picture is byte-identical with and
without the filter. Of nine live tracked channels checked, two offered a different
rendition when asked (Streamer_A and Streamer_B).

**Where the garbled HUD text came from.** In paired recordings with identical source
timestamps, Streamer_A's 1080p H.264 keyframes were sometimes doubled and smeared, then
sharpened over the next 4-20 frames; the 1440p HEVC frames of the same instants were clean.
Over 5,520 game frames there were 5 such episodes (1.1% of frames, 5 of 46 keyframes), all
starting on a keyframe. A capture opens a new connection and reads its first picture, which
is that keyframe. Streamer_B showed no such spikes.

**Why not read 1440p natively.** While Streamer_A played a clip of their own earlier
stream in a browser, the small HUD inside the video player became readable at native size:
10 old values passed public eligibility. Scaled to 1080p, that HUD was not found. This does
not protect against a clip shown large enough to be read at 1080p, which was already possible.

Real capture, identity and public policy over one frame per second of the paired recordings
(the keyframe rows are what production reads):

| Paired replay | 1080p H.264 public | 1440p at 1080p public | Different values |
| --- | ---: | ---: | ---: |
| Streamer_A, game visible, keyframes | 41 / 46 | 46 / 46 | 0 |
| Streamer_A, game visible, all | 86 / 92 | 92 / 92 | 0 |
| Streamer_B, keyframes | 48 / 59 | 56 / 59 | 0 |
| Streamer_B, all | 98 / 118 | 111 / 118 | 0 |

Streamer_A's exact names went from 87 (plus 2 other spellings) to 92 of 92. Streamer_B lost
4 frames that 1080p H.264 read and gained 17, all HUD-not-found differences. Area scaling
beat bicubic and lanczos on Streamer_B (111, 100, 101) and tied on Streamer_A.

Thirty interleaved fresh connections per channel agreed: public readings 21 to 21 for
Streamer_A (the other nine had the HUD covered) and 21 to 27 for Streamer_B. Median analysis
time stayed at 2.6-2.8 s, and time to first picture rose by under 0.1 s.

**Cost.** Decoding to the first picture on a Windows development PC, 25 runs on identical
bytes, went from 27-30 ms of CPU to 64-70 ms, and peak decoder memory from 43 MB to about
67 MB. Advertised bitrate rose from 8.0 to about 9.7 Mbps; two-minute recordings were 17%
and 18% larger. Unmeasured: network bytes per production capture, offline channels, and longer or
busier periods. Reading a later frame of a 1080p segment would avoid some bad
keyframes (Streamer_A 45 / 46 one second in, Streamer_B 50 / 59) but is not implemented.

### Live result on the VPS (2026-11-28)

Enabled for Streamer_A and Streamer_B, then turned off for Streamer_B about 17 minutes later.
Streamer_B's EXP confidence was lower on the live 1440p path, and recovered when switched back.
This did not match the paired recording above, so a recorded replay alone is not enough to opt a
channel in; check its live scores.

| Streamer_B EXP score | Reads | Median | Below 0.90 | Below 0.85 |
| --- | ---: | ---: | ---: | ---: |
| 1080p, three hours before | 531 | 0.987 | 0.8% | 0 |
| 1080p, new code, setting off | 53 | 0.979 | 3.8% | 1 |
| 1440p on | 51 | 0.955 | 17.6% | 1 |
| 1080p again | 20 | 0.980 | 5.0% | 0 |

These are short windows on one channel. Streamer_A's screen was covered during this first check.

Streamer_A, checked on 2026-11-29 after about 20 hours on 1440p, compared with five hours of 1080p
the day before:

| Streamer_A | 1080p | 1440p |
| --- | ---: | ---: |
| Captures | 976 | 1,041 |
| EXP score median | 0.950 | 0.978 |
| Below 0.90 | 9.9% | 0% |
| Below 0.85 | 1.3% | 0 |
| Malformed captures | 100 | 0 |
| Impossible percentages (an extra leading digit) | 24 | 0 |

**The live gain is confirmed.** Every hour on 1440p had no reads below 0.90, and the percentage only
went forward apart from character switches. No-HUD captures rose from 117 to 187, mostly while a
browser covered the game.

CPU: the tracker averaged 127% of a core over the 22 hours after the deploy (151% in a 60 s sample)
and the API 67%, with about half of the 4 cores idle. The 180% read on the first day was a single
busy sample.
