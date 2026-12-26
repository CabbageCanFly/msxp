# msxp: MapleStory Classic EXP tracker

msxp reads the level and EXP numbers shown in the game's HUD on MapleStory Classic Twitch streams
and publishes a leaderboard:
EXP per hour, time to the next level, recent and daily history, and stream overlays for OBS.
It runs on a desktop computer or a small server.
Live site: [msxp.pages.dev](https://msxp.pages.dev) · [1-minute demo video](https://www.youtube.com/watch?v=K_PUYS978gM)

[MapleStory Classic EXP table](https://msxp.pages.dev/exp-table): EXP needed for levels 1–100,
cumulative totals and a level planner, using the game client's own formula.

MapleStory Classic has no built-in EXP tracker, and Nexon offers no public API for character data,
so msxp reads these numbers from the stream video. Nothing is installed on the streamer's side; msxp
only watches the public stream. Only Twitch is supported: YouTube often blocks automated viewers
on servers, so YouTube streams cannot be tracked reliably.

![msxp leaderboard showing player levels, EXP progress and recent EXP per hour](docs/images/leaderboard.png)

*Leaderboard with player levels, EXP progress and recent EXP/hour.*

## How it works

At each stream's configured interval, msxp grabs one video frame with Streamlink and FFmpeg, finds
the game's HUD, reads the level badge with a small learned digit model (Tesseract when it is
unsure) and the EXP with RapidOCR, and accepts the reading only when the numbers pass its checks.
An uncertain reading is rejected and the last good one is kept. Readings are stored in SQLite, and a
read-only web server turns them into the leaderboard, history charts and overlays.
The [docs index](docs/README.md) covers the design, accuracy tests and operations;
the previous, longer README is [here](docs/legacy-readme.md).

The main pages can be added to your home screen: use **Install app / Add to Home screen**
in Android Chrome, or **Share → Add to Home Screen** in iPhone/iPad Safari. The installed
app opens the player list and includes links to the local tracker and EXP table.
[Icons, installation details and platform limits](docs/cloudflare-pages-deployment.md#home-screen-installation).

## Browser tracker (no install)

[msxp.pages.dev/local](https://msxp.pages.dev/local) tracks a player's own game in the browser,
without a server or the steps below. After **Start tracking**, it reads the level and EXP numbers in the
shared MapleStory window every second and keeps the history on that computer; nothing is uploaded.
Desktop Chrome, Edge, Brave, Opera and Safari (not Firefox). A pop-out overlay can be added to OBS
with Window Capture. [Details and limits](docs/local-tracker.md).

## Quick start

Requires [Python 3.11 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads).
`msxp install` creates the project's own environment (`.venv`) from that Python.

```sh
git clone https://github.com/CabbageCanFly/msxp.git
cd msxp
```

| Windows (PowerShell) | macOS / Linux |
| --- | --- |
| `.\msxp install` | `./msxp install` |
| `.\msxp demo` | `./msxp demo` |

`install` installs the dependencies and reports anything missing. `demo` opens a leaderboard of
fictional players in the browser.

Commands below are written as `msxp ...`: run `.\msxp ...` on Windows or `./msxp ...` on
macOS/Linux, from the project folder. Ctrl+C stops most commands.

## Tracking streams

1. `msxp doctor` checks the setup and prints the fix for anything marked `[!!]`. Capture also
   needs **Tesseract** and **FFmpeg**.
2. `msxp setup` creates the tracker database (once).
3. `msxp admin` opens the admin page: **Add streamer**, enter the Twitch name, select
   **Enable tracking**, then **Confirm settings**.
4. `msxp tracker` captures the streams and serves the leaderboard at <http://127.0.0.1:8765/>.
   Characters are recognized from the in-game name. Readings appear while the streamer is live and
   playing MapleStory Classic.
5. For an OBS overlay, open the streamer's page, choose a style in the overlay builder, click
   **Copy URL**, and follow **How do I add this to OBS?** on that page.

Showing who is live requires a Twitch application's client ID and secret in `.env`
(see [Settings](#settings)). With them, tracking also skips streams that are offline or outside
MapleStory. Capture options and details: [commands reference](docs/commands.md).

msxp can automatically detect Twitch username changes using saved account IDs.
[Twitch rename setup and details](docs/streamer-username-changes.md#automatic-detection).

![Player profile showing recent pace, next-level estimates and EXP history](docs/images/player-profile.png)

*Player profile with recent pace, next-level estimates and EXP history.*

![Stream overlay builder showing settings, preview and Copy URL button](docs/images/overlay-builder.png)

*Overlay settings, preview and URL for an OBS Browser Source.*

Twitch overlays default to rounded corners; choose **Corners → Square** for a square
outer frame. Selecting **Title → None** and **Show → Neither** halves the empty
header and reduces the suggested OBS height by 14px. The preview and copied URL
include these options; the local tracker keeps its own overlay settings.
The Twitch builder's **Last updated → Hide** removes the footer and another 21px
from the suggested height; it defaults to Show and does not change `/local`.
The **Level → Show/Hide** control is available for both General and EXP bar layouts
in the Twitch and local overlay builders.
Both builders offer **Number animation → On/Off** (default On). Off updates numbers
and EXP bars instantly; the preview and overlay URL include the choice. The page's
scenery switch also turns off page animations and supplies the builder's initial
animation choice; an explicit overlay choice stays independent.
On mobile, the same scenery icon is available beside Close in About.
Local page and overlay number tweens run at up to 60 FPS; Twitch views keep 30 FPS.
**General**, **EXP bar**, and **EXP rates** can show one to four stats using each slot's **Hide/Show** button;
hidden slots keep their metric settings, and the suggested width follows the
visible count. Narrow overlays hide names when they would crowd a title.
The one-stat local overlay omits the `/local` badge, and names use an ellipsis when
there is no title and the text is too long.
With one visible stat, General and EXP bar always hide the level badge, even if
the URL requests it. Adding another stat restores the chosen level preference.
EXP-bar text scales down when needed to fit the available space.
With two stats, the EXP bar omits the `EXP` caption and keeps the percentage at its
normal size. If the full number would need text smaller than 11px, only the
percentage is shown instead.

## Commands

| Command | What it does |
| --- | --- |
| `msxp install` | Installs the Python packages and the OCR engine, then checks the setup |
| `msxp doctor` | Shows what is installed, missing or misconfigured, with the fix (alias `diag`) |
| `msxp demo` | The website with ~85 fictional players; nothing else needed (`--crowd 0` for 5 players) |
| `msxp setup` | Creates the tracker database |
| `msxp admin` | Add streamers, start or pause tracking |
| `msxp streamer add LOGIN` | Add a streamer with the admin defaults and tracking enabled |
| `msxp streamer disable LOGIN` | Disable tracking without deleting history or changing visibility |
| `msxp streamer hide LOGIN` | Hide a streamer from public views without changing tracking |
| `msxp streamer 1440p LOGIN` | Capture 1440p when the channel offers it, read at 1080p (`--off` to stop; needs the playback token) |
| `msxp streamer rename OLD --into NEW` | Preview a username change; [guide](docs/streamer-username-changes.md) |
| `msxp streamer merge OLD --into NEW` | Combine two tracked profiles; [merge guide](docs/streamer-username-changes.md) |
| `msxp twitch-renames` | Report account-ID-confirmed Twitch username changes and review existing profiles for ID backfill |
| `msxp tracker` | Captures the streams and serves the leaderboard (`--twitch-renames report` or `apply` enables periodic rename checks) |
| `msxp api` | Only the website, from an existing database, without capturing |
| `msxp dashboard` | Operator view: every capture's details per streamer, read-only (`msxp tracker` includes it at `/dev/streams`) |
| `msxp health` | Missed captures in the last hour, and why |
| `msxp cleanup` | Keeps only the last 24 hours of raw readings (`--apply` to delete) |
| `msxp alert` | Discord message when a live stream is stuck; `streamer LOGIN min MINUTES` sets its wait (`default` resets); `test`, `--dry-run`, `--watch`; server `on`, `status`, `off`, `remove` ([alerts](docs/vps-deployment.md#stuck-stream-alerts)) |
| `msxp test` | Runs the test suite (`--quick` leaves out the slow tests while you are making changes) |
| `msxp test-data` | Downloads only the required private test files; `--check` verifies installed files |
| `msxp where` | Where the settings, database, logs and backups are |
| `msxp logs` | Follow or browse logs; filter by time or text (on a server: `tracker`, `api`, `cleanup` or `alert`) |
| `msxp sql` | Opens the configured database in a read-only SQLite shell; optionally takes a quoted SQL query |
| `msxp server ...` | Runs any command on the server over SSH (see [Hosting a server](#hosting-a-server)) |
| `msxp help` | This list, plus where the settings are |

Examples, options and details for each: [commands reference](docs/commands.md).

## Settings

Settings and secrets are in **`.env`** in the project folder. `msxp install` creates it from
[`.env.example`](.env.example); Git ignores it.

| Setting | Default | Meaning |
| --- | --- | --- |
| `MSXP_DATABASE` | `private/msxp/tracker.sqlite3` | Tracker database |
| `MSXP_PORT` | `8765` | Leaderboard website |
| `MSXP_ADMIN_PORT` | `8766` | Admin page (local connections only) |
| `MSXP_DASHBOARD_PORT` | `8767` | Operator dashboard (local connections only) |
| `MSXP_WORKERS` | `2` | Streams captured at the same time |
| `MSXP_PRELOAD_STREAMLINK` | `auto` | Preloads Streamlink on Linux network capture; `0` disables, `1` enables ([details](docs/commands.md#capture-options)) |
| `MSXP_SERVER` | none | The server's SSH login, for `msxp server` (e.g. `root@203.0.113.7`) |
| `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET` | none | Optional. One Twitch application's client ID and secret, for live status ([dev.twitch.tv/console/apps](https://dev.twitch.tv/console/apps)) |

Data stays in the Git-ignored `private/` folder. Twitch credentials never appear on the website or
in overlay links.

## Hosting a server

The live site runs the tracker on a small Ubuntu server and the website on Cloudflare Pages.
Setup: [`deploy/install-ubuntu.sh`](deploy/install-ubuntu.sh) and the [server guide](docs/vps-deployment.md).
With the server's SSH login in the local `.env` (`MSXP_SERVER=root@203.0.113.7`), these commands
run from a local computer:

| Command | What it does |
| --- | --- |
| `msxp server admin` | Opens the server's admin page through an SSH tunnel; Ctrl+C closes it |
| `msxp server dashboard` | Opens the server's operator dashboard the same way |
| `msxp server logs` | Follows the server's logs (`msxp server logs api` for the website only) |
| `msxp server sql` | Read-only SQLite shell on the server's database |
| `msxp server health` | Missed captures on the server in the last hour |
| `msxp server where` | Where everything is on the server |
| `msxp server doctor` | Checks the server's setup |

The admin page and dashboard are not exposed to the internet. Server paths, settings files and
updates: [commands reference](docs/commands.md#server-settings-and-updates).

## Troubleshooting

- **`msxp` is not recognized:** run it from the project folder as `.\msxp` (Windows) or `./msxp`.
- **Tesseract or FFmpeg not found right after installing:** open a new terminal.
- **"Port ... is in use":** it is probably already running, or another port can be set in `.env`.
- **A streamer shows no EXP:** the stream must be live in the MapleStory Classic category with the
  game's HUD visible. `msxp health` shows what each capture saw.
- **"Loading EXP…" right after a restart:** the website rebuilds every page, which takes a few minutes.

## Potential updates

- [ ] Improve admin dashboard view ui
- [x] Add an adjustable ETA to next level based on user input EXP rate (level planner on the Next level card)
- [ ] Display EXP % per hour somewhere without cluttering the leaderboard page / profile page too much
- [ ] Add site-wide player stats: average level, class/job counts, EXP and daily rates by class and level range; explore Twitch streamer stats
- [ ] `/local`: session recap (time, EXP, levels, mesos, top drops, deaths), built from saved readings so a closed tab still has one
- [ ] `/local` bonus: item sell prices for "mesos/hour including drops" (maplestory.io rebuild or our own client extraction)
- [ ] `/local` bonus: potions used per hour from the quick-slot count (low priority; error-prone)
- [ ] `/local` pickups: combine brightness over calm frames for fog; confirm an amount only when samples agree

## Credits and license

MIT licensed ([LICENSE](LICENSE)). A non-commercial fan project, **not affiliated with Nexon**.

The Sleepywood and Kerning City backgrounds (`src/exp_tracker/web/sleepywood*.webp`, `kerning*.webp`)
and the monster sprites in `src/exp_tracker/web/mobs/` are MapleStory artwork © Nexon, rendered from
game data by [maplestory.io](https://maplestory.io) (GMS v55 and v83). The Forgotten Hollow background
(`forgotten-hollow.webp`) is a MapleStory Classic World map © Nexon, rendered by maplestory.io (MCW 1.2) over
its own backdrop layers decoded from the Classic World client. The December Happyville scene
(`happyville.webp`) is rendered read-only from the Classic World 3.0.0 client, with its
original Santa animation and a foreground mask. Its warm glows and star highlights
are a separate SVG layer. The Slime is the animated WebP
from [meowdb.com](https://meowdb.com/msclassic/es/monsters/7). The job icons in `src/exp_tracker/web/jobs/`
are MapleStory Classic skill icons © Nexon, from the official
[Classic World class pages](https://www.nexon.com/maplestory/game/mscw/classes-and-jobs); the class badges in
`src/exp_tracker/web/classes/` are Nexon's old website job icons (`nxcache.nexon.net/maplestory/img/icons/`).
They only decorate the website.
Details: [website background sources](docs/website-background.md).
