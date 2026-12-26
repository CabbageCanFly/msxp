# Commands reference

Details for the commands in the [README's command table](../README.md#commands). Commands are
written as `msxp ...`; run `.\msxp ...` on Windows or `./msxp ...` on macOS/Linux, from the
project folder. `msxp help` prints the same list with the settings locations.

Tool wrappers print the command they run and pass extra options to the underlying project tool
(for example, `msxp tracker --check` only checks, without capturing). In a `git worktree` without
its own `.venv`, msxp uses the main checkout's Python and OCR environments (`msxp where` shows
which) while running the worktree's code.

## Twitch live status

`TWITCH_CLIENT_ID` and `TWITCH_CLIENT_SECRET` in `.env` are the client ID and secret of one Twitch
application, created free at [dev.twitch.tv/console/apps](https://dev.twitch.tv/console/apps).
With them, the leaderboard shows who is live, and continuous tracking checks live status and
category about once a minute, skipping playback while a stream is confirmed offline or outside
MapleStory. Unknown or expired status allows capture. `--any-category` permits other live
categories while still skipping offline streams.

At startup, tracking waits up to five seconds for the first status check before starting captures.
Larger rosters are checked in batches of 100 channels (250 channels take three requests); the
five-second wait covers the whole roster, and a slow check continues in the background. The
website keeps the last confirmed online/offline status and stream uptime during refreshes. Capture
status stays valid for two minutes, overlapping the one-minute refresh; if checks keep failing
beyond that, playback checks resume while the display keeps its last result.

## Capture options

Tracker captures decode normally, avoiding keyframe-only buffering delays before the first picture.
The separate continuous-capture research tool keeps its keyframe-only default.

`msxp tracker --resident-tesseract` lowers OCR CPU use with isolated, reused Tesseract workers,
layout-first HUD recognition and a full-frame OCR fallback. The VPS roster services enable it.
See [results and rollback](layout-first-hud.md). Adding `--hud-cache-seconds 300` reads each stream
near its last full-frame HUD position and rescans the whole frame at least every 300 seconds and on
any doubt; it is opt-in ([measurements](capture-performance.md#region-cache-with-layout-first-scans-2026-11)).

Linux network capture preloads Streamlink imports automatically. Each capture still opens and
closes a fresh playback connection with the same settings. Windows, macOS, local videos and
historical replay keep ordinary startup. To disable preloading, set `MSXP_PRELOAD_STREAMLINK=0` in
`.env` (or `/etc/msxp/msxp.env` on the VPS) and restart the tracker, or pass
`--no-preload-streamlink` to `msxp tracker`; remove the override or set `auto` to restore the
default. Automatic mode falls back to ordinary startup if the preload check fails. See
[capture performance](capture-performance.md).

## Manage streamers without a browser

```bash
msxp streamer add Streamer_A
msxp streamer disable Streamer_A
msxp streamer hide Streamer_A
msxp streamer 1440p Streamer_A        # opt in; add --off to revert
# The same commands on the server, run from a local computer:
msxp server streamer add Streamer_A
msxp server streamer disable Streamer_A
msxp server streamer hide Streamer_A
```

`add` enables tracking, public visibility, automatic character recognition and experimental
neural level recognition, with the admin form's capture defaults (20-second interval, best quality,
no saved crops). It takes a Twitch login, not a URL, and refuses an existing roster entry rather
than overwriting it.

These commands save immediately, print the database path and the resulting tracking and visibility,
and record an audit event. `--reason "..."` sets the audit reason and `--db PATH` overrides the
configured database. They require an initialized database roster (`msxp setup` for a new tracker;
the [bootstrap guide](database-streamer-roster.md) for an existing JSON tracker). The running
coordinator picks up changes after any in-flight capture finishes; no browser, admin server or
service restart is needed. Hide does not pause capture; hiding and pausing a streamer takes both
commands. Resuming tracking and restoring visibility are done on the admin page.

For streamers who showcase viewers, the admin page's Configure can turn off **Allow automatic
discovery of new characters** while keeping automatic switching between saved characters
([details](database-streamer-roster.md)).

For a Twitch username change, `msxp streamer rename Streamer_A --into Streamer_B` previews renaming
the profile in place; `--apply --backup NEW_FILE` applies it. If the new username was already tracked
separately, `msxp streamer merge` combines the two profiles instead; see [username changes](streamer-username-changes.md).

`msxp twitch-renames` reports saved-ID login changes and shows current login matches for unbound profiles.
Use `--bind-current` after reviewing the matches or `--bind LOGIN TWITCH_ID` for a verified account.
`--apply` runs one pass and applies clean renames. `msxp tracker --twitch-renames report` checks in the
background, and `--twitch-renames apply` opts into automatic updates. [Setup and limits](streamer-username-changes.md#automatic-detection).

## Search and browse logs

```bash
msxp logs tracker --browse
msxp logs tracker --since "14 hours ago" --until "10 hours ago" --search "Streamer_A" --browse
msxp logs tracker --search "error" --lines 100
msxp server logs tracker --since "14 hours ago" --search "Streamer_A" --browse   # on the server
```

`--search` (alias `--grep`) matches literal text, ignoring case; punctuation is not a regular
expression. `--since` and `--until` accept relative times or dates such as `"2026-10-23 08:00:00"`;
dates without a timezone use the server's local timezone. Time filters show history and exit;
`--browse` opens the scrollable journal viewer, and `--follow` keeps waiting for new entries. In the
viewer, `/text` then Enter searches, `n` finds the next match, `g`/`G` jump to the top/bottom, `q`
quits, and the left/right arrows scroll long lines.

Without time filters or `--browse`, logs start with the latest 50 entries, then follow new ones.
`--lines 500` changes that count; `--no-follow` prints it and exits. Time filters and `--browse`
default to all retained matching entries; `--lines N` limits them and `--lines all` requests
everything. History depends on the server's journal retention. With a finite line count, historical
results appear newest first. Live search filters the initial recent entries and later new ones;
`--lines all` searches all history. Filtering and browsing need the systemd journal; the local JSONL
fallback only prints the newest operator log's last `--lines` entries and does not follow.

## Query the database read-only

```bash
msxp sql
msxp sql "SELECT id, login FROM streamers;"
msxp sql --db /path/to/another-existing.sqlite3
msxp server sql
msxp server sql "SELECT id, login FROM streamers;"
```

The shell prints the database path, then accepts SQL ending in `;`. `.tables` lists tables,
`.schema diagnostic_attempts` shows a table's columns, and `.quit` exits. It opens the configured
database read-only, never creates a missing database, and uses SQLite safe mode, which blocks
opening other files, attaching databases and running shell commands. User SQLite startup scripts
are skipped. Corrections are made in the admin page. It uses the existing `sqlite3` program
(installed by the Ubuntu deployment installer); the wrapper explains how to install it if missing.

`msxp server sql` uses normal SSH authentication. Depending on how the server is set up, it may
prompt for an SSH password, a key passphrase or a sudo password. No separate database password exists.

## Server settings and updates

On the server, the project is in `/opt/msxp/app`, runs as the `msxp` user, and keeps its settings in
`/etc/msxp/`. The wrapper reads `split.env`, then `roster.env`, then `msxp.env`; environment
variables and the project's `.env` override these files. `msxp where`, or the path printed by
`msxp sql`, shows which files are in use.

The admin page and dashboard only listen on the server itself; `msxp server admin` and
`msxp server dashboard` reach them through an SSH tunnel. The dashboard adds some CPU load while open.

For updates, see the [API and capture services guide](restart-recovery.md) and the
[retention instructions](24h-retention.md#updating-the-historical-feature-and-resuming-a-paused-vps-timer),
and restart only the services the change affects. Installations still using the former
`tools/multi_alpha.py` launcher need the [production-module migration](production-consolidation.md)
before capture restarts.

## Tests and private test data

`msxp test` runs the test suite. `msxp test --quick` leaves out the tests that took 1 second or more the
last time they ran on this PC, for quick checks while making changes; run the full suite before a commit.
The first run on a new checkout has no saved timings yet, so it runs everything.

With Node.js 18 or newer installed, it also runs the browser
tracker's synthetic checks and the restored Safari capture replays, which skip when Node.js is
absent. The replays use the page's own bundled OCR engine, so they give the browser's results on
any machine.

Private regression inputs are optional for running the tracker. Maintainers with access to the
private test-data repository can run `msxp test-data`, then `msxp test`. Only missing required files
are downloaded and checked; the full research archive and a permanent data-repository clone are not
kept locally. See [private test data](private-test-data.md) for recovery details.
