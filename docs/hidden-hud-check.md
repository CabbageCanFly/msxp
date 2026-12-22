# Hidden-HUD check

A cheap per-stream check that lets the tracker skip the expensive HUD search while a stream's
screen clearly shows no Classic HUD (a browser, a "be right back" screen, a black frame).
**Status: removed (2026-12-02).** The watch-only trial passed its own test, but skipping would
have delayed some real HUDs for a saving of about 0.12 core, which the VPS does not need. The code
was removed; this page keeps the measurements in case CPU gets tight. See [Live result](#live-result-2026-12-02).

## Why

Measured on the VPS over 24 hours (2026-11-29):

| No-HUD captures | Captures | Share of worker time |
| --- | ---: | ---: |
| First 2 minutes (before the missing-HUD backoff) | 1,864 | 5.9% |
| In backoff, full search | 1,369 | 4.4% |
| In backoff, full OCR skipped (label probes only) | 1,306 | 3.0% |
| **Total** | **4,539 (6.7% of captures)** | **13%** |

The HUD search costs about 0.6 s when a HUD is there, because it finds the labels and stops, but
4.5–6.3 s when there is none, because it reads all the text as a fallback. On a workstation, one
search used 0.9–1.1 s of CPU on four gameplay frames, 2.2 s on a browser-covered frame and 0.4 s
on a black frame, with CPU time equal to wall time (Tesseract is CPU-bound).

A stream's HUD rarely moves. Over the same 24 hours, consecutive found HUDs kept their EXP box
within 1% of the frame on 61,533 of 61,556 captures. After a run of no-HUD captures, the HUD came
back in the same place 836 of 838 times (the two moves were on one channel).

## How it works

`exp_tracker/hud_presence.py` (removed; see commit history), Pillow only:

1. After a search finds exactly one HUD, save the grayscale pixels of its HP, MP, EXP and LV label
   tokens (4 px margin) and the frame size. The labels never change on screen; numbers, gauges and
   the scene are not used. About 3 KB per stream, in memory only.
2. On the next capture, before the search, compare the same pixels (best of ±1 px) by
   zero-mean normalized correlation, so brightness changes do not matter. Flat patches score 0.
   - **present**: all labels but at most one score ≥ 0.80.
   - **absent**: every label scores < 0.40.
   - **unsure**: anything else, such as a tooltip over part of the HUD.
   - **no_snapshot**: no HUD found yet, or the frame size changed.
3. With `--skip-hidden-hud`, an **absent** verdict skips the search, except on the 1st absent
   capture in a row and every 5th after it. The 1st catches a HUD that moved while the streamer
   was playing; the 5th bounds a HUD that moved while hidden to five captures (about 5 minutes in
   the existing missing-HUD backoff). Every other verdict runs the search exactly as before, and
   any found HUD refreshes the snapshot.

The check never looks for a HUD anywhere else, so it cannot replace the full search. A skipped
capture is recorded as `missing_hud` with `hud_layout.path = skipped`, keeps the missing-HUD
backoff running, and does not count as the backoff's 2-minute full check.

Snapshots live in memory, so after a restart a stream gets verdicts only once its HUD has been
found again; a screen that stays covered from the restart onward keeps searching as before.

Each capture record gets `hud_presence`: `verdict`, per-label `scores`, `absent_run`, `skipped`,
`found` (HUDs the search returned) and `seconds`.

## Offline evaluation (2026-11-29)

275 saved 1080p frames from 56 folders (`private/obscured-hud/`, `private/test-data/cross-stream/`), each
labelled by `adaptive_hud.locate()`. Every frame with one HUD seeded a snapshot that was checked
against the other frames of its folder, 12 random frames from other folders, and its own frame
with the label boxes moved 180 and 360 px up into the game scene. Script and cache:
`private/hud-presence/evaluate.py`.

| Truth at the snapshot's spot | present | unsure | absent |
| --- | ---: | ---: | ---: |
| HUD found there (same stream) | 3,694 | 0 | **0** |
| HUD found there (other stream, same layout) | 561 | 0 | **0** |
| HUD found elsewhere (same stream: a recording where it moved 40 px) | 0 | 0 | 380 |
| HUD found elsewhere (other stream) | 1 | 49 | 1,754 |
| No HUD found (same stream) | 183 | 0 | 10 |
| No HUD found (other stream) | 37 | 7 | 192 |
| Labels moved into the game scene | 0 | 14 | 474 |

- **No absent verdict where the search found the HUD.** "No HUD found" frames that still match
  are mostly hard frames where the labels are visible but the search failed; those keep searching.
- The check took 3.5 ms median (64 ms max) per capture.

A local 4-minute run on four live channels with the production flags gave 0.90–0.999 label
scores and `present` on every capture of the playing channel, at 4–6 ms per check.

Limits: these are mostly gameplay frames collected for other investigations, with few real
covered screens, and no 720p or 1440p sources. The watch-only live log is the real test.

## Live result (2026-12-02)

Watch-only on the VPS, all stored captures (about 35 hours, 2026-12-01 04:02 to 2026-12-02 15:35
Toronto time, 67 streams, 82,736 captures):

| Verdict | Search found a HUD | Search found none |
| --- | ---: | ---: |
| present | 71,685 | 978 |
| absent | **37** | 3,282 |
| unsure | 10 | 264 |
| no_snapshot | 77 | 6,128 |

- All 37 absent verdicts with a found HUD came right after the HUD moved. Several streams switch
  between two scene layouts, and the snapshot keeps only one spot.
- With skipping, 10 of those 37 would have been skipped (the HUD moved while hidden) and found up
  to four captures later. No EXP would be lost, but those readings would arrive late.
- Only 31% of no-HUD captures were absent; most of the rest had no snapshot yet (after a restart, or
  a stream that started covered).
- Skipping would have saved 2,289 searches, 5.6% of worker time (about 0.12 core on average).
  The check took 8.9 ms median, 31 ms p99.

Decision: not worth the delays for that saving, so the check was removed. If it comes back,
keep two snapshots per stream (for layout switchers) and persist them across restarts.
