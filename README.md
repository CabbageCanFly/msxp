# msxp: MapleStory Classic EXP tracker

msxp watches MapleStory Classic streams on Twitch, reads the EXP bar from the stream,
and turns it into a live leaderboard: EXP per hour, time to the next level, recent and daily history
and a stream overlay for OBS. It can run for free on your own computer
or a small server. **See it live: [msxp.pages.dev](https://msxp.pages.dev)**

**Why?** MapleStory Classic has no built-in EXP tracker, and Nexon offers no public API for
character data. So msxp reads the EXP bar from the stream video instead. Viewers just open the
website, and nobody installs anything on the streamer's side: msxp only watches the public stream.

**Why only Twitch?** YouTube often blocks automated viewers running on servers (the "Sign in to
confirm you're not a bot" check), which is how msxp watches streams. So YouTube streams can't be
tracked reliably for now.

A 1-minute demo of the site: https://www.youtube.com/watch?v=K_PUYS978gM

![msxp leaderboard showing player levels, EXP progress and recent EXP per hour](docs/images/leaderboard.png)

*Leaderboard with player levels, EXP progress and recent EXP/hour.*

---

## Track your own EXP, no install

Open **[msxp.pages.dev/local](https://msxp.pages.dev/local)** in a desktop browser (Chrome, Edge, Brave, Opera or Safari; not Firefox), click
**Start tracking** and share your MapleStory window. Your browser reads the EXP bar every second
and keeps the history on your computer; nothing is uploaded. A pop-out overlay can be captured in
OBS with Window Capture. Details and limits: [personal tracker](docs/local-tracker.md).

## Try it in 5 minutes

You need **[Python 3.11 or newer](https://www.python.org/downloads/)** (on Windows, tick
"Add python.exe to PATH" in the installer) and **[Git](https://git-scm.com/downloads)**.

```sh
git clone https://github.com/CabbageCanFly/msxp.git
cd msxp
```

| Windows (PowerShell) | macOS / Linux |
| --- | --- |
| `.\msxp install` | `./msxp install` |
| `.\msxp demo` | `./msxp demo` |

`install` sets everything up and tells you if anything is still missing. `demo` opens your
browser on a leaderboard with made-up players.

**Ctrl+C** is your best friend for stopping things in the terminal.

> Below, commands are written as `msxp ...`. Type `.\msxp ...` on Windows or `./msxp ...` on
> macOS/Linux, from the project folder.

## Track real streams

1. **Check your setup:** `msxp doctor`. Fix anything marked `[!!]`; it prints the exact command.
   Capturing needs **Tesseract** and **FFmpeg** besides Python.
2. **Create your tracker:** `msxp setup` (once).
3. **Add a streamer:** `msxp admin` opens the admin page. Choose **Add streamer**, type their
   Twitch name, select **Enable tracking**, then
   **Confirm settings**.
4. **Start tracking:** `msxp tracker`. Keep it running; your leaderboard is at
   <http://127.0.0.1:8765/>. Characters are recognized from the name shown in game, and readings
   appear while the streamer is live and playing MapleStory Classic.
5. **Add the overlay to OBS:** open the streamer's page on your leaderboard, pick a style under
   the overlay builder, click **Copy URL**, and follow **How do I add this to OBS?** right there.

For streamers who showcase viewers, Configure can disable **Allow automatic discovery of
new characters** while keeping automatic switching between saved characters enabled
([details](docs/database-streamer-roster.md)).

Want the leaderboard to show who is live? Add free Twitch app keys to `.env` ([settings](#settings-and-secrets)).
With those keys, continuous tracking also checks live status and category about once a minute,
skipping playback while a stream is confirmed offline or outside MapleStory. Unknown or expired
status allows capture. `--any-category` permits other live categories while still skipping offline streams.
At startup, tracking waits up to five seconds for the first batch status check before starting
captures. Larger rosters use batches of 100 channels (250 channels take three requests);
the five-second wait covers the whole roster. A slow check continues in the background.
The website keeps the last confirmed online/offline status and stream uptime during refreshes.
Capture status remains valid for two minutes, overlapping the normal one-minute refresh;
if checks keep failing beyond that, playback checks resume while the display keeps its last result.

Tracker captures decode normally to avoid keyframe-only buffering delays before the first picture.
The separate continuous-capture research tool keeps its keyframe-only default.

For lower OCR CPU usage, `msxp tracker --resident-tesseract` uses isolated, reused
Tesseract workers with layout-first HUD recognition and full-frame OCR fallback.
Existing VPS roster services already enable it. See [results and rollback](docs/layout-first-hud.md).
Adding `--hud-cache-seconds 300` reads each stream near its last full-frame HUD and rescans the
whole frame at least every 300 seconds and on any doubt; it is opt-in
([measurements](docs/capture-performance.md#region-cache-with-layout-first-scans-2026-11)).
Every capture also logs a cheap check of the stream's last HUD spot; `--skip-hidden-hud` skips the
full search while that spot clearly shows no HUD, except the 1st and every 5th such capture
([hidden-HUD check](docs/hidden-hud-check.md)).

![Player profile showing recent pace, next-level estimates and EXP history](docs/images/player-profile.png)

*Player profile with recent pace, next-level estimates and EXP history.*

![Stream overlay builder showing settings, preview and Copy URL button](docs/images/overlay-builder.png)

*Overlay settings, preview and URL for an OBS Browser Source.*

## Commands

| Command | What it does |
| --- | --- |
| `msxp install` | Installs the Python packages and the OCR engine, then checks your setup |
| `msxp doctor` | Shows what is installed, missing or misconfigured, with the fix (alias `diag`) |
| `msxp demo` | The website with fictional players; nothing else needed |
| `msxp setup` | Creates your tracker database |
| `msxp admin` | Add streamers, start or pause tracking |
| `msxp streamer add LOGIN` | Add a streamer with the admin defaults and tracking enabled |
| `msxp streamer disable LOGIN` | Disable tracking without deleting history or changing visibility |
| `msxp streamer hide LOGIN` | Hide a streamer from public views without changing tracking |
| `msxp streamer 1440p LOGIN` | Capture 1440p when the channel offers it, read at 1080p (`--off` to stop; needs the playback token) |
| `msxp streamer merge OLD --into NEW` | Preview a username change; [merge guide](docs/streamer-username-changes.md) |
| `msxp tracker` | Captures the streams and serves your leaderboard |
| `msxp api` | Only the website, from an existing database, without capturing |
| `msxp dashboard` | Operator view: every capture's details per streamer, read-only (`msxp tracker` includes it at `/dev/streams`) |
| `msxp health` | Missed captures in the last hour, and why |
| `msxp cleanup` | Keeps only the last 24 hours of raw readings (`--apply` to actually delete) |
| `msxp alert` | Discord message when a live stream is stuck; `streamer LOGIN min MINUTES` sets its wait (`default` resets); `test`, `--dry-run`, `--watch`; server `on`, `status`, `off`, `remove` ([alerts](docs/vps-deployment.md#stuck-stream-alerts)) |
| `msxp test` | Runs the test suite |
| `msxp test-data` | Downloads only the required private test files; `--check` verifies installed files |
| `msxp where` | Where your settings, database, logs and backups are |
| `msxp logs` | Follow or browse logs; filter by time or text (on a server: `tracker`, `api`, `cleanup` or `alert`) |
| `msxp sql` | Open the configured database in a read-only SQLite shell; optionally supply a quoted SQL query |
| `msxp server ...` | Runs any command on your server over SSH (see [Put it online](#put-it-online)) |
| `msxp help` | This list, plus where your settings live |

In a `git worktree` without its own `.venv`, msxp uses the main checkout's Python and OCR
environments (`msxp where` shows which) while still running the worktree's code.

Tool wrappers print the command they run and pass extra options to their underlying project tool
(for example `msxp tracker --check` only checks, without capturing). Logs and SQL use the options below.

Private regression inputs are optional for running the tracker. Maintainers with access to the private
test-data repository can run `msxp test-data`, then `msxp test`. Only missing required files are downloaded
and checked; the full research archive and a permanent data-repo clone are not kept locally.
See [private test data](docs/private-test-data.md) for recovery details.

With Node.js 18 or newer installed, `msxp test` also runs the browser tracker's synthetic
checks and the restored Safari capture replays. These checks skip when Node.js is absent. The
replays use the page's own bundled OCR engine, so they give the browser's results on any machine.

### Manage streamers without a browser

For a Twitch username change, `msxp streamer merge Streamer_A --into Streamer_B`
previews a merge into the already-tracked current profile. Apply requires a new
backup file and explicitly verified mappings for duplicate characters; see
[username changes](docs/streamer-username-changes.md) for supported histories and commands.

```bash
msxp streamer add Streamer_A
msxp streamer disable Streamer_A
msxp streamer hide Streamer_A
msxp streamer 1440p Streamer_A        # opt in; add --off to revert
# From your computer, run the same commands on the server:
msxp server streamer add Streamer_A
msxp server streamer disable Streamer_A
msxp server streamer hide Streamer_A
```

Running `add` enables tracking,
public visibility, automatic character recognition and experimental neural level recognition,
with the admin form's usual capture defaults (20-second interval, best quality, no saved crops).
Use a Twitch login, not a URL. An existing roster entry is refused rather than overwritten.

These commands save immediately, print the database path and resulting tracking/visibility,
and record an audit event. Add `--reason "..."` to supply your own audit reason, or `--db PATH`
to override the configured database. They require an initialized database roster (`msxp setup`
for a new tracker; [bootstrap guide](docs/database-streamer-roster.md) for an existing JSON tracker).
The running coordinator picks up changes after any in-flight capture finishes; no browser,
admin server or service restart is required. Hide does not pause capture; use both commands
if you want a streamer hidden and paused. Use the admin page to resume tracking or restore visibility.

### Search and browse server logs

```bash
msxp logs tracker --browse
msxp logs tracker --since "14 hours ago" --until "10 hours ago" --search "Streamer_A" --browse
msxp logs tracker --search "error" --lines 100
```

`--search` (alias `--grep`) matches a literal piece of text, ignoring case; punctuation is not a regular
expression. `--since` and `--until` accept relative times or dates such as `"2026-10-23 08:00:00"`.
Dates without a timezone use the server's local timezone. Time filters show history and exit;
add `--browse` for the scrollable journal viewer, or `--follow` to keep waiting for new entries.
Inside the viewer: `/text` then Enter searches, `n` finds the next match, `g`/`G` jump to the
top/bottom, and `q` quits. Left/right arrows scroll long lines.

Without time filters or `--browse`, logs start with the latest **50 entries**, then
follow new ones. `--lines 500` changes that initial count; `--no-follow` prints it and exits.
Time filters and `--browse` default to **all retained matching entries**; `--lines N` limits them,
and `--lines all` explicitly requests everything. History still depends on the server's journal retention.
When searching with a finite line count, historical results appear newest first. Live search filters
the initial recent-entry window and subsequent new entries; use `--lines all` to search all history.
Filtering and browsing require the systemd journal; local JSONL fallback only prints the newest operator
log's last `--lines` entries. It does not follow new entries.

From your PC, prefix the same command with `server`:

```bash
msxp server logs tracker --since "14 hours ago" --until "10 hours ago" --search "Streamer_A" --browse
```

### Query the database read-only

```bash
msxp sql
msxp sql "SELECT id, login FROM streamers;"
msxp sql --db /path/to/another-existing.sqlite3
msxp server sql
msxp server sql "SELECT id, login FROM streamers;"
```

The shell prints the database path, then accepts SQL ending in `;`. `.tables` lists tables,
`.schema diagnostic_attempts` shows a table's columns, and `.quit` exits. It opens the configured
database read-only, never creates a missing database, and uses SQLite safe mode to block opening
other files, attaching databases or running shell commands. User SQLite startup scripts are skipped.
Use the admin portal for corrections. This uses the existing `sqlite3` program (already installed
by the Ubuntu deployment installer); the wrapper explains how to install it if missing.

`msxp server sql` uses normal SSH authentication: you may be asked for your SSH password,
key passphrase or sudo password depending on your server setup. It needs no separate database password.

## Settings and secrets

Everything personal lives in **`.env`** in the project folder. `msxp install` creates it from
[`.env.example`](.env.example). Git ignores it, so it is never committed.

| Setting | Default | Meaning |
| --- | --- | --- |
| `MSXP_DATABASE` | `private/msxp/tracker.sqlite3` | Your tracker database |
| `MSXP_PORT` | `8765` | Your leaderboard website |
| `MSXP_ADMIN_PORT` | `8766` | The admin page (only reachable from your computer) |
| `MSXP_DASHBOARD_PORT` | `8767` | The operator dashboard (only reachable from your computer) |
| `MSXP_WORKERS` | `2` | Streams captured at the same time |
| `MSXP_PRELOAD_STREAMLINK` | `auto` | Preload imports on Linux for network capture; `0` disables, `1` explicitly enables |
| `MSXP_SERVER` | none | Your server's SSH login, for `msxp server` (e.g. `root@203.0.113.7`) |
| `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET` | none | Optional. Shows who is live. Create a free app at [dev.twitch.tv/console/apps](https://dev.twitch.tv/console/apps) |

Your data stays in the ignored `private/` folder. Keys never appear on the website or in overlay links.

Linux network capture preloads Streamlink imports automatically. Each capture still
opens and closes a fresh playback connection with the same settings. Windows, macOS,
local videos and historical replay keep ordinary startup. To disable preloading, set
`MSXP_PRELOAD_STREAMLINK=0` in `.env` (or `/etc/msxp/msxp.env` on the VPS) and restart
the tracker, or pass `--no-preload-streamlink` to `msxp tracker`. Remove that override
or set `auto` to restore the default. Automatic mode falls back to ordinary startup
if the preload check fails. See [capture performance](docs/capture-performance.md).

## Put it online

The live site runs the tracker on a small Ubuntu server, around the clock, and the website on
Cloudflare Pages. To set one up, start with [`deploy/install-ubuntu.sh`](deploy/install-ubuntu.sh)
and the [server guide](docs/vps-deployment.md). On the server, the project lives in `/opt/msxp/app`,
runs as the `msxp` user, and keeps its settings in `/etc/msxp/` (msxp reads them there too).
The wrapper reads `split.env`, then `roster.env`, then `msxp.env`; environment variables and the
project's `.env` override these files. Check `msxp where` or the path printed by `msxp sql` if unsure.

**Manage it from your own computer.** Put your server's SSH login in your local `.env`
(`MSXP_SERVER=root@203.0.113.7`), then:

| From your computer | What it does |
| --- | --- |
| `msxp server admin` | Opens the server's admin page in your browser through a private SSH tunnel; Ctrl+C closes it |
| `msxp server logs` | Follows the server's logs (`msxp server logs api` for just the website) |
| `msxp server sql` | Opens an interactive read-only SQLite shell on the server's configured database |
| `msxp server health` | Missed captures on the server in the last hour |
| `msxp server where` | Where everything lives on the server |
| `msxp server dashboard` | Opens the server's operator dashboard the same way; Ctrl+C closes it |
| `msxp server doctor` | Checks the server's setup |

The admin page and dashboard are never exposed to the internet: they only listen on the server
itself, and the tunnel brings them to your computer. The dashboard adds some CPU load while it is open.
For server updates, use the [separate API/capture service guide](docs/restart-recovery.md) and
[retention instructions](docs/24h-retention.md#updating-the-historical-feature-and-resuming-a-paused-vps-timer).
Restart only the services affected by the change. The [docs index](docs/README.md) lists the deeper guides.

## When something is off

- **`msxp` is not recognized:** run it from the project folder as `.\msxp` (Windows) or `./msxp`.
- **Tesseract or FFmpeg not found right after installing:** open a new terminal so it sees them.
- **"Port ... is in use":** it is probably already running. Or pick another port in `.env`.
- **A streamer shows no EXP:** they must be live *in the MapleStory Classic category* with the
  game's EXP bar visible. `msxp health` shows what each capture saw.
- **"Loading EXP…" right after a restart:** the website rebuilds every page; give it a few minutes.

## Next improvements

- [ ] Improve admin dashboard view ui
- [x] Add an adjustable ETA to next level based on user input EXP rate (level planner on the Next level card)
- [ ] Display EXP % per hour somewhere without cluttering the leaderboard page / profile page too much
- [ ] Add site-wide player stats: average level, class/job counts, EXP and daily rates by class and level range; explore Twitch streamer stats
- [ ] `/local`: session recap (time, EXP, levels, mesos, top drops, deaths), built from saved readings so a closed tab still has one
- [ ] `/local` bonus: item sell prices for "mesos/hour including drops" (maplestory.io rebuild or our own client extraction)
- [ ] `/local` bonus: potions used per hour from the quick-slot count (low priority; error-prone)
- [ ] `/local` pickups: combine brightness over calm frames for fog; confirm an amount only when samples agree
- [ ] `/local`: check for a memory leak: one untouched tracking tab on the normal page (no `?debug`) for 1-2 hours with Chrome's memory logged (a `?debug` session rose ~1.5-3 MB a minute; the debug log is now capped)
- [ ] Revisit deferred OCR work: [obscured LV labels and localization timeouts](docs/stationary-level-up.md#todo-deferred-obscured-lv-labels-and-localization-timeouts)

## How it works

At each stream's configured interval: grab one video frame with Streamlink and FFmpeg, find the game's
status bar, read the level badge with a small learned digit model (Tesseract when it is unsure) and
EXP with RapidOCR, and accept the reading only when the
numbers pass its checks. Readings go into SQLite, and a read-only web server turns them into the
leaderboard, history charts and overlays. When a reading is uncertain, msxp rejects it and keeps
the last good one rather than guessing. The [docs index](docs/README.md) covers the design, accuracy tests and operations;
the previous, longer README is [here](docs/legacy-readme.md).

## Credits and license

MIT licensed ([LICENSE](LICENSE)). A non-commercial fan project, **not affiliated with Nexon**.

The Sleepywood and Kerning City backgrounds (`src/exp_tracker/web/sleepywood*.webp`, `kerning*.webp`)
and the monster sprites in `src/exp_tracker/web/mobs/` are MapleStory artwork © Nexon, rendered from
game data by [maplestory.io](https://maplestory.io) (GMS v55 and v83). The Forgotten Hollow background
(`forgotten-hollow.webp`) is a MapleStory Classic World map © Nexon, rendered by maplestory.io (MCW 1.2) over
its own backdrop layers decoded from the Classic World client; the Slime is the animated WebP
from [meowdb.com](https://meowdb.com/msclassic/es/monsters/7). The job icons in `src/exp_tracker/web/jobs/`
are MapleStory Classic skill icons © Nexon, from the official
[Classic World class pages](https://www.nexon.com/maplestory/game/mscw/classes-and-jobs); the class badges in
`src/exp_tracker/web/classes/` are Nexon's old website job icons (`nxcache.nexon.net/maplestory/img/icons/`).
They only decorate the website.
Details: [website background sources](docs/website-background.md).
