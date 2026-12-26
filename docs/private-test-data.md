# Test data: public, private and recreatable

## Restore the private fixtures after a fresh clone

The maintainer's private `msxp-test-data` repository contains a checksum manifest and a portable copy
of the regression inputs. It is separate from this public code repository. From a fresh project checkout:

```sh
msxp install
msxp test-data
msxp test-data --check
msxp test
```

Git must be installed and signed in with access to the private data repository. The command reads its
manifest, downloads only missing required files, verifies original bytes, and removes the temporary Git
download afterward. About 869 MB of test inputs remain installed; old research is not downloaded.
Different local files are never overwritten. `--check` downloads only the manifest and verifies installed
inputs; it fails if a required file is missing or changed. Correct existing files are not downloaded again.

If the full data repository is already available locally, the original offline workflow still works:
`python tools/restore_test_data.py ../msxp-test-data`, with `--check` to verify the data repository and
installed fixtures. Use the project's Python environment (`.venv/Scripts/python.exe` on Windows,
`.venv/bin/python` on Linux) for these Python commands. The full local clone can be removed once its
contents are pushed and verified; it is not needed by `msxp test-data`.

The three multi-GB source recordings are **not required** once these fixtures are restored. Keep the
lossless full-frame cache, crop manifests, digit/profile data and saved-log fixtures. The extra frame at
454 seconds in recording 1 completes the source frames for the existing crop manifests. Rebuild crops
from those frames with the same commands below; a recording is only a fallback if a frame is absent.

Credentials and the optional historical development database are separate private backups. They are not
needed by the tests and do not belong in either Git repository. Python/OCR environments are reinstalled,
and generated test databases, browser profiles and caches are disposable. A reconstruction is verified
by comparing each original test's result, including skips and expected failures, in an independent checkout.

Recovery rehearsal on 2026-10-24: the original normal suite had 3,198 passes, 74 skips and one expected
failure. The independent, video-free checkout had 3,214 passes, 69 skips and the same expected failure:
all original outcomes were preserved, five restored two-feed cases changed from skip to pass, and 11 new
recovery checks passed. All 414 historical crops rebuilt pixel-identically. The optional full 206-frame
OCR run had the same pre-existing failure before and after: the frame at 144 seconds in recording 1
rejects a labelled `0 [0.00%]` pair. Neither its expected value nor the test was weakened for cleanup.

## Where things live

| Folder | What it is |
| --- | --- |
| `private/test-data/` | Crop sets, digit banks, OCR experiments and saved logs the tests read |
| `private/training/` | Hand-checked badge digit crops for retraining the level reader |
| `private/design-sources/` | Sources for the app icon and the website background |
| `private/obscured-hud/` | Stream screenshots; `tools/collect_hud_frames.py` writes here |
| `private/activity-review/` | The maintainer's visitor report |
| `private/rapidocr/` | Used by the running tracker, at the same path on the server |
| `samples/twitch/` | Full frames, screenshots and fixed misreads for the live Twitch tracker |
| `samples/browser-tracker/` | Safari captures, a level badge and pickup recordings for the `/local` page |

The data repository's manifest and the saved label files still use the older folder names;
`tools/restore_test_data.py` (`MOVED`) translates them. A checkout from before 2026-12-21 should move its
folders the same way, or `msxp test-data` downloads them again.

## Two kinds of tests

The compact live regression set adds 24 cases from the 2026-10-25 investigations:
HUD-label retries, repaired EXP punctuation, percentage-only EXP, character names,
jobs, covered EXP, competing HUDs, facecam-only screens and modern MapleStory.
Its 23 additional full frames use lossless WebP with verified identical RGB pixels;
one case reuses an existing screenshot. Images and private labels add about 28.5 MB.
`msxp test-data` restores them automatically and `msxp test` runs the checks through
the real tracker, without opening streams or writing a database. Public checkouts
skip this set when its private manifest is absent. Existing test expectations stay unchanged.

- **Public tests (about 2,950):** generated fonts, synthetic HUDs and made-up channels. They need nothing
  outside Git and cover the logic: tracking, accounting, history, the website, msxp. Anyone runs them
  with `msxp test`.
- **Private regression tests:** real game footage. Frames show Nexon's artwork and real streamers, so
  recordings, screenshots and crops never go into Git (see [AGENTS.md](../AGENTS.md)). These tests skip
  when their files are absent, so a public checkout stays green. Only the maintainer runs them.

### Safari browser captures

The original 2026-11 Safari set adds **139 MB** of required inputs under `samples/browser-tracker/safari-captures/`: twelve
lossless HUD strips, six pickup archives containing 542 PNG frames, and their private labels
and provenance manifest. `msxp test-data` restores these through the existing checksum manifest.
No expanded RGBA files, OCR caches, local history exports or installed language models are backed up.

`msxp test` now includes `tests/test_local_browser.py`. With **Node.js 18+** it runs the
synthetic browser checks; with the private fixtures it also replays the saved pixels through the
production JavaScript readers on the page's own OCR engine: the vendored tesseract.js-core 7.0.0
WebAssembly and English data, driven with the calls its worker makes. An installed Tesseract is not
used; versions differ between machines (5.4.0 on the Windows PC, 5.5.3 on the MacBook) and read some
blurred captures differently from the browser. Each HUD strip is read as a **first scan** (no previous
level for the EXP table to judge by) and as a **continuing scan**, with fresh and learned glyph banks;
every saved HUD reading must succeed exactly. The earlier allowance for two unreadable
HUD strips was removed after Safari native-font recovery read all saved cases. Pickup clip c05
still permits one missed item.
Items are never invented or over-counted, meso amounts are exact, and saved job/name cases must match.
Additional private manifests under `samples/browser-tracker/safari-captures/*/manifest.json` extend the set without
changing the backed-up base manifest. Nine additional HUD captures in four extension directories bring the set to 21 HUD cases.
Their nine PNGs and four manifests add **655,066 bytes** of required inputs, backed up in the
private data repository at commit `09ebc0d6`. Another **3,638,737 bytes** of originals are optional
research and are not downloaded by `msxp test-data`. All earlier manifest entries remain unchanged.
For new Safari regressions, report the case and fixture size to the maintainer, back up the compact
inputs, and verify restoration alongside the matching `msxp test` changes. PNG decoding uses normal pytest temporary storage. Missing Node or private fixtures produce explicit
skips; no network, screen sharing or running browser is needed for these checks.

These replays do not execute Safari's capture APIs. The recordings include a known missed final +12 at c01's clip boundary; c06 begins with
an inherited fading message that must not be counted. Live Safari behavior is documented separately
in [the personal tracker guide](local-tracker.md).

The private data repository's optional `research/2026-11-safari/` keeps about **31 MB** of
additional source captures and compact investigation scripts. It has no restore targets and is
excluded from `msxp test-data`. The seventh recording there has not been given asserted labels.
All original capture pixels are retained losslessly; generated RGBA/PGM files can be recreated.

## What the private data is, and how to recreate it

| Data | Where | Recreatable from |
| --- | --- | --- |
| **Golden frames: the 206 labelled frames, lossless (292 MB)** | `samples/twitch/labelled-frames/*.webp` | `python tools/extract_test_frames.py` (needs the recordings); **back these up** |
| Three optional source recordings (9.13 GB) | `samples/sample-stream.mp4`, `-stream2.mp4`, `-stream3.mp4` | Only needed to extract new moments not in the saved full-frame cache; existing tests/crop sets do not need them |
| Labelled frames: timestamps and HUD values | committed in [`tests/data/recorded_frames.json`](../tests/data/recorded_frames.json), and the private manifests below | The labels are in Git |
| Level-up crop set (234 crops, recording 1) | `private/test-data/levelup-evaluation/` | `python tools/rebuild_fixture_crops.py private/test-data/levelup-evaluation/manifest.json` |
| Cross-stream crop sets (2 × 90 crops, recordings 2 and 3) | `private/test-data/cross-stream/stream2/`, `stream3/` | the same tool with each `manifest.json` |
| Two-feed screenshots (percentage-only HUD, second gameplay feed): 1–21 at level 71, 23–29 at level 72 after a feed swap (70 MB) | `samples/twitch/two-game-screens/` | Nothing; copy `two-feed/` back from the private test-data repository |
| Saved capture logs for replay tests | `private/test-data/test-fixtures/runs/` | A frozen copy of tracker logs. Tests read an anonymized copy built from it using the private `names.json` |
| Compact live regressions (28.5 MB) | `samples/twitch/fixed-misreads/` | Restore with `msxp test-data`; the private manifest holds the labels and provenance |
| Faint status-name stroke, 3 frames at 720p (1.5 MB) | `samples/twitch/fixed-misreads/faint-name-stroke/` | Restore with `msxp test-data`; an extension manifest there adds the cases without changing the base one |
| 1440p read at 1080p, 3 frames (5.0 MB) | `samples/twitch/fixed-misreads/downscaled-1440p/` | Restore with `msxp test-data`; an extension manifest there adds the cases. Recreate from a paired recording with the capture FFmpeg filter |
| Bottom-edge HUD, 3 frames and manifest (3,553,758 bytes) | `samples/twitch/fixed-misreads/bottom-edge-hud/` | Private fixture commit `a3b5c4a9`; restore with `msxp test-data` |
| Badge digit crops, 1,903 hand-checked plus the held-out set (4.1 MB zipped) | `private/training/badge-digits/`, `private/training/badge-digits-holdout/` | Not restored by `msxp test-data`; unzip `research/badge-digits/` from the private repository in the project folder, then move both folders from `private/` into `private/training/` |
| Pickup counting checkpoints (223 KB) | `samples/browser-tracker/pickup-recordings/chrome-stack/` | Restore with `msxp test-data`; used by the unmerged `feat/pickup-debug-recording` branch, which still expects `samples/local-pickups/` |
| Two labelled pickup recordings, lossless video (508 MB) | `samples/browser-tracker/pickup-recordings/perion-b/`, `henesys-c/` | Not backed up; replay with that branch's `tools/pickup_recording.py` and each folder's `labels.json` |
| Tiny and stretched status bars, 4 frames at 720p (2.7 MB) | `samples/twitch/fixed-misreads/tiny-hud/` | Private fixture commit `4e1cddb8`; restore with `msxp test-data`. Recreate with `tools/collect_hud_frames.py` from a stream with under 90 px between the HP and MP labels |
| Stretched status bar, 3 live frames at 720p | `samples/twitch/fixed-misreads/stretched-hud/` | In the data repository since `c532366a` |
| Browser sharing bar over the MP and EXP labels, 3 frames at 1080p and 3 at 720p | `samples/twitch/fixed-misreads/covered-labels/` | In the data repository since `69709ef7` |
| Tail-less `y` status names, 2 frames at 1080p (2.7 MB) | `samples/twitch/fixed-misreads/untailed-y/` | Private fixture commit `4cb88aba`; restore with `msxp test-data`. Its `name_offsets` re-read each name with the crop moved a pixel or two; recreate with `tools/collect_hud_frames.py` from a name the OCR misreads by margin |
| Safari browser replays (139 MB) | `samples/browser-tracker/safari-captures/` | Restore with `msxp test-data`; lossless HUD PNGs, original pickup archives and private labels |

`tools/rebuild_fixture_crops.py --check` regenerates every crop from its saved full frame (or recording fallback) and compares pixels
without writing. On 2026-10-23 all 414 crops above came back identical.

## The live reader on real footage

`tests/test_recorded_streams.py` runs the reader the tracker actually uses (`exp_tracker.runtime.capture.analyze`:
HUD localization, Tesseract and the RapidOCR worker) on the golden frames, or on frames decoded from the
recordings when those are absent. `extract_test_frames.py --check` proves the two are pixel-identical. It checks two things: the reader never accepts a wrong EXP pair, and frames
it read correctly before still read correctly. By default every 5th frame runs (about 30 s);
`MSXP_ALL_FRAMES=1` runs all 206.

Measured on 2026-10-23 (labels are provisional visual transcriptions by one reviewer):

| Recording | Read correctly | Rejected | Wrong |
| --- | --- | --- | --- |
| 1 (levels 1–9) | 87 / 116 | 28 | 1 |
| 2 (levels 1–8, smaller HUD) | 36 / 45 | 9 | 0 |
| 3 (level 40) | 41 / 45 | 4 | 0 |

The one wrong pair is a 9 read as an 8: `1,241 [99.82%]` for `1,241 [99.92%]` at level 9. The EXP
table contradicts it (1,241 / 1,242 = 99.92%), so later consistency checks can reject it once the level
is known. The test checks that the table still rejects that pair, or that the frame is read right.

This test also catches a broken OCR environment. Every frame would come back rejected, as happened
locally on 2026-10-23 when the RapidOCR environment lost `pip` and `certifi`. `msxp doctor` now runs the
OCR worker once, and `msxp install` repairs such an environment (it restores pip first, then reinstalls).

## Backing up, and why other people can't run these

**Back up `samples/twitch/labelled-frames/` (292 MB)**, plus `private/` if you want the crop sets and capture logs. A cloud
folder is plenty. Keep the recordings only while you plan to label new examples.

Other people cannot have this data, at any size. A stream frame shows the streamer's webcam, overlays and
chat, other players' names and Nexon's artwork, and redistributing it needs their permission. Keeping
only the HUD bar (name masked) was measured on 2026-10-23: alone it read 61 of 206 frames, and even pasted
back into a black frame of the original size 103 instead of 164, twice accepting a wrong pair. The reader
judges the HUD against the whole frame, so a cut-down frame is not a faithful test.

What anyone can run instead:

- the public suite: about 2,960 tests, 94% of `src/exp_tracker` (95% with the private tests);
- their own real-world check: record a stream selected for testing, label frames in
  `tests/data/recorded_frames.json` style, and run `tools/extract_test_frames.py` and this test.

Since 2026-12-26 the one exception in Git is `tests/data/digit-crops/`: 40 crops (98 KB) showing only EXP digits or an
orange level badge, cut as the server cuts them. They have no names, faces or chat, and check that real digits read
correctly on Linux too. They cannot test finding the status bar. The owner approved publishing them.

GitHub runs every test without private data on each push (`.github/workflows/tests.yml`, `-m "not samples"`), on the
server's Linux. Mark a new test that needs private data with `@pytest.mark.samples`, or it shows as a skip there.

A shareable real-world set would need permission from the streamers in it, or a recording of your own
gameplay. That is the one way to publish real frames.

## Adding new private test data

The reviewed I/l collision set (2026-12-13) contains three visually checked native
1080p frames and an extension manifest in
`samples/twitch/fixed-misreads/reviewed-name-collision/`. They show the same ambiguous
name glyph with a Magician job at level 15; the private manifest keeps expected raw
OCR and operator-supplied canonical spelling separate. The public regression checks
both through the normal reader and reviewed-name resolver. The files are backed up
in private fixture commit `a3b5c4a9`. Regenerate
only from equivalent reviewed footage; the canonical spelling cannot be recovered
from the identical glyph alone.

This code repository is public; the real-footage fixtures live in the separate, private
`msxp-test-data` repository. The steps below apply if you have access to it. Without access, skip
them: the matching tests skip and the public suite stays green. A fork can keep its own private data
repository in the same format and restore it with `tools/restore_test_data.py <folder>`, or point
`REPOSITORY` in that file at it.

**When.** A fix for a real-footage edge case (a misread name, digit, HUD layout) should leave 2-3 of
the frames that showed it as a private regression, without being asked. Prefer the typical frame, the
one closest to any new threshold, and the worst one. Add them only after visually confirming the label.

1. **Where it goes.** Lossless frames (PNG or WebP) in `samples/<neutral-name>/`, crop sets under
   `private/`. Folder and file names describe the layout, not the person: `samples/twitch/two-game-screens/`, not a
   streamer's login. Both locations are ignored by Git. Convert captures with Pillow
   `save(..., 'WEBP', lossless=True)` and confirm the decoded RGB bytes match the source.
2. **Where labels go.** Expected values live in the test itself, in a committed label file such as
   `tests/data/recorded_frames.json`, or in a private fixture manifest; never in folder or file names. Code
   and docs use placeholders (`streamer_a`, `CharA`); real names stay in private files such as `names.json`.
   Whole-frame capture cases go in an **extension manifest**, `samples/twitch/fixed-misreads/<case>/manifest.json`
   (same format as the base one): `tests/test_live_capture_regressions.py` loads every one through the real
   tracker, and the backed-up base manifest stays unchanged. The Safari set does the same under `samples/browser-tracker/safari-captures/`.
3. **Back it up.** Add the files to `msxp-test-data` so `msxp test-data` restores them, then add a row
   to the table above saying where they live and how to recreate them. Never clone the whole data repository
   (it is several GB, with hundreds of frames at its root, so even a cone sparse clone pulls about 300 MB):

   ```sh
   cd ..   # beside this checkout
   git clone --depth 1 --filter=blob:none --no-checkout --config core.autocrlf=false https://github.com/CabbageCanFly/msxp-test-data.git msxp-test-data
   cd msxp-test-data
   MSYS_NO_PATHCONV=1 git sparse-checkout set --no-cone /manifest.json /README.md /project/samples/twitch/fixed-misreads/<case>/
   git checkout main
   ```

   `MSYS_NO_PATHCONV=1` stops Git Bash on Windows from rewriting `/manifest.json` into a Windows path.
   Copy the files to `project/<target>`, append one entry per file to `manifest.json` (`path`
   `project/<target>`, `original_path` and `target` `<target>`, `size`, `sha256`, `gzip: false`), and keep its
   two-space indent and CRLF line endings. Add a short dated section to its README. Verify the new entries
   against the installed files with `missing_files(entries, ROOT, check=True)` from `tools/restore_test_data.py`
   (expect no missing files and no overwrite error), then commit there. The owner pushes. Delete the clone afterwards.
4. **Check before committing.** Search the staged diff for real names, including any new ones not yet in
   `names.json`:

   ```sh
   python -c "import json,re,subprocess;n=[v for k,v in json.load(open('private/test-data/test-fixtures/names.json')).items() if not k.startswith('_')];d=subprocess.run(['git','diff','--cached'],capture_output=True,text=True,encoding='utf-8').stdout;print([x for x in n if re.search(re.escape(x),d,re.I)] or 'no real names')"
   git diff --cached | grep -i "<any new name>"
   ```

## Removed on 2026-12-26

An artifacts cleanup on 2026-10-23 deleted the crops of an Oct 15 live capture that calibrated the **glyph-profile
OCR experiment**. The live tracker does not use that path, so its 68 tests, which could only skip, were removed.

## Local level scenery fixture

`samples/browser-tracker/level-badge/level-scenery/` adds a private 121x37 level-preview PNG and manifest.
It contains orange scenery and a complete badge, with no names or chat. Its provenance
records lossless reversal of the preview's 3x nearest-neighbor display; the original
full capture and calibration were not saved. `msxp test-data` restores both through
the existing checksum manifest. `msxp test` runs the production crop and bundled browser
OCR regression; without the private manifest this one sample test explicitly skips.

## Public percentage recovery fixtures

Four lossless native frames and an extension manifest under
`samples/twitch/fixed-misreads/percentage-unicode-closer/` require public eligibility
for complete percent fields with a Unicode or missing closing bracket.
The set is 4,078,858 bytes, in the private fixture repository since
`b7dcfbd1`. The test checks public
numerical eligibility as well as the visibly labelled digits and level.
