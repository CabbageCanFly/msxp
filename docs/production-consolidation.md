# Production organization and migration

The capture application now lives in `src/exp_tracker/`. `msxp` remains its user-facing entry point;
its commands and database defaults are unchanged. `tools/` contains standalone maintenance,
fixture, benchmark, evaluation and browser-test utilities. Production imports do not depend on it.

## Current entry points

| Previous invocation | Current invocation |
| --- | --- |
| `python tools/multi_alpha.py ...` | `python -m exp_tracker.runtime.coordinator ...` (normally `msxp tracker`) |
| `python tools/shadow_capture.py ...` | `python -m exp_tracker.runtime.capture ...` (bounded capture evidence) |
| `python tools/character_name_ocr.py ...` | `python tools/evaluate_character_names.py ...` |
| `python tools/adaptive_hud.py ... --bank ...` | `python tools/evaluate_profile_hud.py ... --bank ...` |
| `python tools/local_alpha.py ...` | `msxp setup`, add one streamer, then `msxp tracker` |
| `/dev/shadow`, `--shadow-log` | `/dev/log`, `--diagnostic-log`; previous HTTP paths and flag remain aliases |

The separate static `/demo/leaderboard` and its JavaScript were retired. `msxp demo` uses the actual
current product with disposable synthetic history. The former grammar/strict-percentage experiment
(`grammar_recovery`, `percentage_progress`, `evaluate_shadow_grammar`) is retired. Current grammar
and accounting implementations retain their production regressions. Findings remain in the research
documents; original source is available in Git at `bf0ac51`. No executable archive was added.

## Responsibility boundaries

- `coordinator`: startup, roster and worker wiring; `capture_schedule`: deadlines and completion.
- `capture`: acquisition and recognition evidence; `capture_identity` and `name_ocr`: ownership evidence.
- `hud_locator` and `hud_layout`: HUD location and native layout recognition.
- `neural_worker`, `ocr_protocol`, `tesseract_worker`: bounded isolated OCR processes. All neural
  callers use the same field-crop packet; EXP-only requests carry an empty level field.
- `run_writer`: logs, committed identity switches and rotation rollback; `capture_report`: console output.
- `diagnostic_log`, `diagnostic_types`, `exp_grammar`: sanitized evidence decoding and grammar.
- `web/diagnostics.*`: private operator viewer. It remains excluded from public-only serving and Pages.

## Database versions

Read-only opens (`msxp api`, the dashboard, retention dry runs, admin inspection) require schema 10
or 11. Any writer (`msxp tracker`, `msxp setup`, `msxp admin`) still migrates older databases
automatically; an older read-only open says to do that once. Production is already at schema 10/11.

## Existing VPS installations

Do not deploy this source while leaving `ExecStart` or `ExecStartPre` pointing to deleted scripts.
Before the next approved restart, update every installed tracker unit/drop-in using the checked-in
`deploy/msxp-tracker.service`, roster override and capture-only override as applicable. Both start
and preflight commands must use `.venv/bin/python -m exp_tracker.runtime.coordinator`. Preserve the current
roster, environment files, worker count, cadence, ownership markers and split API/capture settings.
The service's existing editable installation resolves the package from `/opt/msxp/app/src`; verify
that import before restarting. Reload systemd only as part of the approved deployment procedure.

This relocation affects imports in both capture and API processes. Plan an approved restart of
both after source and unit commands are updated together; the API command itself stays unchanged.
Avoid leaving an old API process serving against newly replaced source files and cache fingerprints.

Rebuild the Pages export from this same source revision. Existing persisted publication caches
may be recomputed because the backend code fingerprint changes. No database migration, history
rewrite, credential transfer or ownership-marker rename is required. No live service settings were
changed during this consolidation.

## Intentional compatibility names

`legacy.py` isolates the stored application ID `multi_alpha_v1`, `.multi-alpha.json` marker suffix,
existing log/database default locations and old diagnostic URL aliases. Keeping the log root lets
retention continue to cover existing captures. Persisted payload keys such as `experimental_level`,
`experimental_neural_level`, policy version strings and private manifests retain their meaning and
bytes. The capture CLI offers `--neural-level` while accepting `--experimental-neural-level`.
JSON assignments remain the local-video development harness; live tracking uses the database roster.
The preview-first adoption and roster bootstrap remain for existing databases.
Historical reports below the documentation index's research section are evidence, not current setup
instructions; use their recorded Git revision when reproducing a retired implementation.
