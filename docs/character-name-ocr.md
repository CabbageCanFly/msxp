# Offline character-name OCR

For manually confirmed names with identical I/l pixels, see
[reviewed name disambiguation](reviewed-character-names.md). It is off by default
and uses the streamer's reviewed canonical names plus fresh job evidence; raw OCR
and matching for other streamers stay unchanged.

## Bottom-edge name crops (2026-12-04)

The automatic status-name crop now trims bottom overflow up to the larger of
two pixels or 6% of the HP-to-MP anchor distance (9 pixels in the measured 1080p
case). This supersedes the two-pixel limit below and retains about two thirds of
the inferred crop. It uses only visible source pixels; no letters are completed
or substituted. Manual crops and other out-of-frame edges remain strict.
Exact name matching, OCR confidence and independent-frame confirmation remain
unchanged. Clipped text can still be misread with high confidence; this bounded
recovery is not a guarantee of identity accuracy across arbitrary cutoffs.

The development case also needed the [level-padding fix](layout-first-hud.md#bottom-edge-crop-padding-2026-12-04):
the level crop extended four pixels below the broadcast, and the name crop nine.
All five fresh frames recovered the exact name, badge level 52 and
492,698 EXP [62.40%] through the production capture reader locally. Three are
private lossless regressions. No streamer exception, alias or extra recognition
pass is added; existing known-name retries still follow their ordinary rules.
Production deployment and live recovery after deployment remain untested.

## Calibrated status-name 0/O correction (2026-11-08)

Live capture can now attach separate pixel-shape evidence for a bounded `0`/`O`
correction, such as `CharOO` to `Char00`. It never aliases these characters during
identity matching, changes other letters, or replaces the original OCR text/score.
Corrected names still need two fresh, distinct full-frame observations before an
automatic creation/switch. One isolated conflicting name can hold a reading but
cannot switch; two qualifying consecutive conflicts can still switch.

The normal automatic-name score minimum remains **0.90**. A changed name may
alternatively qualify at **0.75** only when all its `0`/`O` positions independently
pass the calibrated shape and separation checks. This is a name-only experimental
quality gate, not a calibrated probability or a change to job/level thresholds.
Capture retains the original raw name, original score, normalized ambiguous glyphs,
calibration digest and policy. Attribution recomputes the correction from these
bounded glyphs, checks the original raw name/score and rejects malformed, mismatched,
stale, duplicate or competing-HUD evidence. Low-quality unrelated letters remain a
limitation of this alternate name gate; repeated wrong evidence can still pass.

The optional calibration is `private/name-glyphs.json` under the checkout, kept
outside Git with the other private OCR calibration data. Version 1 contains exactly
`0` and `O` templates, each a 24-by-20 grayscale array encoded as 960 hex characters.
An absent/invalid calibration disables correction and preserves baseline behavior.
It is cached once per process: install the reviewed private calibration before
restarting capture/API processes. Replacing it makes old correction proofs with a
different digest unavailable for fresh identity votes; it does not rename or merge
existing characters. No setting, dependency or CLI flag is added.

Tests include synthetic calibrated glyphs, proof tampering, score boundaries,
unchanged raw evidence, known-name retries and two-frame selection in temporary
SQLite. A real-pixel capture-to-discovery replay selected the correct zero spelling
on frame two. The integrated correction matched the expected names on all 100
fresh development frames: 20 corrected target frames, 80 unchanged controls. This
is bounded development evidence; three controls deliberately preserve baseline
because their glyph geometry is ambiguous or joined. Broader fonts are not claimed.
The capture-side correction plus proof check averaged about **0.47 ms/name** locally;
there are no additional OCR/network calls for the correction itself. A one-time
known-name retry can still run under the existing rules.


Streamer and character names in examples are placeholders. Private source footage
and literal OCR evidence remain outside Git.

For an established multi-channel database, see the reviewed, per-channel
[existing-tracker adoption workflow](existing-tracker-auto-adoption.md). It preserves
IDs/history and keeps the isolated trial workflow separate.

The useful source is the **own-name line beneath the job in the bottom game status
panel**. Existing RapidOCR weights read it well in this small development set.
Automatic HUD localization is useful but incomplete. The standalone OCR tool only
proposes names for review. The newer opt-in [autonomous offline MVP](#autonomous-offline-mvp)
can create/select characters in its own disposable SQLite database. It never renames
characters, merges histories or modifies a production roster/database.

The [diagnostic capture follow-up](#diagnostic-capture-follow-up) below reuses the
resident EXP worker and existing HUD layout, adds per-channel pending suggestions,
and measures per-capture overhead. The initial offline evaluation remains below.
Earlier milestone descriptions below describe their behavior at that time; automatic
selection requires the separate flag documented at the end.
The [pre-merge safety/performance review](character-name-ocr-review.md) records the
rebase onto current main, replay/rename fixes, offline level-floor recovery, verified
overnight progression and the 15-lane benchmark. Cache support remains a proposal.

The [isolated local Twitch trial](local-live-character-trial.md) now enables opt-in
live name OCR and automatic tracking with a new disposable DB/marker, separate port
and logs, one worker and no retention/cache. Its exact Windows commands are for use
after review; no live capture was performed for that milestone. Historical file-only
restrictions below describe earlier milestones and are superseded by that guide.

## Bottom-edge name crops (2026-10-22)

Automatic name regions now trim an inferred bottom edge that extends exactly one
pixel below the image. The shared extractor serves both standalone name review and
capture identity checks. Larger bottom overflows, other out-of-frame edges and
invalid manual regions remain rejected; duplicate-frame, freshness, OCR quality and
two-frame identity confirmation rules still apply.

Measured offline: a private 1920x1080 screenshot reads `CharM`, level 40,
EXP 275,236 [93.55%]. Replaying the supplied server HUD anchors previously inferred
`[512, 1056, 699, 1081]` and raised `ValueError` before name OCR. Trimming its bottom
to 1080 reads the name while preserving the level and EXP result. This is a
single-frame development check, not a confirmed identity or live recovery trial.
Server deployment, live recovery and capture cadence are untested by this fix.

On 2026-11-18, a 1080p stream repeatedly placed the inferred bottom at 1082
even though the name was visible. The automatic crop now trims up to two
bottom pixels. Larger overflows, other edges and manual crops keep strict bounds.

## Job-line remnants in name crops (2026-10-25)

Faint pixels from the job above the own-name line can turn a final `l` into a
high-confidence `i` reading. Automatic status-name crops now replace the top 8%
with the sampled left-margin background, keeping their original dimensions and
OCR scale. The shared cleanup serves capture identity checks and standalone
automatic name review. Explicit manual regions retain their supplied pixels.
The existing case-sensitive name syntax, confidence thresholds, distinct-frame
confirmation and character-switch rules are preserved.
The known-name second look retains its original, uncleaned pixels: applying the
cleanup there lost an earlier touching-letter confirmation in replay.

Validation: **3407 passed, 75 skipped, 1 known expected failure**. Across 651 saved
frames, 615 supplied an eligible name region. Cleanup corrected all 12 fresh
target readings and one older spelling error; the other 602 normalized names
and their eligibility at the 0.5/0.9 thresholds were unchanged. Six target crops
also read correctly using the existing Linux/VPS OCR environment in an isolated
read-only check. This is development replay evidence, not general accuracy proof.
There are no additional OCR calls, model changes, or name substitution rules.

Disposable-database replay confirmed correct automatic discovery after two fresh
frames. For a character already registered under the wrong spelling, pause its
tracking, rename that existing record to the exact in-game name, deploy the fix,
then resume. Renaming preserves its ID and history; replay confirmed that capture
continues without creating a second character. Existing records require this
reviewed correction because a different name can also mean a genuine switch.

## Compressed small name text (2026-10-26)

Small antialiased status text can merge adjacent letters into a different,
high-confidence spelling. After job-remnant cleanup, automatic name crops under
24 source pixels high now use grayscale threshold 140 before the existing 2x
recognition. Larger crops retain their antialiasing. Crop dimensions, manual
regions, the original-pixel known-name retry and identity confirmation rules stay
unchanged. There are no additional OCR calls or name substitution rules.

Measured on one stream: the original reader returned the correct name
on 1/20 saved frames; the new reader returns `CharN` on 20/20, including 12 later
frames. All 20 pass the real capture pipeline and automatic-name quality checks.
Four before/after crops also reproduce the correction using the existing VPS
Linux OCR worker, with inputs passed through memory and no remote file changes.
Disposable-database replay of all 20 frames confirms discovery and recovery from
both wrong spellings on frame two. Recovery reuses the existing correct character
ID and accepts the remaining 19 readings without another switch.

Of 234 older frames scanned, 215 provide a unique eligible name region, including
48 small crops. Their normalized names are unchanged except for one border-bearing
crop that now abstains during discovery; the existing known-name retry still reads
that frame correctly without holding EXP. This is a bounded development replay,
not general accuracy proof. Private captures and reports remain in
`private/name-debug/`; real names and images are not committed.

Validation: **3,487 passed, 76 skipped, one known expected failure**, across the
full suite and four isolated interrupt/timeout checks. The first combined run hit
a pre-existing signal-handler interaction: importing Streamlink's CLI replaces
SIGINT handling, causing the coordinator interrupt test to raise `SystemExit`.
It reproduces on unchanged main; running that test separately passes. The final
suite invocation isolates it alongside the three documented timing checks.

Production code and character records were not changed. Once deployment is
authorized, the two-frame recovery path can select an already-existing correct
record. Any wrong-spelling records remain separate; hiding them is an explicit,
reversible operator invalidation, not a rename, deletion or history merge.

## Faint strokes lost to thresholding (2026-11-28)

Threshold 140 can also erase a faint antialiased stroke: on a 720p stream the gray
crossbar of a `t` vanished and every frame read `CharM` with an `l` in its place
(0.50-0.976), while the unthresholded crop read the right spelling at 0.999+.
No single threshold fixed it: 100-120 broke three other names that 140 reads correctly.

Capture now gives a thresholded small-crop read scoring below **0.99** one
antialiased read, and keeps it only when it is a valid name with a higher score.
The evidence records `repair: antialiased` and the `first_read`. Strong thresholded
reads cost nothing extra; weak ones cost one more OCR call (about 40 ms).

Measured on 56 small crops: all live target frames switch to the right spelling,
both frames of the earlier `CharN` case keep their thresholded reading (antialiased 0.96-0.97
loses to 0.995), and one other crop changes, dropping a trailing panel-edge `|`.
Real-pixel replay of 26 live target frames through capture and identity gives the
right discovery name on all 26. One stream and one name: broader fonts are untested.
An existing record saved under the wrong spelling still needs the reviewed rename
described under [job-line remnants](#job-line-remnants-in-name-crops-2026-10-25).

## Residual ghosted name text (2026-11-28 investigation)

Later the same day: for one affected stream the doubled strokes came from its 1080p H.264
keyframes, not from the source picture. See [1440p playback](capture-performance.md#1440p-hevc-playback-read-at-1080p-2026-11-28).

Unreadable names already permit ordinary numeric tracking when there is no
unresolved identity conflict. A failed job read does not cancel EXP tracking.
A different observed name creates a hold, which survives later unreadable names
until identity is confirmed. Similar spelling, matching job and plausible numeric
progress do not resolve that conflict: another character can share those properties.
An identity hold is the first blocking gate, not proof that the name is the only
reason a capture cannot become a public reading. Inspect the underlying numeric
evidence before counting the potential benefit of a name fix.

A follow-up used the current identity reader on 105 unique-HUD frames from one
stream: 85 older saved frames and 20 fresh frames. It supplied the selected name
and cached job, exercising the existing known-name retries. This is tracking replay,
not an automatic-discovery benchmark or a general name-accuracy estimate.

Of these frames, 101 read the correct name at the ordinary 0.90 threshold. Two read
the correct name below that threshold; two returned another spelling and requested
an identity hold. The four difficult crops contain soft or doubled strokes; visual
inspection found no clipped name letters. Threshold, padding, sharpening and
resampling experiments did not safely recover the three older weak readings.

Two resampling variants independently read the fresh mismatch correctly above
0.90. However, substituting that genuine OCR evidence in the private capture replay
left public eligibility unchanged at **19/20**: the same frame still failed EXP
confidence. This is an OCR improvement on one development frame, with no demonstrated
public-reading gain. It is not shipped. More retries would add model calls and
need independent name and near-name controls before consideration.

A separate read-only production snapshot contained 470 attempts. With the pending
percentage-recovery candidate applied only in a disposable process, 438 were public
eligible. Hypothetically unwrapping every identity hold admitted just two more;
other held attempts still failed independent checks. This unsafe diagnostic probe
is neither a proposed policy nor evidence that those two readings are correct.
Its snapshot differs from the earlier percentage-recovery comparison; the counts
are not a before/after production success rate.

No name thresholds, matching rules, model settings or production services changed.
Private scripts, raw evidence, native crops and enlarged previews remain under the
Git-ignored `private/` directory. The local report supplied with the investigation
maps each crop to its saved full frame. Earlier name fixes above and identity-risk
full-frame rechecks remain necessary.

## Run it

Run from this worktree. Its optional environments and footage remain at their
existing paths in the original checkout; nothing needs copying or installing:

```powershell
$repo = '<your msxp folder>'
$python = "$repo\.venv\Scripts\python.exe"
$rapid = "$repo\private\rapidocr\.venv\Scripts\python.exe"

# Measured local-video example: proposes CharI from two distinct frames.
& $python tools/character_name_ocr.py --video "$repo\samples\sample-stream2.mp4" --times 3129.51,6259.02 --engine rapidocr --rapid-python $rapid --output private/character-name/video.json

# Images: pass frames from ONE stream/character sequence, in capture order.
& $python tools/character_name_ocr.py "$repo\private\test-data\cross-stream\stream3\frames\0000.png" "$repo\private\test-data\cross-stream\stream3\frames\0022.png" --engine rapidocr --rapid-python $rapid --output private/character-name/images.json

# Smallest fallback when localization fails: operator marks the own-name line.
# This measured example proposes streamer_f; coordinates are SOURCE IMAGE pixels.
& $python tools/character_name_ocr.py "$repo\private\test-data\levelup-evaluation\overview-0000.png" "$repo\private\test-data\levelup-evaluation\overview-1200.png" --region 480,991,651,1015 --owner-field --engine rapidocr --rapid-python $rapid --output private/character-name/manual.json
```

For another installation, use its development Python (Pillow/pytesseract), installed
Tesseract, FFmpeg on PATH for videos, and an **existing** isolated RapidOCR 3.10.0
environment. `--engine tesseract` is the default and needs no neural environment;
`--engine both` retains both attempts and rejects confident spelling conflicts.
RapidOCR mode still needs Tesseract for automatic HUD localization, but manual-region
RapidOCR needs no Tesseract executable. No package/model downloads happen here.

`--region x0,y0,x1,y1` alone means **unverified ownership**: useful for checking a
floating name, party row or information window. It cannot produce an owner proposal.
`--owner-field` explicitly records the operator's assertion that the region contains
the streamer's own name. It is a calibration assertion, not independent verification.
Do not use it to assert that an arbitrary nearby player is the streamer.

Outputs are JSON (all frames, raw OCR, scores, boxes, hashes, timings and proposal),
CSV (one row per engine/region) and a PNG crop sheet when candidates exist. Boxes
are `[left, top, right, bottom]` in source pixels; Tesseract token boxes are also mapped
back to source pixels. Neural raw coordinates remain in the worker's 2x crop space;
the enclosing candidate supplies its full-frame region. Frames with no regions stay
in JSON. Output names overwrite earlier reports at the same path. Keep these private;
the default output and all evaluation evidence are under Git-ignored `private/`.
Exit 0 means a report was produced, **including unknown/ambiguous reports**; exit 1
means setup/input failure. An engine failure is retained in that attempt's `error`.

## Sources and ownership

| Source | What the saved evidence establishes | Prototype treatment |
| --- | --- | --- |
| Bottom status panel | Own name remains visible in ordinary gameplay, including crowded maps and combat | Bind HP/MP/EXP/LV geometry with the existing HUD locator, crop the lower text line |
| Floating nameplate | Readable names belong to players, pets and NPCs; effects and overlap interfere | Manual recognition only; ownership unverified |
| Party list | Multiple names, including the streamer; ordering does not establish self | Manual recognition only; no first-row selection |
| Character information window | No representative own-information window was found in this bounded selection | Untested; operator must establish whose window it is |
| Chat/stream overlays | Account names, speakers and stale tracker text need not be the current character | Not an ownership source |

Screenshot 2 shows the streamer as **CharH** in the status panel and on a floating
nameplate, alongside **CharK**, **CharL**, a **Black Pig** pet and a party list.
CharK has an orange nameplate; color or the most confident name is insufficient.
The five screenshot layouts also include a VTuber/music overlay, large cat/camera
overlays, small inset gameplay, party play and two game/HUD scales. Status-panel
ownership is still an assumption about the active game feed: a replay, spectated
feed or a stale embedded game image could satisfy the same geometry.

## Bounded evaluation, 2026-10-20

All labels are **Codex visual transcriptions, zero independent human verification**.
This is a development feasibility check, not held-out accuracy. Geometry was
inspected on these layouts before the final run; no threshold/model was fitted,
no expected names enter the recognizer and no fuzzy spelling correction is used.
The existing recording manifests supplied timestamps, not character-name answers.

Positive set: **15 real full frames, five distinct character names**:

- Original screenshots `maplestory-classic-stream{1,2,4,5,6}.png` (five frames).
- Existing `private/test-data/cross-stream/{stream2,stream3}/frames/{0000,0022,0044}.png`
  (six frames): Stream 2 at 0, 3129.510, 6259.020 s; Stream 3 at 0, 1799.515,
  3599.030 s, covering both its larger and windowed layouts.
- Existing `private/test-data/levelup-evaluation/overview-{0000,0600,1200,1740}.png`
  (four frames from `sample-stream.mp4`).

Four negative frames: original recording at **454 s** (game area black, streamer
overlays still visible), existing `overlay-sample-reference.png`, the crowded
screenshot cropped above its status panel, and its isolated nearby CharK plate.
The last two are private derivatives of one real frame, not independent captures.
There were no new network captures. No wider footage scan or OCR scale sweep.

Manually reviewed own-name readability is **15/15**. Automatic localization yields
the correct own-name region on **12/15**, no region on three positives, and none on
the four negatives. Recognition compares case-sensitive whole strings, ignoring
outer whitespace only. Candidate syntax is 2–12 Latin letters/digits (a leading
digit is allowed), and engine score at least .5. Scores are uncalibrated.

| Input / engine | Exact raw name / 15 | Exact candidate / 15 | Wrong candidate | Positive abstentions |
| --- | ---: | ---: | ---: | ---: |
| Manual / Tesseract | 9 | 8 | 0 | 7 |
| Manual / RapidOCR | **15** | **15** | 0 | 0 |
| Automatic / Tesseract | 3 | 3 | 0 | 12 |
| Automatic / RapidOCR | **12** | **12** | 0 | 3 |
| Automatic / both | 12 | 12 | 0 | 3 |

The Tesseract raw mistakes include **five wrong spellings**, all below .5, plus
`CharA |` containing a panel border. One exact raw reading also falls below .5.
Do not interpret zero *candidate* errors as zero OCR errors.

**Owner identification, separate from readability:** automatic RapidOCR supplies
12 correctly associated own-status-panel candidates, zero incorrect associations,
and seven abstentions across 19 frames (three localization misses + four negatives).
These are review evidence, not accepted tracker identities. Grouped temporal review
proposes the correct name on **3/3 multi-frame recording groups**:

| Recording group | Frames including corresponding screenshot | Distinct automatic support | Proposal |
| --- | ---: | ---: | --- |
| Original | 5 | 3 | streamer_f |
| Stream 2 | 4 | 3 | CharI |
| Stream 3 | 4 | 4 | CharJ |

The CharA and CharH singleton groups remain unknown for lack of another frame.
All four negatives yield no owner candidate/proposal. **False-owner identifications:
zero observed**, with only four limited negatives; this does not establish a safe
false-owner rate. Manual own-field RapidOCR also proposes the three recording names,
with 5/4/4 distinct supporting frames respectively. Tesseract alone proposes only
streamer_f automatically. Never pool different streams into one temporal invocation.

Concrete successes/failures:

- Screenshot 2: automatic RapidOCR `CharH`, box `[511,1053,697,1078]`.
  Nearby CharK is read at ~1.000 score on a manually marked plate but stays
  unverified; the status panel establishes the useful ownership context.
- Stream 2 at 3129.510 and 6259.020 s: both automatic names `CharI`;
  actual video CLI returns `review_required` with support 2.
- Original recording at 0 s and screenshot 4: status name `streamer_f` is readable,
  but the existing automatic locator finds no HUD. The manual fallback succeeds.
- Stream 2 at 0 s: same localization miss despite readable `CharI`.
- Manual Tesseract returned malformed variants of `CharI` and `CharJ`; low
  scores retain abstention. Literal name strings are omitted for anonymity.
- Five extra manually inspected nameplate/party/pet regions on screenshot 2:
  RapidOCR exact raw text **3/5**. One character-name reading substitutes a letter
  at .949; a generic pet-label reading is also incorrect at .943. Literal strings
  are omitted for anonymity. These are generic-region readings,
  never owner proposals. This set is separate from the 19-frame status-panel test.

## Agreement and processing cost

`tools/character_name_ocr.py` reuses `adaptive_hud.locate`, Tesseract `_ocr`, the
existing FFmpeg `frame_at` helper and the unchanged `shadow_rapidocr.py` worker.
Both recognizers get one fixed 2x variant: inverted grayscale for Tesseract PSM 7,
RGB for RapidOCR direct line recognition. The existing local model hashes and
versions are preserved in neural raw evidence: RapidOCR 3.10.0 / ONNX Runtime 1.31.0,
PP-OCRv6 small models. No neural detector, new model or dependency was introduced.

Agreement requires the same exact spelling on at least two **different RGB frame
hashes**. Repeated files/pixels do not vote twice. Multiple detected HUDs, conflicting
scoped names anywhere in the batch, or confident engine disagreement force ambiguity;
there is no first/highest-score/majority winner. A missing final frame prevents a
stale proposal. Video times are sorted; image inputs must be supplied in capture
order. A batch is a short review sequence, not a production switch state machine.
Unverified manual regions never vote. Even successful agreement is `review_required`,
`trusted: false`. No previous accepted tracking state exists in this tool to overwrite.

Sequential workstation wall times, excluding video extraction/report rendering:

| Work | Measured approximate time |
| --- | ---: |
| Tesseract name region | 90 ms mean |
| RapidOCR worker per region, including startup/imports | 1.18–1.20 s mean |
| First neural inference in fresh worker | 160 ms mean |
| Existing two-scale full-frame HUD localization | 2.16 s mean over 19 frames |
| Automatic + both engines | 2.97 s/frame over all 19; 3.85 s on 12 located frames |

The worker starts afresh per region; these are cold process costs, not a resident
recognizer benchmark. Successful local-video extraction and manual-image CLI runs
were also checked. VPS CPU/RAM, live cadence, compressed low-resolution streams,
non-Latin names, actual character switches and long-run false-owner rates remain
unmeasured. Repeated stable OCR errors can still agree across frames.

Private review artifacts in **this worktree**: `private/character-name/manifest.json`
(paths, manual regions, labels), `evaluation.json` (all attempts), `summary.json`,
`auto-rapidocr.{json,csv,png}`, `manual-rapidocr.{json,csv,png}` and corresponding
Tesseract/both reports; `plate-results.json`, context sheets, `cli-video.*` and
`cli-manual.*`. The models and original inputs remain in the original checkout.

## Shortest integration path

1. Human-review the private labels and collect a few truly independent sequences,
   including switches, missing status panels and two visible game feeds.
2. Reuse the capture worker's existing HUD result for a name-region read at a modest
   cadence; avoid another full-frame localization pass. Keep one pending suggestion
   with source frame/time and last confirmed selection; unknown/conflict changes
   neither roster nor accepted EXP state.
3. Show the crop and suggested exact name to the operator. When localization fails,
   let the operator mark the own-name status field once for that layout, or manually
   supply the character name. Requesting an own-character information window is a
   secondary, untested fallback.
4. After explicit confirmation, use the existing character/session selection flow
   (`Store.add_character`, `select_character`, `start_session`) with its existing
   ownership and in-flight session guards. A switch ends the old session and begins
   a separate baseline; never infer identity from EXP/level, rename automatically,
   or join histories because strings resemble one another. No Store integration is
   included in this milestone.

Focused verification: `python -m pytest -q tests/test_character_name_ocr.py
tests/test_adaptive_hud.py tests/test_recognition.py tests/test_video.py
tests/test_shadow_neural_level.py tests/test_rapidocr_benchmark.py -n 0`.
The initial related run passed **177 tests, zero skips**. Coverage includes spelling
conflicts, unsupported syntax, score rejection, duplicate pixels, multiple HUDs,
missing latest evidence, manual ownership, OCR failures and CLI image/video paths.
The full suite and private sample-test suite were intentionally not run.

## Diagnostic capture follow-up

Branch preflight: `main` and local `origin/main` were both `48b5d80`, already ancestors
of this branch; the worktree was clean. This implementation reuses main's resident
worker, cache interfaces and bounded capture operation. Nothing was merged or committed.

From this worktree, with the existing environments in the original checkout:

```powershell
$repo = '<your msxp folder>'
$python = "$repo\.venv\Scripts\python.exe"
$rapid = "$repo\private\rapidocr\.venv\Scripts\python.exe"

# Opt-in, local-video diagnostics only; NEW private output name required.
& $python tools/shadow_capture.py --file "$repo\samples\sample-stream2.mp4" --start 3120 --interval 15 --count 3 --character-names --ocr-python $rapid --output private/character-name/integration/demo-NEW.jsonl

# The private, clearly labeled splice made during this investigation:
# streamer_f / streamer_f / CharI / CharI, four 10-second segments.
# Numeric events override a deliberately long five-minute periodic interval.
& $python tools/shadow_capture.py --file private/character-name/integration/switch-montage.mkv --interval 10 --count 4 --character-names --name-interval 300 --experimental-neural-level --ocr-python $rapid --output private/character-name/integration/switch-NEW.jsonl
```

The second input is an ignored **synthetic splice of real full frames from different
recordings**, not a naturally observed same-channel switch. Its source paths/segment
labels are in `integration/montage-labels.json`. Public checkouts can use their own
local recording for the first command; no footage or model is distributed.

The CLI prints one compact JSON object per attempt, including the proposed name,
pending switch, observed name, numeric reason and dated crop/hash/score reference.
Example excerpt from the splice's fourth attempt:

```json
{
  "index": 4,
  "proposed_name": "streamer_f",
  "pending_switch": "CharI",
  "observed_name": "CharI",
  "numeric_reason": "level_change_requires_confirmation",
  "source_evidence": {"box": [917, 808, 1050, 826], "score": 0.99975},
  "trusted": false
}
```

Full private JSONL adds `character_name.evidence`, `suggestion`, `numeric_check`,
`verification_requested`, `identity_conflict`, `reading_hold_recommended`,
`hold_reasons` and `tracking_action: "none"` alongside the
existing EXP/level results. Evidence retains raw text/scores, inference and bridge
times, queue wait, source/canonical pixel hashes, receipt time, frame sequence,
source-pixel box, model provenance, layout search origin and full-scan age. Parent
capture records retain the file/seek provenance and explicitly unknown verified PTS.
No report claims verified broadcast freshness or ownership. A failed name attempt
preserves the completed EXP result, and an expired name result cannot vote.

### What is shared and bounded

`character_name_ocr.name_region(layout, size)` extracts the field from an **already
located** HUD. The offline tool and `shadow_capture.analyze` use the same geometry;
the capture path never calls the offline tool's full-frame discovery. Zero/multiple
layouts abstain before name inference. Cached layouts already have source coordinates;
their `search`/age provenance is retained. The cache remains off by default and its
existing competing-HUD blind window is not cured by name recognition.

`--character-names` implicitly enables the existing `ResidentNeural`. EXP runs first;
the name is a second direct-line request to **the same process and model**, with the
same command/protocol even when experimental level OCR is enabled. No new worker
protocol, model, dependency or training. The name request uses at most the existing
crop limit (1024x256, 1 MiB encoded); each worker reply remains bounded to 64 KiB.
Its response wait is at most two seconds, after acquiring the shared worker lock;
queue wait is measured separately and is not covered by that response timeout.
Default capture freshness still gates eligible name evidence.

All existing defaults remain disabled/unchanged when name OCR is off. The standalone
shadow CLI additionally exposes main's `--resident-neural` and `--hud-cache-seconds`
for local comparisons; no cache is implicitly enabled. Name mode rejects Twitch
inputs and `--db` before opening a connection/store. `multi_alpha.py` was reviewed
but remains unchanged: its normal path initializes assignments and persists diagnostics,
so this milestone deliberately demonstrates parallel callers without that writer.
The shared `capture_attempt(..., identity=...)` interface supports a separate
`IdentityCapture(channel)` per lane with one shared resident. Never share identity
state between lanes; the standalone channel key is the canonical local-video path.

### Suggestions and verification events

`tools/character_identity.py` keeps only two confirming references, a 128-hash
duplicate window and bounded numerical context per channel. Two exact names on
different RGB frames within the existing 120-second confirmation bound establish
an **unverified proposal**. A different name needs its own two frames and produces
`pending_switch.kind: "possible_character_switch"`; it never replaces the proposal.
No name comes from a level/EXP value. There is no fuzzy matching or confidence winner.

Unreadability, conflicts, multiple HUDs and capture failures clear an unfinished
confirmation. Duplicate or out-of-order frames cannot add support. Long gaps clear
confirmation too. Pending switches follow the lifecycle below; nothing is ever
automatically selected. The original offline batch tool keeps its stricter
whole-batch ambiguity policy.

Default `--name-interval 0` checks **every eligible capture**. With a longer interval,
initial confirmation, confirmation of a newly observed name and numerical events
bypass the timer. Numerical reasons reuse `validate_transition`, `assess` under both
existing display hypotheses, and the existing confirmation/wrap constants:

| Evidence | Verification classification; never a switch decision |
| --- | --- |
| Same-level loss/reset | Existing `reset_loss_or_character_switch` reason requests a check |
| Level decreases or any other level change | Existing `level_change_requires_confirmation` requests a check; direction is labeled |
| Adjacent +1 level and existing 95%-to-5% wrap range | `possible_normal_level_up`; still check, do not infer a switch |
| Higher level after a gap over 120 seconds | `possible_offstream_progression`; no claimed proof of off-stream activity |
| EXP/percentage contradict both supplied rounding hypotheses | `possible_bad_ocr`; do not replace the numerical comparison anchor |
| Incomplete current numerical evidence after a prior baseline/proposal | Request verification with `unknown` classification |

There is no new XP-rate or level-jump threshold. Larger jumps remain unresolved
changes under the existing validator; supported progression after a gap can be
legitimate. Numerical context uses complete EXP pairs and a visual level; checked
neural levels are retained independently, not silently substituted. A suspect numeric
sample does not advance the comparison anchor unless the same frame's name check
reads the reference identity (or it is a `possible_normal_level_up`), so unresolved
changes keep requesting checks. Only repeated independent **name** evidence can
suggest a switch.

### Identity lifecycle and attribution decisions (`identity_policy: review_only_v2`)

Each capture reports three separate outcomes. They are deliberately not one flag:

| Field | Meaning | Set by |
| --- | --- | --- |
| `verification_requested` | A name check is warranted now | Any numeric event above, or an unfinished name confirmation |
| `identity_conflict` | Name evidence disagrees with the **reference identity** | This frame's name differs, or a switch is pending |
| `reading_hold_recommended` + `hold_reasons` | Attributing this reading to the reference character could contaminate its EXP history | `name_mismatch`, `pending_switch`, `unverified_numeric_anomaly` |

The **reference identity** is the operator-confirmed name when one was supplied
(`reference_source: "operator_confirmed"`), otherwise the first two-frame OCR proposal
(`"ocr_proposed"`). `confirmed_name` and `proposed_name` are reported separately and
OCR never writes `confirmed_name`; two-frame agreement is evidence, not authorization.

Numeric anomalies are split by what they can mean. `reset_loss_or_character_switch`,
`level_decrease`, other `level_change_requires_confirmation` jumps and
`possible_offstream_progression` could be another character, so they hold **only
until** a name check on the same frame reads the reference identity (e.g. a death
EXP loss with the right name is not held). `possible_normal_level_up`,
`possible_bad_ocr` and incomplete numbers request verification but never an
identity hold: they are ordinary EXP-validity questions that `validate_transition`
already answers for the tracker. A verified level-up (or the wrap rule) becomes the
next numeric anchor, so one legitimate level-up no longer flags every later capture.
Before this change it did: the anchor stayed on the old level and the hold persisted
indefinitely.

A pending switch (`pending_switch.state: "pending"`) is created when a name other
than the reference gets two distinct frames. It ends, moving to the bounded
`history` (16 entries, with its two evidence references and `resolved_at`/`resolved_by`), as:

- `superseded`: the reference name returns with two frames (A→B→B→A→A), or a third
  name gets two frames and becomes the new pending switch.
- `expired`: at least 600 s since the pending name was last seen **and** the reference
  name has been seen since (one frame is enough). Absence of name evidence alone
  (unreadable, multiple HUDs, stale, failed) never expires a switch or lifts a hold.
- `dismissed`: operator `dismiss(at)`. The name needs two new frames to return, and
  single mismatching frames are still held: dismissal never authorizes the other
  name's readings for the reference character.
- `confirmed`: operator `select(name, at)` with the pending name. Selecting a different
  name records `superseded`.

`IdentityCapture.select(name, at)` is the only way to set the operator identity. It
also clears the OCR proposal, the confirmation streak and the numeric anchor, so the
new character's first reading is a `first_observation` baseline, never compared with
the previous character's EXP. One reference sighting alone (A→B→B→A) does not clear
a pending switch before expiry; a single-frame mismatch (A→A→B→A) is held only for
that frame and leaves no suggestion.

### Coordinator integration: ownership holds before attribution (opt-in, local video)

In `multi_alpha.py` every run is bound to one `(character_id, session_id)` when it
begins, so anything appended to it is attributed to that character. Attribution is
also not limited to `candidate`: `observation()` re-parses `neural.text`, the product
projections run grammar recovery on `raw_text`, and levels come from `visual_level`,
`visual_attempts` and `neural_level`. A flag or a cleared `candidate` would leak.

Alternatives considered:

| Option | Why not |
| --- | --- |
| Hold flag / clear `candidate` only | Raw text and level fields still reach every projection |
| Hold inside the `observation()` decoder | Full B numbers stay top-level for readers that bypass it (publisher, admin preview, future code) |
| Reuse the admin `reading_validity` invalidations | Mixes an automatic policy into the operator audit; second write per attempt; `mask()` adds barriers and rewrites status |
| New held-attempts table/schema | Not needed: existing structures can carry it safely |

Chosen: `exp_tracker.diagnostics.identity_held(record)`, a pure, idempotent rewrite at
the persistence boundary. A held attempt keeps only a non-numeric envelope
(`HELD_ENVELOPE`: index, timestamps, source, timings, scheduler fields) and becomes
`status: "unavailable"`, `current: false`, `reasons: ["identity_hold"]`. Everything else
(EXP/level text, frame hash, `character_name` including `numeric_check`) is preserved
untouched under `identity_hold.evidence`, next to `hold_reasons` and `identity_conflict`.
No decoder reads that key, and `identity_hold` is not in the public reason allowlist.
Every projection therefore sees an ordinary unreadable attempt: no EXP, percentage, pace,
level, chart or last-known state, while the private evidence stays reviewable. It fails
closed: an attempt with `character_name` whose decision is not exactly `false` is held.
Capture/recognition failures carry an explicit `false` because they hold no reading.

It runs in two places. `emit` applies it **before** the private lane JSONL write, so
the log, the developer log viewer and SQLite hold identical payloads and replay stays
byte-identical. `Diagnostics._append` applies it again for every writer, including replay
of logs written without the coordinator hold. Attempt indices stay contiguous; sessions,
run binding, rotation and the schema are unchanged.

`multi_alpha.py --character-names` (local video only; implies `--resident-neural`):

1. One `IdentityCapture(channel, confirmed=<configured character>)` per lane. The
   configured character is the label `initialize()` already verified against the Store
   selection. It must be the exact in-game name (case-sensitive); otherwise every
   readable frame is a `name_mismatch` and held, which is safe but tracks nothing.
2. It goes to the existing `capture_attempt(..., identity=...)`, sharing the lane's
   located HUD (and optional `CachedLocator`) and the one resident worker.
3. Identity state lives per lane in memory. It survives 60-attempt rotation, not a
   restart. A restarted coordinator starts from the operator selection again, so a
   still-visible other character is held from its first readable frame (`name_mismatch`).
4. Nothing selects, renames or creates a character. Run configuration records
   `character_names`, `identity_policy` and `resident_neural`. With the flag off, headers,
   payloads and public results are unchanged.

Later, an operator-accepted switch must be `Store.select_character` (ends the old
session with `character_switch`) → `Store.start_session` → a new run → `identity.select`.
Held readings stay in the old run's private evidence. Releasing one would need an
explicit operator action, for example a manual correction. Never replay them into
either history automatically. Held evidence is pruned by the existing 24-hour
retention like all other diagnostic evidence.

#### Offline reproduction (fresh disposable databases, local video only)

`multi_alpha.py` uses the worktree's `private/rapidocr/.venv`. In a worktree without
one, link the original checkout's ignored environment (read-only use):

```powershell
$repo = '<your msxp folder>'
$python = "$repo\.venv\Scripts\python.exe"
New-Item -ItemType Junction -Path private\rapidocr -Target "$repo\private\rapidocr"

# private/character-name/coordinator/config-enabled.json: a NEW database path, and
# "character" = the exact in-game name selected for that lane:
#   streamtwo / CharI / sample-stream2.mp4 start 3120 interval 15 count 4
#   splice    / streamer_f       / integration/switch-montage.mkv start 0 interval 10 count 4
& $python tools/multi_alpha.py --config private/character-name/coordinator/config-enabled.json --character-names --workers 2 --exit-after-capture
# Contrast: the same config with another NEW database and no --character-names.
# Replay check: a third NEW database, --replay CHANNEL=<private run>/CHANNEL/capture.jsonl per lane.
```

Results (2026-10-20, workstation, real RapidOCR/Tesseract):

| Lane | Attempt | Name read | Decision | Public card effect |
| --- | --- | --- | --- | --- |
| streamtwo (`CharI`) | 1–4 | `CharI` | accepted | 475 / 84.82%, level 7 (unchanged behavior) |
| splice (`streamer_f`) | 1–2 | `streamer_f` | accepted | last attributable reading 1169 / 94.12% |
| splice | 3 | `CharI` | held: `name_mismatch`, `unverified_numeric_anomaly` (`level_decrease`) | none; evidence 475 / 84.82%, L7 kept privately |
| splice | 4 | `CharI` | held: + `pending_switch` | none; evidence 207 / 12.06%, L10 kept privately |

The `streamer_f` card kept 1169 / 94.12% (attempt 2), no level and no pace. **With the
feature off, the same splice made the `streamer_f` card show `CharI`'s 207 / 12.06%
at level 10**, the contamination this prevents. Replaying the enabled run's logs into a
third database stored byte-identical payloads. No character, roster entry or trusted
observation was created. Name work: mean 67 ms, max 81 ms per capture (8 captures).
Whole-attempt times are not comparable across these runs. The disabled run started a
worker per attempt instead of the resident, and Tesseract time varies by frame. The
boundary rewrite costs ~4 µs per held attempt (0.14 µs otherwise), and a held payload
grows ~4% (7.8 → 8.2 KB, under the 64 KiB record limit).

Tests: `tests/test_identity_coordinator.py` drives the real `capture_attempt` →
`analyze` → `IdentityCapture.inspect` → `emit` → `Diagnostics` path through the real
coordinator and SQLite. Only frames, HUD locator, level OCR and the resident worker are
stubbed. Two channels run a 19-step script: stable A, similar-EXP B→B, a superseded
return, a capture failure, unreadable and conflicting names, a normal level-up with
unreadable names, a dismissed switch, stale name evidence and an unverified level
decrease. Public projections (card, directory, chart extras, rolling history) of the
held run equal a control where each held attempt is an evidence-free attempt. This
also holds when a held attempt is the latest one. Releasing the evidence changes
them, which proves the comparison is sensitive. The other checks:
- A lane whose names always match is identical with the feature on or off.
- Replay and restart payloads are identical, and old untransformed logs are still held.
- A pending switch crosses the 60-attempt rotation, and indices stay contiguous.

Lifecycle verification: **283 focused tests passed** (the command below; 17 new
sequences cover A→A→B→B, A→A→B→A, A→B→B→A→A with and without an operator identity,
third names, similar-EXP switches, level-ups with and without a readable name, level
decreases, loss/gap/bad-OCR anomalies, missing/stale/duplicate evidence, expiry,
dismissal, operator selection and channel isolation). The full suite passed **2343,
skipped 118** (private fixtures absent from this worktree, one OS symlink test).
Replays to new ignored `integration/lifecycle-*.jsonl` reproduced the earlier name
outcomes: Stream 2 3/3 `CharI` with no hold; the splice holds capture 3
(`name_mismatch`, `unverified_numeric_anomaly`) and adds `pending_switch` at capture 4.
The seek is wall-clock based, so replays decode different frames from earlier runs. Same-frame
EXP/level equality with names on vs off remains a unit test. Policy-only cost rose from 3.4
to 4.2 µs per observation, negligible against ~90 ms name OCR.

### Saved-video and focused verification results

- `real-stream2-enabled.jsonl`: original `sample-stream2.mp4`, start 3120 s,
  three captures. **3/3** names `CharI`, proposal after capture 2, no switch.
  EXP and names alternate requests 1/2, 3/4, 5/6 in the same resident process.
  Name work 56–88 ms. Requested 5-second cadence actually produced approximately
  10-second starts because existing capture/localization work exceeded five seconds.
- `real-stream3-enabled.jsonl`: original `sample-stream3.mp4`, start 1790 s,
  two captures at requested 15 seconds. First reads **CharJ** (.93495); the next
  locator returns **two layout candidates**, so no name inference/proposal. This
  negative is preserved, not cropped around or retried with a different OCR strategy.
- `switch-montage.jsonl`: four decoded frames of the private splice, all four exact
  names; `streamer_f` proposal retained while `CharI` becomes a pending switch
  only on its second distinct frame. Experimental neural levels and names share one
  worker (name requests 2/4/6/8).
- `switch-event-priority.jsonl`: same splice with `--name-interval 300`. Captures
  1–2 confirm `streamer_f`; capture 3's level decrease bypasses the timer immediately;
  capture 4 checks again and proposes the pending switch. The proposed name stays
  `streamer_f`. This proves the local workflow, not a naturally observed stream switch.
- Paired frozen-frame experiment: four real name-bearing frames (three names) and
  two negatives, two enabled and two disabled passes. All **8 enabled positive reads
  exact**, all **4 negative evaluations abstain**, zero incorrect owner-field associations.
  Every EXP/level status and candidate matches disabled results. Shared-worker burst
  comparisons also preserve exact EXP strings and scores.

**266 focused tests passed, zero skips**, including the original name/OCR tests,
capture, resident/cache/scheduler interfaces, validation and arithmetic boundaries.
New synthetic sequences cover stable names, repeated switches, similar-EXP switches,
temporary unreadability, alternating/conflicting names, same pixels in differently
encoded PNGs, multiple HUDs, channel isolation, failures, stale results, level drops,
large jumps, normal level-ups and possible progression after a gap. The similar-EXP
switch tests establish suggestions entirely from names, without any numeric anomaly.

```powershell
& $python -m pytest -q tests/test_character_identity.py tests/test_identity_coordinator.py tests/test_multi_alpha.py tests/test_diagnostics.py tests/test_diagnostic_history.py tests/test_rolling_history.py tests/test_product.py tests/test_card_projection.py tests/test_character_name_ocr.py tests/test_shadow_capture.py tests/test_shadow_neural_level.py tests/test_capture_performance.py tests/test_adaptive_hud.py tests/test_recognition.py tests/test_video.py tests/test_validation.py tests/test_exp_consistency.py tests/test_capture_ocr_guard.py -n 0
```

### Incremental overhead and 15-channel / 60-second target

Private reproducible experiment: `integration/benchmark.py` / `benchmark.json`.
Frozen actual HUD layouts avoid measuring Tesseract variability twice. After resident
startup, six frames run disabled/enabled/enabled/disabled; recognition and visual
level OCR remain real. Separately, 15 channel jobs x two rounds contend for one
resident, with 1/3/4 caller threads. This tests worker contention, **not** full live
15-channel capture throughput. No database or network is used.

| Paired six-frame pass (4 eligible, 2 negative) | Disabled mean | Enabled mean |
| --- | ---: | ---: |
| Wall time, excluding frozen localization/extraction | 2.385 s | 2.753 s |
| Corrected sampled process-tree CPU | 2.281 CPU-s | 2.625 CPU-s |
| Highest sampled process-tree RSS | 262.73 MiB | 263.30 MiB |

Increment: about **0.37 s wall / 0.34 CPU-s per six-frame pass**, or roughly
**90 ms per eligible capture** including pixel hashing/provenance. Negative frames
also spend ~22–27 ms hashing, so dividing the full difference by four is conservative.
Short-lived Tesseract CPU sampling and workstation noise limit the paired CPU estimate.
The worker-only CPU below uses exact process-tree CPU deltas. Windows venv Python
launches the real interpreter behind a small wrapper; measurements include both.
Sampled CPU subtracts the resident's pre-phase lifetime CPU, not only parent CPU.
The first exploratory wrapper-only CPU/RSS readings were invalid and are retained
privately as `benchmark-initial-wrapper-metrics-invalid.json`, not used here.

| Caller threads, 30 jobs | Disabled wall / worker CPU | Enabled wall / worker CPU | Name queue mean / max |
| --- | --- | --- | --- |
| 1 | 1.58 s / 1.52 CPU-s | 3.28 s / 3.08 CPU-s | <.01 / <.01 ms |
| 3 | 1.58 s / 1.44 CPU-s | 3.24 s / 3.09 CPU-s | 108 / 115 ms |
| 4 | 1.59 s / 1.48 CPU-s | 3.25 s / 3.16 CPU-s | 149 / 172 ms |

One resident command/model in every case; worker tree RSS stayed **131.13 MiB**.
Additional neural CPU is **52–56 ms/check**. At 15 channels every 60 seconds this
is ~0.014 of one workstation core for neural inference, or ~0.022 core including
the conservative paired hash/evidence cost. Applying the earlier performance report's
1.9x CPU factor gives ~0.04 VPS core; this is a **projection**, not a VPS measurement.
Three callers' mean RPC-only job time rises from .147 to .312 s; names share the
serialized worker and can delay other EXP calls. The 15-job burst adds about .83 s
of resident work, well below 60 s. This does not revalidate total capture/publisher
capacity, the dominant full-frame localization cost or network latency.

Recommend **every eligible capture**, keeping HUD caching a separate explicit choice.
With successful independent frames at interval I=60 s, a switch needs two name reads:
roughly **60–120 seconds plus capture/OCR completion** after the actual switch.
Missing/ambiguous/duplicate frames extend this; there is no bounded latency when
the own-name panel is unavailable. Numeric events cannot detect a switch between
similar levels/EXP, which is why periodic verification remains mandatory.

If later VPS measurements require a longer periodic interval C (e.g. 300 s), the
existing option combines periodic checks, immediate numeric-event checks and
next-capture confirmation of a newly seen name. Without an anomaly, best-case
switch suggestion latency becomes roughly **60–360 seconds plus work** at I=60,
and gaps/conflicts can delay it further. Numeric-triggered verification occurs in
the same acquired frame, never immediately at an unobserved event between captures.
The small measured name cost does not currently justify that latency tradeoff.

All new evidence is ignored under `private/character-name/integration/`. No naturally
occurring same-stream character switch, independent human label audit, VPS/live Twitch
trial, long-run false-owner rate, crowded multi-game-feed study or full/private-sample
test suite was performed. Cache blind spots, systematic repeated spelling errors,
arbitrary legitimate naming rules and stale/replayed game feeds remain limitations.

## Autonomous offline MVP

`tools/multi_alpha.py --automatic-characters` now commits character selection,
session ownership and EXP baselines automatically. It implies `--character-names`
and the existing resident worker. This flag accepts local video only, requires
full-frame HUD localization (no cache/replay), and requires a **new disposable DB**
or a DB originally created by this mode. An existing normal multi-alpha marker is
refused before opening/migrating its DB. Defaults, production ingestion and deployment
configuration have not changed.

Run from this worktree using the existing development Python and ignored RapidOCR
environment. Save this configuration under `private/character-name/auto-demo.json`;
choose a fresh database filename each independent experiment:

```json
{
  "database": "private/character-name/auto-demo.sqlite3",
  "port": 0,
  "streams": [{
    "channel": "offline-demo",
    "character": "Unknown",
    "source": "file",
    "file": "<your msxp folder>/samples/sample-stream2.mp4",
    "start": 3120,
    "interval": 15,
    "count": 4
  }]
}
```

```powershell
$repo = '<your msxp folder>'
& "$repo\.venv\Scripts\python.exe" tools/multi_alpha.py --config private/character-name/auto-demo.json --automatic-characters --workers 2 --exit-after-capture
# Existing private two-channel saved-frame splice used for the measured switch:
& "$repo\.venv\Scripts\python.exe" tools/multi_alpha.py --config private/character-name/autonomous/video-config-v2.json --automatic-characters --workers 2 --exit-after-capture
```

`Unknown` is only a bootstrap record. Two confirmed observations create/select the
actual visible name, leaving the placeholder and its history intact. On restart the
DB selection takes precedence over the configuration's original bootstrap label.
Existing IDs are reused only within the same channel; equal names on two channels
remain separate characters. There is no global character registry or name-based merge.

### Exact switching and availability rules

- Two **consecutive qualifying captures** must have the same exact, case-sensitive
  name, different canonical full-frame pixel hashes, increasing receipt timestamps
  and at most 120 seconds between them. Each needs one full-scan HUD, a current
  frame, a single raw name line matching the parsed ASCII name (2–12 alphanumeric
  characters, a leading digit allowed) and finite RapidOCR score **at least .90**. Stale,
  duplicate, out-of-order, low-confidence and multiple-HUD evidence cannot confirm.
- The first different name is held under the old immutable run. The second selects
  an existing matching character or creates one, ends the old session, starts a new
  session/run, and writes **that second capture as index 1 / first baseline**.
  The first held frame's EXP is never backfilled into either history. Its level
  evidence may help validate the new character's level. Returning to A reuses A's ID
  but starts a new session. Different-character histories are never joined. The later
  [rolling-window policy](rolling-window-gaps.md) permits validated intervals across
  internal sessions of the same character when their duration fits the window.
- New creation stops at 16 total character records per channel, including bootstrap
  and manual records. Existing IDs can still be selected. This limits damage from
  repeated OCR errors; an exceptional cap conflict remains held for review.
- An unreadable name alone allows plausible existing-character EXP tracking.
  Meaningful mismatch/conflict or the existing numerical anomaly policy still holds
  unsafe readings. A known mismatch persists through unreadability and restart until
  a strong selected-name observation clears it or a confirmed switch resolves it.
  An already pending suggestion can require two returning A frames under the existing
  conflict policy before tracking resumes.
  One noisy name followed by A recovers automatically without creating anything.
  Missing/conflicting captures break the two-capture confirmation streak.

Name checks still use every eligible capture, sharing the EXP resident and already
obtained HUD. Existing numerical validation requests verification for suspicious
level/EXP changes; anomalies are never identity proof. Similar-level/EXP switches
are detected by names alone. At a 60-second capture interval, two successful checks
give roughly 60–120 seconds plus capture/OCR completion from an arbitrary switch.
Missing panels/conflicts have no bounded detection latency. No extra model or full
frame locator was introduced.

### Second look for the current character's name

When a name read does not match the current character's name, the same crop is read once
more without its 3 rightmost pixels (the status panel's edge) and with 6 pixels of
background margin all round (`second_look`). An exact match with the current name can
replace the plain read. Matching reads take no second look. Replaced reads retain the
original as `first_read`.

If that second look also misses the reference, one final padded read includes one
additional source row above the name box. This tolerates a one-pixel rounding change
in the HUD anchor. Confirming the current name from this crop requires an exact match
and a score of at least 0.90. Matching reads and name discovery take no additional calls.

On crops at least 24 source pixels high, a padded retry can also recover a dropped
repeated final letter. The thresholded original crop must read the same longer name.
Both retries need scores of at least 0.90. Selecting a character still requires two
fresh, distinct full-frame name readings.

The status font draws W with a split middle, which RapidOCR can read as `Wv` or `vv`
(a confirmed `CharWe` read as `CharWve`; padded retries read `Charive`). When the plain
read matches the current name only after collapsing such a pair to `W`, the thresholded
crop must collapse to the same name with a score of at least 0.90. The evidence is then
marked `repair: split_w` and keeps the plain read as `first_read`; automatic attribution
(`name_evidence`) accepts it only when the raw text collapses to exactly that name at
0.90 or above. Without that agreement the read is neutral (`split_w_read`, no name):
it neither confirms the current character nor votes for, holds or records a risk of
another one. It never proposes a new name; since 2026-11-26 it may also spell another
saved character (see below). Other names are unaffected unless a read differs from a
saved name by exactly such a pair.

Paired replay on 2026-11-20 (pixel-keyed OCR cache, production identity and attribution
code): 44 live 1080p Streamer_K frames went from 3 attributable confirmations and 39
held readings to 34 confirmations, 2 exact reads below 0.90, 8 neutral, none held.
369 frames of 16 other names kept identical outcomes (361 confirmed, the same 7
pre-existing mismatches), and none of 1,239 wrong-name references was accepted. Affected
frames take one extra name OCR call. Discovering a new split-W name still needs two
consecutive exact reads and is not improved.

Local paired replay on 2026-10-27: the two rounded crop positions of one saved
Streamer_J frame improve from one to two exact reference matches. Another 226 name
checks (214 saved controls plus 12 different-reference negatives, spanning 12
reference names) retain their previous names and hold decisions. Additional name
reads took 21–49 ms on the developer PC with a warm resident worker. This is a small
saved-frame comparison, not a long-run accuracy or VPS-load guarantee.

Measured 2026-10-24 on live 1080p frames captured locally with the tracker's own capture
code, through the production RapidOCR worker. Streamer_J's name has touching "yv", which
the plain read gave as "w" or dropped: 0/29 correct before, 27/29 with the second look;
the other two read a dropped-letter spelling. Thirteen other streams (127 crops) had no
change; on a frame showing another of a channel's characters, the second look did not
confirm the current one. Using the padded crop for every read is not safe: it fixed
Streamer_J but misread two names the plain crop reads correctly.

#### Panel divider read as a final letter (2026-11-25)

The name box ends a few pixels past the status panel's divider. RapidOCR appended that
divider to short names: live 1080p Streamer_A frames read `CharAI` or `CharA!` on most
checks all evening, and only the second look kept them `CharA`. After a two-minute alt
visit (`CharA1`, read as `CharA1I`), the reference became a misread and matching plain reads
took no second look, so the real character stayed held as an old misread profile until a
stuck-stream alert.

Now a plain read ending in `I`, `!`, `|`, `:` or `-I` always gets the edge-trimmed second look.
If that reads exactly the rest of the spelling at 0.90 or above, it replaces the plain read
(`repair: panel_edge`, original kept as `first_read`), with or without a reference. A real
final `I` survives the trimmed edge and is kept. Final `l` and `1` take no check.

Paired run through the real capture path (production locator and RapidOCR worker, old vs new):
4 Streamer_A frames with reference `CharAI` went from `CharAI` (0.92–0.93) to `CharA`
(0.996–0.999, proposing the switch back); 21 frames of 17 other live channels had identical
names, scores and holds. Affected frames take one extra name read (about 60 ms on the
developer PC); others take none. The 24 saved live regressions are unchanged.
Production at the time showed three other channels whose plain reads ended in `I`, `!` or `:`.

Rejected: painting the 3 rightmost pixels in every plain read. It fixed Streamer_A but moved
other scores by up to 0.05 and turned one neutral Streamer_B read (0.897) into a held
wrong spelling (0.905).

Setup for such a channel: rename the current character to the real name, and keep the
remaining misspelling as a ruled-out character so two misreads in a row cannot switch to
it. Untested: other fonts, resolutions and names.

#### Returning to another saved character (2026-11-26)

The repairs above only confirmed the selected name. A streamer who went back from `CharA`
to a saved split-W character (`CharWe`, plain reads `CharWve`/`Charvve` at 0.80–0.89) was
held for over 30 minutes and a level-up: only an occasional clean `CharWe` read reached
0.90, and two never landed back to back. With `CharWe` selected the same pixels confirm on
almost every check through `split_w`.

With automatic characters, capture now also receives the streamer's saved, not ruled-out
names (`IdentityCapture(known=...)`, refreshed after each automatic switch). The second
look, the one-row retry and `split_w` may spell any of them; a new name still gets none
of these repairs. The writer's two-frame rule, guards and refusal of ruled-out names are
unchanged. Rule out a saved misspelling (here `CharWve`) so its exact reads cannot vote.
Admin renames or invalidations reach capture on the next switch or restart.

A plain read that already spells another saved name at 0.90 or above is kept as is: in a
first paired run, retrying such reads replaced a 0.998 read with a 0.878 one.

Paired run on 15 live 1080p Streamer_C frames (real capture path, selected `CharA`):
attributable `CharWe` votes went from 3 to 14, proposing the switch on the second frame.
With `CharWe` selected, names, scores and votes were identical old vs new. A second paired
run on 42 frames of all 21 live channels, each with its selected name and again with each
of its other saved names as a wrong selection (100 checks): every selected-name check and
every other channel was identical; only Streamer_C's 10 wrong-selection checks changed,
from no vote to a `CharWe` vote. Name-check time fell from 8.4 s to 6.6 s in total, since
strong saved reads skip the retries; a split-W repair costs about 25 ms on its frame.

#### Look-alike saved names

`CharWe` and `CharVVe` (or `CharWve`) are pixel-identical in the status font: the middle
letter is cap height, so lowercase `vv` is ruled out, but a joined W and two touching
capital Vs cannot be told apart reliably. Name matching ignores case, so `CharVVe` and
`Charvve` are the same name. If a streamer has two such saved, not ruled-out names, a read
of either spelling is neutral (`look_alike_read`, no name): it neither confirms the selected
character nor votes for the other, so the tracker never picks between them on its own.

Resolve it by deciding the real spelling once (e.g. from the streamer's chat, profile or a
ranking page) and ruling out the other. Renaming later keeps all history (readings belong to
the character id); after a rename to `CharVVe`, `Charvve` reads confirm directly while
`Charwve` reads become neutral, so re-check that channel. A future pixel test (W vs VV
width or spacing against a confirmed V sample of this font) could replace the operator
decision; it is not implemented. Production on 2026-11-26 had one such pair, a misread.

#### One-letter misreads of the tracked name

A blurry stream can read `CharA` as a confident `ChorA` (live Streamer_A, 2026-12-04: `t` as
`f` in about 1 read in 9, median score 0.97). Two such reads in a row used to switch to a new
character, so the channel flipped between the real character and a duplicate. Production
then had about 20 duplicates of this kind across channels.

A read one letter off the tracked name (changed, added or dropped, ignoring case) is now
neutral (`near_miss_read`, no name), like a look-alike, when all of these hold:
- it is not itself a saved name;
- the numbers show no level change or EXP drop that could mean another character
  (frames with unreadable numbers, where these misreads mostly occur, qualify);
- the job, when read on that frame, matches the tracked one;
- since the tracker started, the tracked spelling has been read at least as often as this
  one.

The last rule lets a misread *saved* name give way: the real spelling soon outnumbers it, its
reads vote again and the channel switches back. A real alt one letter off still switches
while its level differs from the tracked character's (measured on unit cases only). An alt at
the same level is missed until its reads outnumber the main's since the last restart.

#### A "y" without its tail is a "v"

The OCR model confuses this font's `v` with `y` depending only on the crop's left margin
(live Streamer_L, 2026-12-21: `CharvN` read as `CharyN` in about half the reads, up to score
0.965; margins of 2-12 px flipped it with no pattern). The misread then outnumbered the real
spelling, so the last near-miss rule above stopped treating it as one, and every `y` frame
was held: about 34 of 60 attempts lost good EXP readings.

The status font's lowercase `y` always has a 3-row tail below the baseline; `v` has none.
`untailed_y()` therefore spells a read's `y` as `v` (`repair: untailed_y`, raw OCR kept in
`first_read`) when the crop is native size (height 24 px or more), has all three tail rows
inside it, and holds no ink in them. Smaller text (1440p downscales, small game windows) has
a 1-row tail that compression blurs, and a HUD at the frame bottom can cut a tail off: both
keep the OCR spelling. Measured 2026-12-21: the live frame reads `CharvN` at all 21 crop
offsets tried (x -4..+2, y -2..+1); on 81 local sample frames with a readable name, all 12
native-size reads with a real `y`, `g` or `q` (9 streamers) were judged tailed, so the rule
changed nothing outside the live case. Untested: a real `y` whose tail rows alone are covered
by an overlay would read as `v`.

### Misspelled saved names on tiny HUDs

Below `TINY_STEP` (90 px between the HP and MP labels) whole strokes of a name disappear. Streamer_S's stream is
also stretched vertically by about 1.4x, and a name like `IharA` came back as `JharA`, `lharA` or `harA`. Votes never
agreed, so 2,998 of 3,041 captures were held under the previous character; the spelling that did reach 0.90 was
the one missing its first letter, which then became a new character. Undoing the stretch did not help enough (at best
14 of 20 reads right, none at 0.90).

There, a read spelled like exactly one of the streamer's saved names, or one letter off it, is that name
(`saved_spelling()`, `repair: saved_spelling`, raw OCR kept). It counts as name evidence from a score of 0.75. When
two saved names fit, the read stays as it is. Replaying three recorded hours put the readings on the right character:
19 of 180 captures were accepted in the first, while a three-level jump waited for confirmation, then 113 of 180
and 110 of 160. HUDs of 90 px and more never use this rule.

The crop is only about 12 rows tall, so when its bottom edge rounds a row too high it cuts the letters and several are
garbled at once (`1hm8i`). A read that fits no saved name is therefore repeated one row lower. On 12 live frames of
Streamer_S (two reads each) the cut crop never matched the saved name, and the lower one matched about 9 times in 10
with no wrong name.

Limitation: on a tiny HUD, a new character one letter off a saved one is taken for the saved one until an operator
adds it. A misspelled duplicate that is already saved must be removed first, or both names fit and nothing is repaired.

### Job (class) from the status panel

The job is printed on the line directly above the name. `job_region()` uses the name
crop's left and right edges and spans `hp.y - 0.065·step` to `hp.y + 0.10·step`. It is read
with the same worker as the name, on the same eligible frame, only when due
(`IdentityCapture.job_due`), about 50 ms per read. Since 2026-12-04:

| Character | Job read |
|---|---|
| Job unknown, or the last read disagreed | every capture until two reads agree |
| Next advancement possible (Beginner Lv 10–12, 1st job Lv 30+) | every capture for 1 hour after a level-up or a stream start (a HUD after 30+ minutes without one), then every 90 s for 3 hours, then every 2 minutes |
| Beginner above Lv 12 (staying one on purpose) | every 10 minutes; level-ups start no window |
| No further job in Classic (2nd job) | never |

A future 3rd job gets a 3-hour first window (`JOB_WINDOW_SECONDS`). The level is the
character's confirmed level, which the writer passes to the capture worker at start and
after each commit; a frame's own level reading is never used, so a Lv 91 read as "1" no
longer resets the job. The saved job is passed the same way, so a restart or switch reads
the job line only when the character could have advanced (unless the confirmed level is
below the saved job, as after an opted-in restart). The job line sits at a fixed place above the name, so a cached HUD reads
it too: the writer counts the read when that frame's name reads the selected character
(`name_evidence(cached=True)`), and no full-frame scan is requested (before, each due
check on a cached HUD cost one, about 3 s). Name votes for another character still need
a full frame. The coordinator keeps the capture worker on the saved job until a change
commits, so a rejected vote still gets another check.

`exp_tracker.jobs` holds the closed list (`data/jobs.json`: job, tier, parent and the
advancement levels 10 for first job and 30 for second job). OCR text is matched ignoring
case and spaces; otherwise it snaps to the one job within `max(1, len//8)` edits that is
at least 2 edits closer than every other job, and anything else is rejected.
`confirm_job()` records a job in `character_jobs` (append-only, created like
`character_invalidations`, no schema version change) when two reads of different frames
within 5 minutes agree, on captures whose name matches the current character. A job only
moves up a tier and is never recorded below its advancement level for the character's
validated floor. The operator can set or clear it on the admin page (`set_job`,
`manual_admin`); automatic reading may still move it up a tier later.

The profile header shows it between the character name and the Twitch link as a skill icon
plus the job name; below 650 px only the icon shows (the name stays in its tooltip and for
screen readers). Each job's skill is the `icon` field in `jobs.json`; the image is
`web/jobs/<slug>.png`. The icons are the 64×64 skill icons from Nexon's official Classic World class pages
(`g.nexonstatic.com/media/.../<class>-skill-N.png`). They are the same drawings as the 32×32
in-game icons (MeowDB's extractions) at twice the size, with softer edges and stronger colours.
They render at 32 CSS px, so 2x screens get every source pixel. The OBS overlay
shows the job name after the character name when its "Job" option is on (off by default).

The synthetic demo (`tools/character_demo.py`, used by `msxp demo` and the Pages preview) puts a
job read in every generated frame (`JOBS`: each of the 15 jobs at least once), so its
characters get their jobs through the same two-read confirmation, with no admin step.

Measured 2026-10-24 on live frames from 18 streams (720p and 1080p), production worker:
every frame with a HUD read the job exactly (score 0.97–1.00): Spearman, Page, Cleric,
Wizard (Ice,Lightning), Hunter, Crossbowman, Assassin, Bandit, and Beginner on saved
frames. Through `IdentityCapture.inspect` in capture order, each stream with two HUD
frames confirmed its job after exactly two reads and read it no more; frames without a HUD
cost nothing; names were unchanged. Not yet seen on stream: Swordsman, Magician, Archer,
Rogue, Fighter and "Wizard (Fire,Poison)" (spelling assumed from the Ice,Lightning one). The 1st jobs use the
in-game names from Nexon's Classic World class pages, not the class names (Warrior, Bowman, Thief), which only
label the classes in the homepage job filter. A "Swordman" panel spelling is one edit away and snaps to Swordsman.
Third and fourth jobs are not in the list yet.

On 2026-11-18, two public profiles still showed Beginner while their live HUDs
showed Rogue. A PC replay reproduced the missed confirmation when the second
Rogue read used a cached HUD. With the patch, a disposable live PC trial seeded
both characters as Beginner and saved Rogue about 101 seconds after each first
job read. Production recovery with the patch remains untested.

### Transaction, restart and audit boundaries

`exp_tracker.character_automation.AutonomousCharacters` runs on the existing serialized
SQLite writer. Existing Store methods participate in one `BEGIN IMMEDIATE` via nested
savepoints: validate the old assignment, finalize its run, add/select the character,
end/start the session, bind a fresh run, persist the confirming baseline and write a
unique decision receipt. An operator selection race rejects the stale capture.
Same-input retries return the receipt without another character/session; changed
contents under the same decision ID are rejected. Coordinator lane/identity state
changes only after COMMIT. Other channels continue if one lane fails.

Private JSONL flushes happen before COMMIT; flush or SQLite errors roll back the
whole switch and stop that lane. A crash/rollback can leave uncommitted intent in a
private log. SQLite is authoritative: restart reads its selected character/session
and begins a fresh run, rather than replaying that intent as ownership. Rotation
preserves confirmation evidence through the same session; a switch on the first
capture after rotation can leave an intentionally empty finalized run.

Schema 10 adds `character_level_guard` and `automatic_character_events`. The latter
keeps the old/new IDs, decision ID, receipt time, run reference and both bounded name
evidence references (hash, box, score). These references survive evidence retention;
the expired raw crops/attempts do not. Raw OCR/provenance remain in private attempt
JSON until retention. No public endpoint or trusted `observations` schema changed.
Read-only schemas 3–9 remain supported without migration; writer initialization
applies schema 10 transactionally. Only disposable databases were migrated here.

### Persistent validated level floor

Managed characters retain a monotone level independently of sessions, coordinator
state, rolling history and 24-hour evidence deletion. Both diagnostic writers and
trusted ingestion honor an established floor. A SQL trigger prevents lowering or
clearing it. A lower-level frame is retained under `level_hold.evidence` and excluded
from EXP/level/pace projection; the next valid frame can resume immediately.
One exception: a lower reader level that the frame's own strict EXP pair contradicts at
that level is a digit misread, not a regression. The frame is judged on its other reader,
and the stored record keeps both readings. Live 2026-10-24, Streamer_I: Tesseract read
Lv. 19 as 13 twice beside neural 19 (601 [3.60%] is 14.3% at Lv. 13), which reset the
level-up twice; replaying those attempts through the guard confirms Lv. 19 two minutes
sooner. A lower frame whose pair fits the lower level, or that has no strict pair, is
still held. An empty
new session displays the dated validated level without inventing EXP or pace.

Initial OCR validation and higher levels normally require two distinct, increasing frames
within 120 seconds, reusing existing level projection/inference and EXP/percentage
arithmetic checks. Unsafe missing/held frames reset unfinished level confirmation. A single
high level is held and cannot raise the floor. Returning to the validated level clears
that pending high. The first startup frame therefore waits for level confirmation
unless a validated floor/manual assertion already exists; this is an intentional
bootstrap difference from an already established A session.

For a missing EXP requirement or percentage-only level-up, two readers agreeing on
the level (including neural score >= .90) can supply each frame's quality check;
enable the existing `experimental_neural_level` stream option for that case. Full
arithmetic inconsistency still rejects it. Without sufficient support the tool holds
the uncertain level rather than declaring progress. Existing level inference remains
in use; this module does not create another anomaly detector or EXP requirement table.

For an established character's exact next level, a named two-reader agreement survives
intervening fresh frames where only the high-confidence `neutral4` neural reader can
read that same level and the character name still matches. These frames preserve the
original vote without confirming or extending it. A second independent two-reader
agreement must still arrive within 120 seconds, in the same session. Conflicting
levels, unsafe frames or missing name evidence clear this pending agreement.

Percentage-only HUDs also have a named neural fallback for an established character's
exact next level: five qualifying captures within a sliding five-minute window, neural
score >= .99, matching current-character name evidence, distinct pixels and fresh
full-frame HUDs. The votes must span at least 30 seconds, in the same session, with at
most 120 seconds between agreeing frames (a vote, a safe frame that cannot vote, or a
confident Tesseract agreement, which also counts as a vote and is kept for the
two-frame agreement path). Missing/unsafe readings or accepted
conflicting levels reset it. It cannot initialize a level, use recovered percentage
syntax, or use an unreadable name. The one exception is the leading-one bracket repair
(`138.54%1` for `[38.54%]`, see `leading-percentage-recovery.md`): it is the same
percentage-only HUD, and a vote never uses its digits. Measured case (2026-11-26): a stream
read that form on 88 of 90 frames, so an 83 to 89 offline skip stayed held for the whole
stream with no vote; replaying those 90 production frames, with full-frame name reads after
each pending vote as capture requests, confirms 89 about 2 minutes after the first vote, and
61 of the 66 accepted frames then become public percentage points. `[38.54%1` and
`138.54%]` (one bracket read as `1`) count the same way. A frame that agrees with the
pending level but has a neural score of .90-.99 keeps the chain without voting, like a
cached-name frame. On 242 frames of that stream, with full-frame scans on every held
capture, the 83 to 89 skip then confirms 12 times in 80 minutes instead of 4, and a
next-level change 26 times instead of 10. Votes still need a score of .99 or more. Skipping levels (offline play between streams) also
needs every vote frame's own already-computed Tesseract level reads to name the same
level, with no other level above the floor; all five votes must name the same level.
Since 2026-11-26 these "Tesseract" level reads come from the [badge digit model](badge-digits.md)
first, so a percentage-only HUD whose badge and neural reads agree usually confirms the next level
from two frames before five votes are needed.
A safe percentage-only frame whose neural level and Tesseract reads agree with the
pending level but cannot vote (a cached-region name read, or Tesseract reading "77" as
"7") keeps the streak instead of resetting it. Measured case (2026-11-24): a 74 to 77
skip stayed held for a whole stream because only about 1 in 13 frames had two "77" reads
and every frame between wiped the votes; replaying 40 production frames under the
rule from that date confirms 77 about 2.6 minutes after the first vote. Until 2026-11-24 a skip needed two
reads per frame. Deployed on 2026-11-25, production captured that stream every 35-40 s, not
20 s: the chain reached four votes and was erased by confident Tesseract agreement frames,
by votes more than 120 s apart while non-voting frames still agreed, and by the hard
five-minute reset. The sliding window, continuity measured from agreeing frames and
agreement frames counting as votes confirm 77 about 3.5 minutes after the first vote on
those 20 production frames; the same 11-character, 24-hour replay is otherwise unchanged. Checked against 223 labeled level badges (recordings 1-3 plus 43 live frames
from 22 streams, levels 1-91): per frame, one read corroborates 468/557 real skips against 411/557
for two reads, and wrong levels 3 times against 2. Neither rule corroborated a level above the
true one; stream 3's occasional "41" for 40 always came with a "40" read that vetoes it.
Replaying the last 24 hours of production frames for the 11 characters held on a level change
gave identical accepted frames and floor changes under both rules, except the 74-to-77 stream,
which went from 0 to 118 accepted frames. A neural read alone repeats its own misreads, and a too-high floor would block
every correct reading afterwards. Measured case (2026-11-21): a percentage-only HUD went
from 76 to 81 offline; Tesseract read "81" at 0.02-0.61 confidence, never the two
confident reads it needs on its own, so the floor stayed at 76. The saved proof retains five votes and
survives process restarts. Existing faster corroborated paths remain available.
After confirmation, fresh matching neural reads can display strict percentage-only
progress using that stored floor; no numeric EXP is invented. Repeated OCR errors
remain possible: engine confidence and repeated frames do not establish correctness.

For a complete nonzero EXP/% pair, a validated high-confidence `neutral4` neural
level can supply each frame's arithmetic check even when the pair alone fits
multiple levels. The outer guard normally requires two distinct captures within
120 seconds. For an established character's exact next level below 5%, two strong
matching name and neural-level reads can instead confirm within ten minutes, even
at `0.00%`; safe unreadable frames preserve the original vote without extending it.
EXP need not increase between votes; see the
[stationary level-up diagnosis](stationary-level-up.md#named-next-level-confirmation-at-tiny-exp).

An active explicit manual level assertion can seed/advance the floor immediately.
Unvalidated historical diagnostic maxima are not imported. Current lower corrections,
including historical baselines that would carry forward, are rejected for managed
characters; earlier point corrections remain possible. Undoing a correction does not
erase an established floor. The exceptional [level-floor repair CLI](level-floor-repair.md)
now supports read-only preview, explicit confirmation, exclusive writer access,
verified backup and an atomic audited replacement. It refuses compacted/frozen
character history. Automatic recognition never lowers the floor; no new admin UI or
automatic reset exists.

Same-level EXP loss is **not** level regression. It remains subject to existing
numeric death/loss and identity-verification rules. An old same-level clip with lower
EXP cannot reliably be distinguished from a real death penalty. The MVP retains the
evidence and makes no hard claim of replay or character ownership from that event.

### Verification and saved-video outcomes

`tests/test_autonomous_characters.py` exercises 23 disposable-DB scenarios: A A B B B
(switch at 4), A B B A A (reuse A), noisy names, unreadability with/without an active
conflict, similar numeric readings across characters, lower-level old clips, normal
level-ups, false highs, same-level losses, unknown EXP requirements, percentage-only
level-ups, manual corrections, schema-9 reading/migration, replay/idempotency, retention,
parallel channels, stale roster labels on restart, rotation boundaries, operator races,
multiple HUDs, creation limits, and rollback after a flushed log. Public current
packets/history retain only the
appropriate character/session; held raw numeric evidence does not enter projection.

Private evidence is under `private/character-name/autonomous/` and corresponding
`private/multi-alpha/runs/` directories. Source recordings were read from the original
checkout. The splice is assembled from real saved full frames of different recordings;
it is **not a naturally observed same-stream switch**. Frame/source labels and both
positive and negative artifacts remain private.

`private/character-name/autonomous/evaluation.json` contains a compact DB-derived
review alongside the raw logs. Example successful decision (source hashes/boxes are
retained in the full receipt):

```json
{
  "channel": "splice",
  "capture": 4,
  "previous_character_id": 1,
  "character_id": 3,
  "name": "CharI",
  "session_id": 3,
  "new_run_index": 1,
  "pair": [475, 84.82],
  "visible_feed_association": true
}
```

| Experiment | Outcome |
| --- | --- |
| `video-config-v2.json`: streamer_f, streamer_f, CharI x3 | All five names exact. First A level waits for confirmation; A2 is 1169 / 94.12%, level 9. B3 held under A. Capture 4 automatically creates/selects B (character 3, session 3), first baseline 475 / 84.82%, level 7. Capture 5 continues B. |
| Same run, independent original Stream 2 video | Four exact CharI names, first level waits then three accepted diagnostic readings. Own character 2 / session 2; no association with the splice's character 3. |
| Original `video-config.json` splice, B middle frame missing HUD | B3 held, B4 no HUD, B5 only one fresh qualifying B after the gap. No switch or new character; negative preserved, no retry-based success claim. |
| Synthetic CharA-style level sequence 67,67,80,67,53,67,67 | Floor stays 67; single 80 and old 53 excluded; valid 67 resumes. Floor survives retention, restart and a fresh session. |

The successful two-worker run committed all nine attempts, no skipped deadlines,
requested/actual starts 10s/10s and 15s/15.001s. Total 51.122s wall, sampled process-tree
40.906 CPU-s, peak 407.91 MiB. These are whole-run measurements, **not incremental
automation overhead or a new VPS capacity benchmark**. The preceding measured ~90ms
eligible-name cost and shared-worker contention remain applicable; this milestone
adds serialized SQLite bookkeeping, with no new OCR calls.

Focused and broader commands use workspace TEMP/TMP because this Windows sandbox
blocks the default temporary directories. The full rerun passed **2,368**, skipped
**119**, with one additional loopback viewer test excluded because sandbox client
sockets are blocked. Of the skips, 117 are unavailable private samples, one an OS
symlink case, and one an existing loopback restriction. The initial default-TEMP run's
21 preview-directory errors disappeared after setting TEMP/TMP; its remaining client
socket failure is that explicitly excluded case. No unexplained failures are hidden.
Final focused checks after the additional multi-HUD/cap and retained-display checks:
**45 passed** (automation/coordinator), and **87 passed / 3 private-sample skips**
(automation/identity/retention/cards/daily snapshots before the final added cap test).
The final timezone-aware historical-correction check and automation/Store/manual
workflow regression run passed **156**, zero skips.

```powershell
$env:TEMP = (Resolve-Path private/character-name/autonomous/tmp).Path
$env:TMP = $env:TEMP
& "$repo\.venv\Scripts\python.exe" -m pytest -q tests/test_autonomous_characters.py -n 0
& "$repo\.venv\Scripts\python.exe" -m pytest -q -n 8 -k 'not test_concurrent_viewers_share_one_projection_per_publication'
```

Limitations: systematic repeated wrong names can still create a wrong association;
two independent pixels do not prove a fresh live broadcast or true ownership. A
streamer watching another person's gameplay can cause association with that visible
character. Decisions are per-channel and auditable for later removal; automatic history
merging, repair/removal UI and production association changes remain out of scope.
No live Twitch/VPS or long-running false-association trial was performed. The initial
milestone left main unmerged; the subsequent pre-merge review rebased the clean branch
onto local main `4ab2293`, including `790c273`, and reran regressions.
