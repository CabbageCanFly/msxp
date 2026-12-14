# Documentation index

Start with the [README](../README.md) and `msxp help` for everyday use.
The README's [Potential updates](../README.md#potential-updates) is the single short TODO list.

Current runtime modules live under `src/exp_tracker/`; `tools/` contains standalone maintenance,
evaluation and development commands. See [production organization and migration](production-consolidation.md).

| Folder in `src/exp_tracker/` | Owns |
| --- | --- |
| `runtime/` | The capture coordinator, scheduling, one capture attempt, run logs and console reports |
| `ocr/` | HUD location, Tesseract and neural workers, EXP/level/name text recognition |
| `identity/` | Character names, automatic switching, level guards and jobs |
| `evidence/` | Decoding stored attempts, level/percentage interpretation, manual corrections, invalidations |
| `history/` | Card snapshots, rolling 24 h history, pace windows, player presentation, daily history |
| `storage/` | SQLite store and schema, roster, retention and operator CLIs that edit the database |
| `api/` | Read-only HTTP server, publisher and its cache, the private admin server |
| `twitch/` | Twitch authentication, live-status probes and Streamlink playback |

`msxp.py` (the `msxp` command), `alerts.py` and `legacy.py` (persisted compatibility names) stay at the top.

## How a reading reaches the screen

| When investigating | Start here | What crosses the boundary |
| --- | --- | --- |
| A stream is missing or late | `exp_tracker/msxp.py` launches `src/exp_tracker/runtime/coordinator.py`. In the split VPS installation the capture unit invokes the latter directly. `exp_tracker/runtime/capture_schedule.py` owns deadlines, worker completion and HUD backoff. `roster_runtime.Reconciler` applies database roster changes on that thread. `src/exp_tracker/runtime/run_writer.py` owns run logs, rotation rollback and committed identity-switch receipts. | Workers acquire and recognize frames. The coordinator owns the capture writer lease and commits completed attempts. Check the requested cadence, category status, missing-HUD backoff and worker timings before changing concurrency. |
| A digit, level or name looks wrong | `src/exp_tracker/runtime/capture.py` calls the video decoder, HUD locator and OCR workers. `src/exp_tracker/ocr/tesseract_worker.py` and `src/exp_tracker/ocr/neural_worker.py` are runtime processes. `exp_tracker/ocr/diagnostic_ocr.py` interprets raw EXP text and `neural_level.py` prepares and parses the level field. | Inspect the raw line, confidence, candidate, frame age and identity hold together. A strict numeric pair can still be wrong. Character attribution uses separate name evidence. |
| A reading appears in one view but not another | `diagnostics.py` persists diagnostic attempts and reconstructs observations. `diagnostic_evidence.py` and `diagnostic_percentage.py` govern eligibility. `store.py` owns streamers, characters, sessions and manual corrections. | Follow streamer, character, session, run and timestamp through the replay. Quarantine, invalidation and gaps can leave the last reading visible while pace or ETA becomes unavailable. |
| A card is stale or totals disagree | `rolling_history.py`, `pace_intervals.py` and `product.py` build the history and public values. `publisher.py` builds and projects the packets served by `server.py`. | The homepage is a compact projection. Its displayed reading has a timestamp. The detail response also includes the latest attempt, which may have produced no reading. |
| History changes after retention or restart | `retention.py` checkpoints eligible history and prunes in transactions. The API owns a separate disposable publication cache. `publication_cache.code_revision()` fingerprints backend Python and data. | Keep the tracking database and its ownership marker together. A code update can force cold publication. Restored cards carry their original computation and reading times. See [restart recovery](restart-recovery.md) and [retention](24h-retention.md). |
| An asset works on Pages but fails locally | `tools/export_pages.py` builds the static public site. The Python product routes in `server.py` serve shared templates with their own asset allowlists. `admin_server.py` serves the separate private administration interface. | `web/overlay-style.js` shares palette and URL validation between public and local overlays; their layout choices and defaults remain separate. Exercise both hosting paths when changing a shared page dependency. The browser overlay consumes public data and needs no admin credentials. |
| The personal tracker disagrees with a stream card | `web/local/app.js` owns the shared-window session. `reader.js` reads the HUD, `exp.js` evaluates progress, and pickup processing uses its own worker. `store.js` owns IndexedDB. | The browser computes and stores its own observations. The pop-out consumes local state. Saved Safari pixels exercise the readers and vendored WASM engine; interactive capture also depends on browser permission and window selection. |

Python package paths above are relative to `src/` or `src/exp_tracker/`. `legacy.py` keeps persisted coordinator identifiers and old diagnostic URL aliases;
current capture commands use `python -m exp_tracker.runtime.coordinator`. Existing installed
units require the [entry-point migration](production-consolidation.md#existing-vps-installations). The split service commands and ownership boundaries are in the
[VPS roster runbook](vps-roster-rollout.md) and [split-service guide](restart-recovery.md).
The archived investigations below record the workload and revision behind each measurement.

## Running a tracker

- [Commands reference](commands.md): options and details behind the README's command table
- [Database-managed streamers](database-streamer-roster.md) · [Admin and corrections](manual-exp-admin.md)
- [Twitch status keys](twitch-authentication.md) · [Twitch Turbo playback](twitch-turbo.md)
- [Multi-character profiles and History](multi-character-profiles.md)
- [Twitch username changes and profile merges](streamer-username-changes.md)
- [Personal tracker in the browser (`/local`)](local-tracker.md): share your game window, no install
- [Current demo](../README.md#quick-start) · [Real-data preview](product-preview.md)
- [Player List design: Streamers vs Characters, live-first order, paging](player-list-design.md)
- [Validated-level repair](level-floor-repair.md)

## Servers and deployment

- [VPS roster runbook](vps-roster-rollout.md) · [Separate API/capture services and restart recovery](restart-recovery.md)
- [Cloudflare Pages website](cloudflare-pages-deployment.md)
- [Retention and daily history](24h-retention.md) · [Timeout overrides](24h-retention.md#updating-the-historical-feature-and-resuming-a-paused-vps-timer)
- [Background publishing](background-publishing.md) · [Unattended capture reliability](unattended-capture-reliability.md)

## Capture and OCR

- [Reviewed I/l character names](reviewed-character-names.md): per-streamer identity exceptions and search aliases

- [Layout-first HUD recognition](layout-first-hud.md) · [Merged HP/MP labels in 720p HUDs](720p-hud-label-recovery.md)
- [Capture performance](capture-performance.md) · [Staggered capture and resident Tesseract](performance-integration.md)
- [Character-name OCR](character-name-ocr.md) · [Level badge digits](badge-digits.md)

## Tracking and EXP math

- [Level evidence](mvp-level-evidence.md) · [EXP/hour from endpoints](endpoint-exp-pace.md) · [Rolling windows across gaps](rolling-window-gaps.md)

## Website and player experience

- [Player experience principles](product-experience-principles.md) · [Background preview and asset sources](website-background.md)
- Performance: [homepage](homepage-performance.md), [incremental history](incremental-history.md),
  [card projection](card-projection.md), [character summaries](per-character-summary-cache.md),
  [ledger redesign (handoff)](ledger-redesign.md)

## Development

- [Private fixtures, recovery and disposable output](private-test-data.md) · [Parallel test audit](parallel-tests.md)
- Run `msxp test`; private sample tests skip when their inputs are absent. Use normal pytest temporary storage.

<details>
<summary>Research, experiments and past milestones</summary>

These notes preserve earlier measurements, commands and limits. Use the guides above for
current operation and the README TODO list for planned work.

Historical investigations retain their original measurements and commands. Retired implementations
are available in Git history; their commands may require the recorded revision. Current entry points
and intentional compatibility names are listed in the [migration guide](production-consolidation.md).

### Early plans and setup

- [Service proposal](design.md) · [Acquisition investigation](acquisition.md) · [Original feasibility results](results.md)
- [Historical agent sandbox notes](agent-setup.md) · [Legacy developer README](legacy-readme.md)
- [Original Ubuntu installation](vps-deployment.md) · [100-viewer readiness](vps-readiness.md)
- Earlier capture guides: [multi-stream alpha](multi-alpha.md), [single-stream alpha](local-alpha.md),
  [continuous mode](continuous-alpha.md), [JSON roster (retired)](streamer-roster.md),
  [adopting an existing tracker](existing-tracker-auto-adoption.md), [isolated character trial (retired)](local-live-character-trial.md)

### Capture and OCR research

- [Live capture trial](live-capture.md) · [OCR consolidation](ocr-consolidation.md) ·
  [OCR reliability](ocr-reliability.md) · [OCR to SQLite verification](ocr-sqlite-verification.md)
- [HUD localization performance](hud-localization-performance.md) · [Cached HUD regions](cached-hud-evaluation.md) ·
  [Hidden-HUD check](hidden-hud-check.md) ·
  [15-second cadence](production-cadence-evaluation.md) · [Retention/capture interference](retention-capture-interference.md)
- [Throughput architecture](throughput-architecture-research.md) · [Staggered-capture experiment](staggered-capture-experiment.md) ·
  [Resident-Tesseract evaluation](resident-tesseract-evaluation.md) · [Character-name review](character-name-ocr-review.md)
- [RapidOCR benchmark](rapidocr-benchmark.md) · [RapidOCR levels](rapidocr-level-evaluation.md)
- Shadow diagnostics: [capture](shadow-capture.md), [viewer](shadow-viewer.md), [blinded review](shadow-reliability-review.md),
  [neural level](shadow-neural-level.md), [first trial](test-shadow-diagnostic.md)

### OCR experiments and evaluations

- Recognition experiments: [adaptive HUD](adaptive-ocr.md), [level digits](level-digits.md),
  [EXP digits](exp-digits.md), [grayscale EXP](grayscale-ocr.md), [grayscale verification](grayscale-numeric-verification.md),
  [temporal RapidOCR](temporal-ocr.md), [native-pixel verification](pixel-verification.md)
- Evaluations: [cross-stream](cross-stream-evaluation.md), [blinded 24-frame](blinded-ocr-evaluation.md),
  [level-up](level-up-evaluation.md), [final level-up validation](final-levelup-validation.md),
  [EXP-derived levels](exp-derived-level-evaluation.md), [EXP consistency](exp-consistency.md),
  [label audit](ocr-label-audit.md), [timeline coverage](timeline-audit.md)
- Investigations: [obscured HUD](obscured-hud-investigation.md), [percentage-only and level 51](percentage-only-level51.md),
  [leading 1 in percentages](leading-percentage-recovery.md), [extended diagnostics](extended-diagnostics.md),
  [grammar diagnostics](grammar-progress-diagnostics.md), [grammar recovery](live-grammar-recovery.md)

### Tracking and history milestones

- Retired trusted path: [tracking engine](tracking.md), [accounting across gaps](accounting.md), [old OBS overlay and state API](overlay.md)
- Validity: [EXP validity and level policy](exp-validity-level-policy.md), [percentage quarantine](percentage-quarantine.md),
  [prompt level-ups](prompt-levelup-and-window-gaps.md), [stationary EXP after level-up](stationary-level-up.md),
  [numeric gaps and percentage recovery](numeric-gap-and-percentage-recovery.md)
- History and ETA: [numerical windows and ETA](numerical-windows-eta.md), [cross-level history](cross-level-history.md),
  [tracked-EXP consistency](tracked-exp-consistency.md), [historical EXP consistency](historical-exp-consistency.md),
  [pace through gaps](gap-level-resilience.md), [ETA and short gaps](eta-and-short-gap-followup.md),
  [EXP-derived level search](exp-inference-performance.md)

### Website milestones

- [Window statistics](statistics.md) · [Recent windows](recent-windows.md) · [Observed windows](observed-progress-windows.md) ·
  [Live updates](live-player-updates.md) · [Last-known levels](live-usability.md) ·
  [Responsive estimates](responsive-player-experience.md) · [Pace pooling](responsive-pace-pooling.md)
- [Companion statistics](gaming-companion-statistics.md) · [Rolling EXP history](rolling-exp-history.md) ·
  [Completed captures](historical-player-usability.md) · [Unreadable HUDs and Twitch status](hud-resilience-and-twitch-status.md)
- [Background-publishing review](background-publishing-review.md)

</details>
