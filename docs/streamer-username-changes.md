# Twitch username changes

## Automatic detection

New Twitch profiles added through the admin page or `msxp streamer add` look up
and save their Twitch account ID as part of the shared roster save. This uses the
existing Twitch app credentials. If Twitch is unavailable or the login doesn't
resolve, the profile is saved without a binding and listed for review. If the ID
already belongs to another profile, the add is refused. Adding roster settings to
a historical profile also leaves the ID for review.

For an existing roster, preview current matches before approving them. A current
login match can identify a different account if Twitch recycled the name. For a
historical login, verify the ID against an old clip or a reliable archive first.

```powershell
.\msxp twitch-renames
.\msxp twitch-renames --bind-current
.\msxp twitch-renames --bind Streamer_A 123456789
.\msxp twitch-renames --apply
```

The first command is read-only. `--bind-current` approves all currently resolving,
unclaimed exact matches as a batch. `--bind` binds a verified ID to the current
MSXP profile login even if Twitch calls the account something else. `--apply`
checks only saved IDs and applies confirmed, uncontested changes once. Use
`msxp server twitch-renames ...` to run any of these on the tracker host.

Start `msxp tracker --twitch-renames report` for a check at startup and every 15
minutes, or use `--twitch-renames apply` to enable automatic updates. This flag
also works on the database-roster coordinator in split capture-only mode. Bound
channels use ID-based live status in the capture coordinator, which can wake the
checker early when a stream starts under a different login. Capture on bound
channels waits for fresh, matching Twitch status. An outage beyond the status
cache's two-minute freshness window can therefore pause capture on those channels.
Unbound channels keep login-based polling and stay out of automatic renames.

The checker uses batches of at most 100 IDs, so a roster of 157 takes two requests
per full sweep. It yields when the remaining bucket is low or Twitch signals a
rate limit. Other Helix jobs using the same app credentials share that budget.
Missing accounts, occupied logins and aliases belonging to another profile are
left for review. Automatic changes use a fresh ID lookup after drain, make a
checked backup alongside the database under `backups/`, and keep the same profile
and history. The temporary capture pause expires if the operation is interrupted.
The coordinator needs the updated code to acknowledge that pause.

The 157-channel Helix batch was measured in a read-only check. The automatic
apply, failure, and recovery paths are tested with synthetic rosters and mocked
Twitch responses. On December 22, 2026, the production tracker applied two verified
renames on startup. Both old profile URLs redirected to their updated profiles.

## Manual rename

When a streamer changes their Twitch username, rename the existing profile in place.
Nothing needs to be tracked under the new username first.

```powershell
.\msxp server streamer rename Streamer_A --into Streamer_B --preview
.\msxp server streamer rename Streamer_A --into Streamer_B --apply --backup private/before-username-rename.sqlite3
```

Preview is read-only and lists the profile's characters. `--apply` makes a new, checked
SQLite backup, then drains only this channel: it pauses tracking and waits until the
running tracker confirms that any in-flight capture has been saved. The login is then
changed in one transaction and tracking resumes under the new username. If the tracker
is not running or cannot drain within three minutes, the rename is refused and the
tracking setting is restored.

For a profile with a saved Twitch ID, applying manually also checks that Twitch
reports the destination login for that ID and uses the expiring capture pause.

The streamer row keeps its ID, so every character, session, reading, job and daily
point stays exactly as it was. The old username is recorded in `streamer_renames` and
works like a merged one: old URLs redirect, the profile lists `previous_usernames` and
search finds it. Renaming back to an earlier username removes that alias. A username
that is another profile's former name, or already has a profile, is refused; adding a
former username as a new streamer is refused too, so a recycled Twitch name needs an
explicit review. Neither service needs restarting for a rename.

## Merge (both usernames already tracked)

If the new username was already tracked as its own profile, merge the two instead.
Use an explicit operator-reviewed merge, never level/EXP similarity, to associate
an old Twitch username with its current profile. Wait until the current username's
character is recognized. No additional service is needed.

```powershell
.\msxp server streamer merge Streamer_A --into Streamer_B --preview
# If the same verified character exists twice, review the printed IDs and map it explicitly:
.\msxp server streamer merge Streamer_A --into Streamer_B --map-character 12:34 --preview
.\msxp server streamer merge Streamer_A --into Streamer_B --map-character 12:34 --apply --backup private/before-username-merge.sqlite3
```

The default is read-only. Preview reports the affected character IDs; a duplicate
label requires an explicit `--map-character OLD_ID:NEW_ID`. Names, levels and EXP
never authorize a mapping. `--apply` makes a consistent SQLite backup in a new file,
pauses only these two capture lanes, and waits for their current roster revisions
to be acknowledged as paused by the running tracker. It then changes ownership in
one foreign-key-checked transaction and restores the destination's prior tracking
setting. The old username stays paused and disappears from the directory. Failure
before commit rolls back data changes and restores the prior tracking settings.
Keep the backup private; the command never overwrites it. If the tracker is not
running or cannot drain within three minutes, the merge is refused.

Distinct saved characters retain their IDs, sessions, readings, jobs and retained
state under the current profile. Operator audit bound to an old ownership is not
rewritten: such characters require separate review and are refused by this command.

For an explicitly mapped duplicate, this version supports **archived source data**:
no remaining raw diagnostic attempts or trusted observations, a retained checkpoint,
and dated daily points strictly before the destination's first session. The validated
level must not regress. Daily points are copied to the surviving character, keeping
the newest point on a shared UTC date. The original source character, sessions,
checkpoint and audit stay intact as retired evidence. Existing destination raw
readings, tracking state and rate calculations are not combined with an older state
machine; no EXP is invented across the gap. Unexpired or overlapping duplicate
histories are refused for separate review, rather than silently discarded.

The merge records an append-only receipt and explicit character-link mappings.
Old profile, API, daily-history and overlay URLs redirect to the current username;
old mapped character IDs resolve to their surviving IDs. Later username changes
flatten these aliases. Retired usernames cannot be re-enabled accidentally, even
by an older running admin process. Recycled Twitch usernames require an explicit
review of the alias; the tracker does not automatically attach a new account.

The API publisher loads the small alias map during its existing refresh, not on
each OCR read or public poll. A merged profile includes `previous_usernames`; normal
profiles omit it. Both leaderboard modes search these names. A former-name-only
search opens a compact, selectable popup with the matched substring highlighted,
without expanding rows. One popup is shared between results; Escape or clicking
elsewhere dismisses it. A profile history button reveals previous-name information.

Initial deployment needs an API restart to load the new routing/presentation code
and a frontend build. The tracker service does not need restarting: its existing
roster reconciliation drains and resumes the affected lanes. Subsequent supported
merges need neither service restarted. The protected admin portal has no new merge
form; use the command. No schema-version bump or implicit API migration is performed;
the explicit merge installs its own additive metadata/audit tables.

Synthetic tests cover explicit mapping, raw/overlapping evidence rejection,
ownership audit refusal, drain acknowledgement, backup/rollback, unrelated-streamer
isolation, repeated changes, public routing, directory metadata and daily history.
Visual review uses private saved responses and the existing fictional demo fixtures;
it is separate from live tracking verification.
