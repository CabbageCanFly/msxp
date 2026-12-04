# Rolling EXP history

The [schema-8 retention feature](24h-retention.md) adds persistent causal checkpoints
and expires old raw evidence. Its policy supersedes the original no-deletion
implementation notes below; public window/endpoint calculations remain unchanged.

The player page now has **EXP tracked · Last 24h** and a **30 min** bar view
covering a rolling 24 hours. The existing 1-minute/30-minute-axis and
5-minute/2-hour-axis views, Level % chart, recent pace and strict ranking rules
remain separate. This is captured EXP history, not exact EXP earned today.

**Which view a profile opens on** (2026-12-03). The minute views end now, so they are empty for any
streamer who stopped reading more than an hour ago. A profile therefore opens on 1 min bars over the
last hour when its latest reading is at most 10 minutes old, and otherwise on 30 min bars over 24 hours.
When only the percentage is read, EXP moves in 0.01% steps, and what matters is how many a minute holds,
not the level or the missing EXP number. The page takes the median filled 1 min bar of the last hour (or the
cards' recent pace while fewer than 5 bars are filled) in steps: at 5 or more the profile opens on 1 min bars like
anyone else; below that 1 min bars are a picket fence of one-step and empty bars, and it opens on 5 min bars
(4-9 steps at Lv. 91-92), or on the 24 h view once 8 of its 48 half-hour bars hold EXP (4 hours; streams lasted a
median 4.3 h). Measured on production (2026-12-03, every live %-only streamer): Lv. 91-92 held 1-2 steps a minute (a
step is 2.5-5.3K EXP), Lv. 69-85 held 9-21 (a step is 196-459 EXP), so Lv. 79 keeps its 1 min bars. An unknown
requirement keeps them too. Every profile opens on bars: the small view beside the chart (below) shows Pace. For a
while Lv. 90+ profiles opened on Pace instead; with Pace always in view, bars came back as the one default.
On 2026-12-03 that was 7 bars for one Lv. 92 streamer and 14 and 34 for two Lv. 91 ones. (The history's `coverage_seconds`
is not that count: it read 24-29 h for all three; what it measures was not investigated.)
It is decided once, when the page's data first arrives; a pressed interval wins, and the overlay builder
below follows the choice (1 min / 60 min is also the overlay's own default, so its URL needs no
parameters). Measured on production, people only (OBS overlays, 68% of requests, excluded by user
agent): over 24 hours, 46% of profile views were of a streamer being read, 3% within an hour after, 13%
one to 24 hours after, and 38% later than that, when both views are empty. Streams lasted a median 4.3 h
(quartiles 1.8-7.5 h, 94 complete streams over 40 h), so most live viewers see a full hour. Streamers
played a median 11 of the last 30 days. The local page already opens on 1 min / 60 min: it tracks the
viewer's own play. Not done: showing a long-offline streamer's last session instead of an empty chart.

**Pace** (a fourth chart mode, 2026-12-03) draws EXP per hour averaged over the minutes before each point
(**Average** 5, 10, 15, 30 or 60 min; 10 by default) across the **Last** 5, 10, 15 or 30 min, 1 h or 2 h (2 h by
default) of the profile's 125 minutes of readings; ranges up to 15 min get a point per 20 s reading, longer ones a
point a minute. The chart's pills and the overlay builder's are one choice, as the bar pills are. Its last hour uses
the same intervals as the EXP bars and the cards (`chart_intervals`), so a level-up or an unread frame between two
readings is bridged as the cards bridge it (the joined readings alone read 20% under the cards for a Lv. 11-13
character levelling every few minutes); before that hour it uses the profile's readings. A missed capture loses no
EXP: the EXP gained across it counts evenly over the gap; time off stream counts as none. So the line never breaks:
it dips gradually instead (gaps were tried first and read as broken). A new stream's line starts at its first
reading and grows in over the first average, as the cards' 10/15/60 min paces do. Measured on a live Lv. 13 stream 13
minutes in: the line's latest point was within 3% of the 5, 10, 15 and 60 min cards (the line ends on the last whole
minute, the cards at the latest reading).

A point's average needs the minutes before it, and the readings go back 125 minutes, so a point whose average would
reach past them is not drawn (it would miss EXP and sag: 70K at the left edge of a 2 h, 15 min view of a steady 281K
stream, 2026-12-04); the axis starts at the first point drawn. 2 h therefore shows 1 h 48 min to 1 h 58 min of line
with a 5-15 min average, and is disabled for 30 and 60 min averages (a chosen 2 h becomes 1 h, also in an overlay
URL). If the stream began inside the 125 minutes, the time before it is real zero and the line grows in from it.
Sending 3 hours of intervals instead was measured and set aside: about 5 KB more compressed per resend (every ~22 s)
to every profile and overlay, about 5% more data. Points already drawn never change as time passes (0 EXP/h over 30
shared minutes, 2026-12-04). With only the
% read, 10 minutes hold about 9 of the 0.01% steps at Lv. 92, so the line shows the pace the 1 min bars could not.
For a live profile whose minute bars hold under 5 steps (see above), the overlay builder still opens on
**General**, like every profile, with **Graph: Pace** preselected should the **EXP chart** layout be picked
(`?layout=chart&plot=pace`; the Pace options stay out of other layouts' URLs, which don't read them): the Pace line
with the same choices (`pacewindow=5|10|15|30|60`, `pacerange=5|10|15|30|60|120`), the bars' axis, a smooth
line with a fading fill, and the latest pace at the top right. It redraws only when a reading, a choice or the size
changes (the overlay renders every second), and its latest-point dot pulses twice per new reading, then stays still.
Pace in the General card's 20 px strip was tried and dropped: a 220-290K pace from 0 moved about 5 px and read
as flat. A 3 hour range would need the server to send 3 hours of readings; its cost is not measured.

**The small view** at the end of the pill row (2026-12-03) shows the other chart: Pace beside the bars, the last
hour's 5 min bars beside Pace. A click on it swaps the two; its fold button turns it into a chip (remembered per
browser), and on phones it is always a chip on the note line. Its Pace line spans the readings it has: whole minutes up
to 5, then 5 minute steps (`Pace · last 35 min`, `1h 5m`), at most 2 h (1 h with a 30 or 60 min average), so a new
stream's line fills the box instead of hugging the right edge of 2 hours. Fixed 5/10/15/30/60/120 spans were tried
first: a 32 minute stream drew in the right half of a 1 h box. Since 2026-12-04 the span is the one the profile's Pace
chart draws (after a break too, not from the day's first reading), a line as long as the 2 h of readings allow counts as
the full 2 h, and the OBS overlay's Pace graph and its heading follow the same span. Expanded on a wide screen the small
view floats over the chart's top right instead of making the pill row 64 px tall (it stays in the row when the pills
would reach under it), and fades while the pointer is on the chart near it. Its bar view (`EXP · last hour`) hides when
the hour holds no EXP, and a Pace chart with nothing to draw says `No EXP in the last 2 hours` with a link to History.
After an opted-in character reset (see manual-exp-admin.md) the cards, bars and both Pace views count only from it.

## What contributes

`GET /api/players/CHANNEL/history` returns 48 compact buckets and a total for the
explicitly selected character, including that character's earlier sessions.
An individual interval must pass the existing source, freshness, assignment,
level, chronology, adjacency, crop and numerical-quarantine gates. Both endpoints
must lie within the rolling window. Whole intervals straddling its lower boundary
are excluded rather than guessing how much was earned inside it.

The shared `product.interval_gain()` preserves the existing bar interpretation:
consistent strict EXP endpoints use their integer difference; otherwise supported
same-level percentage endpoints use exact rational conversion with the community
requirement. Strict and recovered evidence still pass the same existing safeguards.
Missing/disputed requirements cannot supply an EXP amount. Two-decimal percentage
precision and OCR uncertainty remain; a displayed zero does not prove zero actual
gain. Requirement versions and interval-basis counts are retained in the API.

There is no interval across a manual restart, character/session/source change,
failed or missing capture, stale-at-capture frame, quarantine, loss or level-up.
Confirmed losses start a new baseline; they are neither earned EXP nor subtracted
from this sum of eligible positive/zero intervals. Only the existing validated
coordinator-owned scheduled rotation can link run 60 to next-run 1. Separate
eligible pieces may be summed without connecting them or assigning gains to holes.

The rolling axis uses aware UTC timestamps and always spans 86,400 seconds,
including daylight-saving changes. Stopping capture does not stop the clock:
old intervals age out. Calendar-day totals and session averages remain absent.
The short charts retain their existing saved-capture axes and 640-attempt limit.

Orange bars show eligible gains; faded bars have partial captured coverage;
baseline dashes mean unknown. An orange zero requires a real comparable zero
interval. Within each eligible interval only, a boundary-straddling gain is
distributed by elapsed overlap for visualization. That allocation is not observed
gain timing, trusted accounting or input to pace/ranking. The total sums whole
eligible intervals, independently of their visual allocation. Tooltips retain
coverage, date/time and approximation details; the summary stays compact.

## Bounded implementation

No schema migration, materialized totals or historical payload edits. The existing
`diagnostic_time(session_id, attempted_at, id)` index selects relevant runs.
Each run is decoded through the existing sanitized snapshot decoder, at most 60
attempts at a time. Level confirmation and percentage quarantine retain their
causal state across batches; a page boundary cannot reset a pending decrease.
Manual/unlinked runs reset that state. Clean rotation chains replay from their
actual beginning, including earlier context, so an unresolved anomaly before the
window cannot become an accepted baseline just because it aged out of a page.

Limits: 1,024 contextual runs, 65,536 contextual attempts and 128MiB raw attempt
payloads. Exceeding a limit returns `history_limit`, unknown buckets and no total,
rather than a partial figure or zero. Very long continuous chains can eventually
reach these limits; a separately designed persisted causal checkpoint would be
needed to avoid that. There is no silent retention/deletion.

### Run-size / pagination audit

The 60-row snapshot does **not** truncate any run created by supported ingestion.
Schema 3 creates
`CHECK(attempt_index BETWEEN 1 AND 60)` plus `UNIQUE(run_id, attempt_index)`;
schema 4 retains both constraints. `Diagnostics._append()` additionally requires
integer indices inside 1..60 and contiguous attempt order, enforcing at most 60
rows through supported ingestion. The coordinator
rotates to a new run instead of extending this domain.

Regression tests attempt indices 61, 100 and 150 through both the API and direct
SQL, and duplicate an existing SQL index. Every insertion is rejected, original
rows remain unchanged, and the sanitized snapshot returns all 60 event IDs in
chronological order. Legal 61/100/150-attempt histories across scheduled rotations
are also compared with full causal replay, including a pending decrease at run
60 followed by loss confirmation at next-run 1, and a large unresolved anomaly
across that boundary. Totals, interval counts, coverage and bucket sums agree.
The existing >640-attempt, restart/identity and work-limit tests remain in place.

The SQLite table is not `STRICT`: direct SQL can store fractional indices that
satisfy the range CHECK and uniqueness. A synthetic 61-row run using this loophole
reproduced a `ready` result from only its last 60 rows. The reader now checks its
existing full-run count before decoding and returns `history_limit`, unknown
buckets and no total for **any** oversized run. Tests cover 61, 100 and 150 rows
of this unsupported SQL data. No original database was modified; both saved
databases pass `integrity_check` and have maximum run lengths 55 and 60.

No pagination code or schema change is justified for supported runs. The only
runtime change is this fail-closed count guard and its comment. If a future
migration permits more than 60 attempts per run,
it must introduce bounded chronological pagination before changing that constraint;
these regression tests intentionally fail if the invariant is weakened.

The final private audit is `private/rolling-history/pagination-audit-final/audit.json`.
All three actual summaries exactly equal the original audit: single-stream
Streamer_A 57,442.9428 EXP / 97 intervals; multi-stream Streamer_A 156,762.4334 / 210;
CharB 25,265 / 103. All six original input hashes match. Query times were
37–44ms, 65–67ms and 38–39ms respectively. The unchanged synthetic 6,000-attempt
workload took 2.02–2.06s, 1.82MiB incremental traced Python peak, ~49MiB process
RSS and a 13,564-byte response. Differences from earlier timing are ordinary
workstation measurement variation, not a changed algorithm.
Final Chrome evidence is under `private/rolling-history/pagination-browser-final/`:
saved SQLite polling, 24h expiry, desktop/mobile charts and the overlay pass.
Follow-up changes are confined to the count guard/comment in `rolling_history.py`,
12 synthetic regression cases in `tests/test_rolling_history.py`, and this audit
section. No frozen inputs, schema, recognition code or UI behavior changed.
Follow-up validation: **1,311 Python tests passed, zero skipped**; **65 Node
tests passed**; **38 focused history tests passed**; `git diff --check` passed.

```powershell
.\.venv\Scripts\python -m pytest tests/test_rolling_history.py -q
.\.venv\Scripts\python private/rolling-history/audit.py private/rolling-history/pagination-audit-new
node tools/product.browser.mjs http://127.0.0.1:8781 private/rolling-history/pagination-browser-new --verify-rolling streamer_a
```

The read-only endpoint is opt-in with the existing product server. It returns no
raw OCR, frame hashes, local paths, playback URLs or credentials. An eight-entry
compact server cache expires after 30s and invalidates on new committed attempts
or selected-character changes. Aggregations are serialized; normal player/overlay
polling does not wait on this history lock. The player makes one separate history
request at a time, on new observations or every 30s. Cached request failures keep
their dated value visibly saved. A standalone history query does not start capture.

## Actual saved evidence

No new OCR inference or Twitch connection was used. Results below are read-time
availability/derived sums on familiar saved evidence, not independently verified
earned EXP or new OCR accuracy scores. Clocks in browser replay are explicitly
as-of original source timestamps; observations are never retimed.

| Streamer_A capture | Attempts | Eligible percentage observations | Gain intervals | Tracked EXP | Captured interval time |
|---|---:|---:|---:|---:|---:|
| 03:01 run, completed | 40 | 36 | 31 | ~26,428 | 464.893s |
| 03:20 run, interrupted | 10 | 9 | 7 | ~6,273 | 105.038s |
| Both new runs | 50 | 45 | 38 | ~32,701 | 569.931s |

Five unavailable percentages remain unavailable; no grammar/model rules changed.
The 585.127-second receipt-time gap between these runs contributes **no** EXP or
coverage. Interruption preserves eligible historical intervals already captured.

At 03:23:15 UTC, the existing single-stream database contains 193 attempts over
eight runs for the selected character. Its 24h projection is **~57,443 EXP** from
97 intervals / 982.769 captured seconds: 92 percentage-derived intervals and five
direct EXP intervals. The rest of the day remains unknown. Existing multi-stream
history separately gives Streamer_A ~156,762 EXP / 210 intervals and CharB 25,265
EXP / 103 intervals. Streamer_A's two validated scheduled-rotation edges account for
two additional intervals, not manually restarted-run gaps. The earlier 65→66
transition supplies no cross-level gain. No databases were silently merged.

Private detailed audit: `private/rolling-history/audit-01/audit.json`.
Both source databases and the four new capture/operator logs retained their
SHA256 hashes. Original observations, models, annotations and requirements are
unchanged; no trusted observations were written.

## Performance and checks

On this workstation, three uncached projections took 40–43ms for the 193-attempt
single-stream history, 41–43ms for multi-stream CharB and 71–76ms for multi-stream
Streamer_A. A separate synthetic 6,000-attempt / 100-rotation-run SQLite history
returned 5,760 eligible intervals covering 24h in 2.16–2.46s; mean process CPU
was ~1.96s/query. Incremental traced Python peak allocation was 1.82MiB; whole
process RSS after projection ~48.8MiB. Database size 3.52MiB; response 13.2KiB.
The actual query plan uses the existing time/session indexes. Synthetic payloads
are smaller than many live OCR payloads; these are projection measurements, not
capture benchmarks, concurrent 25-player capacity or low-end VPS guarantees.

SQLite-backed Chrome checks passed for the saved new Streamer_A runs: loading all
48 buckets, polling the second committed run into the total and chart without
navigation, retaining missing buckets, and expiring history after two days to
unknown rather than zero. The separate existing two-stream/clean-rotation browser
regression passed all four comparison windows, bucket controls, stale states and
the unchanged transparent 500×160 overlay. No console errors, external browser
requests or horizontal overflow were observed.

Reviewed screenshots, all private:

- `private/rolling-history/browser-final/rolling-24h-desktop.png`
- `private/rolling-history/browser-final/rolling-24h-mobile.png`
- `private/rolling-history/browser-final/rolling-expired.png`
- `private/rolling-history/browser-final/rolling-overlay.png`
- `private/rolling-history/browser-windows/` for the two-stream regression.

Tests cover >640 attempts, streaming/full causal decision parity, scheduled
rotations, manual restarts, same-character archived sessions, character isolation,
missing/stale/multiple-HUD frames, source changes, losses/anomalies/level changes,
unsupported requirements, large and zero gains, exact bucket conservation, UTC/DST,
rolling edges, limits, cache invalidation, polling and legacy schema-3 read access.
Final validation: **1,299 Python tests passed, zero skipped**; **65 Node tests
passed**; the final focused history suite passed 26 tests. `git diff --check`
passed. An earlier restricted run skipped the localhost socket test and could not
launch Chrome; the final full suite and Chrome checks ran with localhost access.
Character changes also suppress any previously cached different-character total
while its replacement request is pending.

Changed files: `src/exp_tracker/rolling_history.py`, `diagnostic_evidence.py`,
`diagnostic_percentage.py`, `diagnostics.py`, `product.py`, `server.py`;
`src/exp_tracker/web/player.html`, `product.js`;
`tests/test_rolling_history.py`, `test_diagnostic_history.py`;
`tools/product.test.mjs`, `product.browser.mjs`, `product_updates_fixture.py`;
`README.md`, `docs/product-experience-principles.md`,
`docs/gaming-companion-statistics.md` and this guide. The audit script, results,
source hashes, replay databases and screenshots remain ignored under
`private/rolling-history/`.

## Try it

```powershell
# Read existing actual data; this does not initiate capture.
.\.venv\Scripts\python -m exp_tracker.server --db private/local-alpha/live/streamer_a.sqlite3 --diagnostic-dashboard --port 8766
Start-Process 'http://127.0.0.1:8766/stream/streamer_a'
# Select 30 min under EXP history for the rolling 24-hour axis.

# Non-overwriting private replay, original timestamps and explicit as-of clock.
node tools/product.browser.mjs http://127.0.0.1:8781 private/rolling-history/review-new --verify-rolling streamer_a
node tools/product.browser.mjs http://127.0.0.1:8782 private/rolling-history/windows-new --verify-windows streamer_a
.\.venv\Scripts\python private/rolling-history/audit.py private/rolling-history/audit-new
.\.venv\Scripts\python -m pytest -q -rs
node --test tools/*.test.mjs
```

The private audit script requires the saved local datasets and writes a new
synthetic benchmark database only. When original capture timestamps leave the
real current 24h window, the ordinary server correctly shows no tracked amount;
use the explicit as-of browser replay to inspect these historical examples.
Archived raw history remains available through Advanced. Exact all-day earnings,
unobserved gameplay, level-up boundary EXP, session average and trusted totals
cannot be inferred from this diagnostic history.
