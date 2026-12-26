# Merged HP/MP labels in small HUDs

A low-resolution HUD could be visible and readable while localization returned
`missing_hud`. Tesseract sometimes merged the HP/MP label and its value, reading
the opening bracket as `I` or `R`. The label recognizer accepted `MP123/456`, but
rejected tokens such as `MPi123/456]`.

`adaptive_hud.label()` now recognizes this bounded HP/MP token form. After the
bracket lookalike, a nonempty suffix must contain a digit or end in a closing
bracket. Ordinary words without those markers remain rejected. This only
identifies a label: the raw token and its numbers are not rewritten. EXP and LV
label rules, full-frame scanning, both existing OCR scales, layout geometry,
competing-HUD rejection and numerical/identity safeguards remain in force. The
stricter bare-label fallback for a missing LV does not accept merged HP/MP words.
There are no additional OCR requests, streamer-specific coordinates or expected
EXP values in the reader.

## Offline check

Extracted original 1280x720 frames from a public archive covering the reported
failures, rather than reducing desktop screenshots. Numbers were visually
checked using enlarged original HUD pixels; labels are provisional, one reviewer.

| Same frames, before/after | Before | After |
| --- | --- | --- |
| Initial ten frames, used to diagnose the label problem | 8/10 | 10/10 |
| Eight additional later frames, checked after the change | 5/8 | 8/8 |
| Total correct recovered EXP/percentage readings | 13/18 | 18/18 |

The fixed readings also passed the existing autonomous level guard, persistence
and public player projection in a fresh disposable SQLite database. This uses
the existing grammar recovery; it does not claim all raw strings are strict OCR
pairs. Synthetic regressions cover the new token form, bounded negatives,
unchanged crop geometry, missing-LV rejection and competing HUDs. An additional
non-game frame remained rejected as a missing HUD. Four other live frames located
their HUD before and after the change; one still misread the final EXP digit.
That independent digit-recognition failure is not fixed by a label-only change.

These are frames from one stream, not a general 720p accuracy benchmark. Desktop
Tesseract 5.4.0 and the existing RapidOCR 3.10.0/ONNX Runtime 1.31.0 were used.
The change was not deployed to the VPS. Individual digit misreads, compressed or
hidden fields and processing-age timeouts can still withhold readings.

Frames, raw diagnostic outputs, enlarged review and the disposable replay stay
in ignored `private/`; they are not committed.

## Operator log follow-up

The original journal summary only displayed strict raw OCR candidates and aged
the latest strict candidate. This could report unavailable EXP and a long stale
age while the public player had a fresh grammar-recovered reading. Held evidence
was also hidden, so a level or identity hold could incorrectly look like OCR had
not run at all.

Capture reporting now uses the existing eligible-reading projection for recovered
values and freshness, labels recovered values explicitly, and shows original HUD
and level diagnostics with `HELD` and the hold reason when appropriate. Startup's
saved-history age uses the same display projection. Stored raw OCR, numerical
checks, holds, capture behavior and public tracking calculations are unchanged.
Logging itself never repairs letters. Future, out-of-order and rejected readings
do not refresh the logged reading age. The grammar recovery below can supply a
numeric interpretation before the normal display and progress checks run.

## Single numeric glyph recovery

`bounded_exp_v10` can interpret one uppercase `S` → `5`, `O` → `0` or `B` → `8`
inside either numeric field of a complete EXP/percentage pair, or a complete
percentage-only field. The limit is one glyph across the whole reading. Existing
bounded punctuation recovery may accompany it. The corrected text must satisfy
the existing whole-field grammar, including percentage range, decimal precision,
EXP grouping and a literal `%`. No missing digit or decimal position is guessed.
Multiple letter repairs, unknown letters, extra words and reviewed clipped
sources abstain. Malformed EXP grouping cannot supply a full EXP pair; an
independently bounded percentage may remain available.

This revision replaces the initial requirement for numerical EXP plus two prior
supported full readings. `[6S.30%]` can now propose `65.30%` without either. The
EXP table may convert that percentage to estimated EXP, but cannot independently
verify it when numerical EXP is absent. When both fields are available, existing
level/EXP arithmetic vetoes remain in force. Existing character assignment,
freshness, duplicate/crop, level confirmation and numerical-continuity policies
still decide whether a proposal can update a display or contribute progress.
A level conflict may leave a percentage visible without a usable level or gain.

One exception requires positive arithmetic confirmation: when the captured text
starts with `S` or `B` as the first EXP digit, the repaired EXP must match the
displayed percentage at an independently read or supported level. Missing or
unsupported levels and mismatches hide the numerical EXP, including on a first
capture without history. These repairs cannot infer a level to verify themselves.
The independently readable percentage remains eligible under normal rules.
Labels or other text before the initial letter do not establish a complete EXP field.

Eligible values use the existing `grammar_recovered` label and journal output.
Raw OCR, saved strict candidates and trusted accounting remain unchanged. No
additional OCR pass, dependency or separate display/graph recovery path is needed.

For Streamer_G's saved level-39 captures, `174.13216S.30%1` proposes
`174,132[65.30%]`, and `175,30516S.74%1` proposes `175,305[65.74%]`. Both rounded
percentages agree with the current 266,682-EXP requirement. Replaying 45 saved VPS
attempts in a fresh local database adds those two public graph readings, loses no
previously readable graph points and leaves trusted observations empty. Synthetic
tests cover all three letters in both fields, percentage-only recovery without
prior history, malformed grouping, multiple repairs, arithmetic contradictions,
normal endpoint exclusions, API restart, chart presentation, logs and unchanged
SQLite payloads. This is not an empirical false-positive rate: a letter can still
be misinterpreted, and percentage-only text has no independent arithmetic check.

## Small EXP after a level-up

On this stream the opener is always read as `1`. Grouped EXP proves that `1` is the
opener (`266.109199.79%1` → `266,109[99.79%]`), but right after a level-up the EXP has
no comma: `19210.07%]` reads as `192[0.07%]` or as `192` + `10.07%` behind a lost opener.
`bounded_exp_v11` proposes the first only for an EXP of at most three digits and tags it
`ungrouped_exp_opener`; two possible openers (`11110.07%]`) still abstain. `)` is now
accepted as the closing bracket after a literal `%`, as the strict parser already does.

The text cannot choose between the readings; the EXP table can. `project()` keeps the
pair only if it is consistent with a level read independently of it: the selected
reader level or a supported anchor, as for leading `S`/`B` repairs. Otherwise the frame
abstains exactly as before (`exp_opener_unverified`, no reading, no percentage, not an
arithmetic contradiction), and the pair cannot vouch for a neural-only level in the
level guard. Level 40 needs 294,216 EXP, so 192 EXP rounds to 0.07%; 10.07% would be
about 29,600 EXP.

Replaying the 102 stored VPS attempts (05:40–06:46 UTC on 2026-10-24) in a fresh local
database: 15 frames gain `192[0.07%]` at level 40, from the 06:34:53 level confirmation
on; no other reading changes, and the level-up interval adds exactly 765 EXP. Before,
the page showed the confirmed Lv. 40 beside the last Lv. 39 reading, 99.79%.

While a newer confirmed level has no reading yet, the page shows that level's start
(0 EXP, 0.00%, with a hover note) instead of the old level's percentage. This is display
only: the API still returns the last real reading, and gains and rates use it. The level
sort uses the shown value, so the character ranks at the start of the new level.

Untested: other streams and levels, and the VPS (this change is not deployed). The
13-minute wait for level confirmation is unchanged.

## Overlay over the end of the EXP field (2026-11-27)

Streamer_D's stream overlay covers the closing `%]`, sometimes half of the `%`, which
the reader then sees as a digit: `165,289[50.982` (410 of 454 attempts in 24 h) or
`150,749[46.49` (11). The EXP number and both percentage decimals stay visible.
`bounded_exp_v13` proposes `165,289[50.98%]` only for a grouped (or short) EXP, an actual
`[`, exactly two decimals and at most one trailing digit, tagged `covered_percent_symbol`.
No digit is added; a missing decimal (`[50.9`) or a longer tail still rejects.

The text cannot prove the trailing digit is the `%`, so the pair takes the same gate as
the ungrouped opener: `project()` keeps it only if it is consistent with a level read
independently of it (badge reader or supported anchor), else `exp_opener_unverified`.
At level 41 (324,2xx EXP to the next level), 0.01% is about 32 EXP: a one-step
percentage or a 40-EXP misread is rejected; a misread in the last EXP digit is not,
as for strict pairs.

Replay of the last 24 hours of every stream through the VPS's own history pipeline:
only Streamer_D changes, public points 12 → 435 of 454. A real EXP drop (51% → 46.49%)
was confirmed by two consistent frames. The 18 still-held frames had no badge level
(the cached HUD layout kept a full scan that missed the `LV.` text) or no EXP text.

## Tiny HUDs whose labels cannot be read (2026-12-21)

Streamer_T's 720p stream shows the status bar with 72 px between the HP and MP labels (a 1080p HUD has
about 153). The HP/MP/EXP labels are 6 px tall there: Tesseract reads `EXPs`, `BPs`, `Des` or `WP`, and all 107
captures that searched a frame were `missing_hud`. The EXP, level and name crops are still readable.

When neither page yields a layout, `tiny_layouts()` places the same geometry from what does survive: the taller
LV label, the left ends of the red HP and blue MP bars (their distance is the step), and a complete orange level
badge between them. All of these must fit, and it only applies below `TINY_STEP` (90 px).

| Check on saved frames | Before | After |
| --- | --- | --- |
| Streamer_T, 17 frames from two streams a few days apart | 1 found | 17 found |
| 660 frames under `samples/` and `private/obscured-hud/` | | no false HUD, no existing layout changed; 1 frame of another tiny HUD recovered |
| 14 minutes of VOD at one frame per 20 s, through the real store | not run | 24 of 42 accepted, percentages rising steadily |

Most of the rest were held by the level guard after a misread digit. Upscaling the EXP crop was tried and not
kept: it read a few more frames, but 1-4 of 15 percentages were wrong, against none with the current crop.
An empty MP bar hides its blue end, so such a frame stays `missing_hud`. Private cases:
`samples/twitch/fixed-misreads/tiny-hud/`.

## A stretched tiny HUD that still went missing (2026-12-21)

Streamer_L's vertically stretched 720p stream (76 px step) reached the page for only 48% of 460 captures in 2.5 hours,
with gaps of 10.4 and 9.7 minutes. Five separate causes, each fixed on its own:

- **Bar not found (82 captures).** The two OCR passes each read some labels, neither all of them; the tiny-HUD rule
  needed the `LV.` label, and refused a badge 12 px tall. It now also starts from the `HP` label, accepts a slightly
  taller badge, looks 3 px around it, and treats one badge as one bar.
- **A wrong high reading could not be undone.** 98.30% read as 99.30%. A lower baseline needed a cleanly bracketed
  reading or a matching EXP pair, and this percentage-only HUD's brackets never read cleanly. Three repaired readings in
  a row, within the usual 60 seconds and not falling, now confirm it. Two still do not.
- **Invisible decimal point.** `42,4331127%)` is 42,433 (1.27%). Every digit must be read, and only the
  EXP table at an independently read level can accept the pair, as for a covered `%`. A `%`
  read as `X` keeps its existing, stricter rule.
- **Name letters read as digits** (`1`/`l`, `4`/`A`, `0`/`o`, `8` or `5`/`s`). On a tiny HUD such a read of exactly one saved
  name is that name. A read that could be two saved names is still held.
- **Tesseract reading 79 as 73.** A lower Tesseract level no longer holds a capture when the neural reader sees the validated
  level with a score of at least 0.90.

| Check | Before | After |
| --- | --- | --- |
| 53 live frames, 6 seconds apart: bar found | 28 | 48 (the rest: black map changes, a flashing or blended HP bar) |
| Same frames: character name read | 24 | 45 |
| Same frames: average time per capture | 1.56 s | 1.42 s |
| Longest gap in the 10.4-minute stretch, page rules replayed | 10.4 min | 3.3 min |
| 72 later live frames not used while fixing: complete EXP, name and level | 12 | 40 |
| 24,000 recent captures from 32 streams, page rules replayed | 19,613 shown | 19,630; other streams: 2 more (both fit the EXP table), none lost or changed |
| 363 saved frames from other streams | | no HUD gained or lost |

The learned badge reader was tried on these tiles and not used: resized to square it read 37 of 46, but one as 99.
Live results after deployment are not measured yet. Private cases: `samples/twitch/fixed-misreads/stretched-hud/`.

## Labels under a browser's sharing bar (2026-12-25)

Streamer_U's browser showed its "is sharing a window" bar over the top pixel rows of the MP and EXP labels at 1080p.
OCR still read `LV.` and `HP`, but no layout could form, so every capture was `missing_hud` for over three hours. The EXP
text itself stays readable, first with the EXP number covered and later with the percentage covered.

When neither the normal labels nor `tiny_layouts()` place a bar, `covered_layouts()` needs four things: a clean `LV` label,
a clean `HP` label, the MP bar starting one step after `HP`, and the whole orange level badge in its box. The two
label distances must agree within 2%, because a shifted label would cut the first EXP digit.

| Check | Before | After |
| --- | --- | --- |
| 46 covered VOD frames over 3 hours: bar found | 0 | 45 |
| The 46 EXP crops read by the server's reader | | 44 correct; 2 read a last `3` as `8` (0.05% high) |
| Page rules replayed on 24 later frames | none shown | first 2 held for confirmation, 22 shown |
| Time per capture on this stream, one worker, HUD cache on | 3.9 s | 0.9 s |
| 385 saved frames from other streams | | 16 more real bars placed by the plain scan, no false bar |

Streamer_V had the same bar at 720p. The first version, live from 23:26 Toronto time, read them again but skipped captures
while their low MP bar blinked, because it looked only for blue; the gauge's white outline now marks the same spot. The dot of
the half-covered `EXP.` was also read as a `[` before the number, so this fallback starts the EXP crop .01 step later (1 px at 720p).

| Second version | Before | After |
| --- | --- | --- |
| Streamer_V, 70 live frames: read correctly | | 67 (3 not found, none wrong) |
| Streamer_U, 48 VOD frames: bar found / read correctly | 47 / 45 | 48 / 46 |
| Time per capture, 15 blinking frames, one worker, HUD cache on | 1.38 s | 0.49 s |
| 388 saved frames from other streams | | 17 real bars placed, no false bar |

Remaining misses are frames where OCR garbles the `LV` or `HP` label. A bar covering more of the digits was not tested. Private
cases: `samples/twitch/fixed-misreads/covered-labels/`.
