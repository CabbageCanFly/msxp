# Player experience principles

Build for MapleStory players and viewers. The tracker should feel alive, friendly
and game-like, with useful approximate information even when some readings fail.

- Put character, level, progress and a readable recent pace first. Reuse the current
  warm, compact design; avoid turning the product into an analytics console.
- Keep validation rigorous internally. Preserve raw evidence, quarantine, timestamps,
  provenance, character/session boundaries and exact arithmetic. A friendlier label
  never makes uncertain data trusted.
- Use one subtle estimate cue (`~` or `≈`), and on public pages only on the EXP bar;
  rates, totals and ETA stay unmarked. Keep sources and mathematical caveats
  in tooltips, a small information area and Advanced, rather than permanent symbols
  on every level or repeated warning paragraphs.
- Retain useful last-known information. State its age or paused status; never make
  an old reading or rate look freshly observed. Missing values are not zero.
- Start tentative pace promptly from defensible endpoints, then use more eligible
  recent evidence. Keep early estimates separate from complete-window rankings.
- One selected recent period should control both pace and tracked progress. Keep
  four stable summary cards; unavailable next-level estimates use a placeholder.
- Prefer full comma-separated EXP numbers where the component fits them; use K/M/B
  for genuinely compact spaces. Do not add fractional precision to approximate values.
  Percentage changes remain a fallback; conversion assumptions belong in tooltips.
- Keep useful completed-capture summaries dated, with their actual observed span.
  Chart values should be inspectable by pointer, keyboard and touch without exposing
  raw debugging details or hiding missing data behind zero.
- Recent pace may use net cumulative endpoint changes across missing captures,
  including their actual elapsed time. Invent no intermediate observations; retain
  independent valid intervals around unsafe boundaries. Keep chart gaps separate.
- Missing captures hold a dated last-observed rate, rather than implying zero gain.
  Expire old intervals by time and preserve the distinction from a current estimate.
- Keep a supported next-level duration as a dated, static historical estimate when
  live pace pauses; identify its window basis instead of clearing the card on OCR gaps.
- Twitch broadcast status and local capture health are separate facts. Unknown
  API status never means offline; an old reading never proves active capture.
- Favor game-like orange EXP bars on fixed time axes, with a secondary level-%
  chart. Missing coverage is unknown, never a zero bar or invented daily/session total.
- Call partial-coverage sums “EXP tracked”, with captured coverage in secondary
  detail. A rolling 24-hour view follows the real clock even when capture stops.
- Selected periods include all supported levels by default. Sum independent EXP
  intervals with each level's requirement; never sum percentage changes across
  levels. Offer a current-level-only filter without changing the time axis or 24h total.
- Tracked-EXP totals use one eligible-interval policy and one as-of clock for all
  nested lookbacks; a containing period cannot lose a shorter period's gains.
  Rates are separate estimates, never a source of accumulated EXP.
- Round ETA to the nearest minute. Retain days, hours and minutes where they fit,
  with full duration in the tooltip when compact space requires abbreviation.
- Numeric cards and EXP bars ease between accepted updates: 1.75 seconds on the leaderboard,
  3.5 seconds on Twitch player pages and overlays, 0.5 seconds on the local tracker and its pop-out. First values, character/level
  changes, unavailable values and reduced motion snap. ETA transitions between estimates;
  it never becomes a countdown. Charts and accounting use the original values.
- The current EXP label stays fully formatted with commas. A dated accepted level can
  supply a presentation-only estimate from an accepted percentage when its badge is covered;
  keep the estimate marker and abstain on conflicting levels or missing requirements.
- Celebrate corroborated level-ups and mark percentage resets. Leave transition
  gains unknown unless supported, and use the current level's remaining EXP for ETA.
- Reserve visible warnings for changes that affect interpretation: unresolved large
  jumps, connection problems, stale information and possible identity changes.
- Prefer a working on-screen prototype, then refine it with real use. Test actual
  persisted data and browser updates; avoid another research subsystem by default.

The public prototype remains local/read-only. Presentation estimates never enter
trusted Store accounting. Advanced retains technical evidence and historical views.

## Number tween verification (2026-12-08)

One shared `requestAnimationFrame` loop paints at most 30 times a second on Twitch views
(60 on the local tracker and its overlay), starts only
for changed values visible at the update, and stops when finished. Formatting skips
unchanged text; the frame loop does not read layout. Hidden tabs and reduced motion
finish immediately. The final target stays in the numeric label's accessible name.

Measured in headless Chromium on the development Windows desktop, with synchronized
3.5-second fictional updates, before shortening the leaderboard to 1.75 seconds
(50 loaded rows; viewport determines which ones animate):

| View | Visible rows | Animation callback, 95th percentile |
| --- | --- | --- |
| 500 × 160 stream overlay | — | 0.1 ms |
| 1200 × 900 list | 6 | 2.3 ms |
| 1200 × 1800 list | 16 | 5.0 ms |

These callback times include numeric formatting and DOM setters, not subsequent
layout and paint. Browser checks found no script errors across the player, list,
public overlays and local tracker/overlays, and full EXP labels fit at 320 px even
with a 13-character EXP value. A separate five-row update check recorded no layout
shift. Actual OBS capture/compositing and older mobile hardware remain untested.

The scenery icon also controls page number tweens and decorative animations; it is
available in About beside Close on mobile. An overlay builder without an explicit
animation choice follows page motion, while explicit On/Off and standalone overlay
URLs remain independent. The EXP table has a short reference-only About popup with
the same motion control.
