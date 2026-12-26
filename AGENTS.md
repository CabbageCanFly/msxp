# Working on this project

This is an independent MapleStory Classic EXP tracker proof of concept.
Keep modules small and explicit. Python, Pillow, Tesseract and SQLite are sufficient
until measurements establish a need for more infrastructure.

- Read README.md, the docs index (docs/README.md) and the relevant docs before changing
  acquisition or tracking assumptions; docs/legacy-readme.md keeps the detailed developer notes.
- `msxp` (src/exp_tracker/msxp.py) is the user-facing entry point: keep its commands, the README
  command table and `msxp help` in step when a tool's options or defaults change.
- Run `python -m pytest` after changes to Git-tracked code or code intended for commit
  to this repository. Report sample skips separately from passes. Changes confined to
  private, Git-ignored scripts do not require the full suite; run relevant self-checks
  or focused tests instead. Documentation-only changes do not require the suite.
  While editing, `python -m pytest --quick` leaves out the tests that took 1 s or more last time; it never
  replaces the full run before a commit. GitHub also runs every test without private data on each push.
- Reuse normal pytest temporary storage; do not accumulate a new permanent `--basetemp` per run.
  Remove disposable browser profiles after review. Preserve unique fixtures separately from generated output;
  see `docs/private-test-data.md` for verified recovery from the private test-data repository.
- Never hardcode expected sample readings in production code or infer character identity
  from level/EXP alone. Reject uncertain readings and preserve the last accepted state.
- Do not add screenshots, crops, credentials, databases or logs to Git. Samples are
  private fixtures; only generated synthetic fixtures may be committed. The one exception is
  `tests/data/digit-crops/`: crops showing only EXP digits or a level badge, never a name, face or chat.
- When a fix addresses a real-footage edge case and you have access to the private test-data
  repository, also add 2-3 of its frames there as regressions, using a shallow sparse clone and never
  a full one; follow docs/private-test-data.md#adding-new-private-test-data. Without access, skip this step.
- Use placeholders (`Streamer_A`, `CharA`) for real streamer logins and character names in
  Git-tracked files and commit messages; real names stay in private, ignored files.
- Keep OBS credentials on the streamer's machine and keep private administration separate
  from public, read-only overlay URLs. No disabling browser security to make capture work.
- No provisioning, purchases, publishing or pushing without explicit authorization.
- SSH access is limited to read-only, non-confidential files unless the user explicitly
  authorizes a specific remote action. Never start, stop or restart services, run cleanup,
  deploy, or change remote files/settings based on a question or implied permission.
- Use Conventional Commits for logical local milestones. Do not add frameworks or
  services to this feasibility milestone. Document measured and untested behavior separately.

## Destructive shell commands

For recursive deletion and anything else that can destroy files:

- Resolve the target to its canonical path and check that it exists and is inside the folder you mean
  to clean. Follow no links or junctions out of it.
- In Bash, quote paths and fail on empty variables: `"${DIR:?}/name"`, never `$DIR/name`. Leave only an
  intended glob outside the quotes (`"${DIR:?}"/*.png`) and put `--` before the paths. In PowerShell,
  check the variable is not empty and use `-LiteralPath`.
- List the exact targets first, preferably from a Bash array, then delete that same list.
- Keep deletion in its own command, never combined with commits, edits, notes or other work.
- If a safety warning flags a command, fix the cause. Do not retry it or ask for approval of the same command.
- If the scope is still unclear, ask before deleting.
