# Player List: Streamers vs Characters, live-first order and paging

Design review of the homepage list (December 2026), when the roster reached a few hundred characters.

## Measured (production, 2026-12-03 ~12:50 UTC)

| What | Value |
| --- | --- |
| Streamers on the list | 144, of which 12 live on Twitch |
| Characters | 285 (10 online); per streamer: 70 with 1, 41 with 2, 16 with 3, 17 with 4-8 |
| `/api/players` polls in 24 h (API journal) | 43,894 |
| …of which `mode=characters` | 98 (0.2%, about 6-7 viewer-minutes at the 4 s poll) |
| Streamers payload | 736 KB raw, 64 KB gzip, every 4 s while visible |
| Characters payload | 1.06 MB raw |

With the default Level sort, live players were scattered through 144 rows: the top 4 on the live
site were offline (last updated 8 h to 2 d earlier).

## Decisions

1. **Keep Streamers as the main list; keep Characters as a secondary view.** Almost nobody opens
   Characters, so it should not be where anything important lives. It still answers one question
   (rank every character, alts included, by level), and it costs no publication work unless opened.
   The reason people would open it, finding a specific character, is now covered on the main list:
   each streamer row carries its other characters (`alts`: id, label, level, job, ~10 KB for the
   whole roster), and the search matches them. A row shows `+2 alts` (tooltip lists them); when
   the search matched an alt it shows `also SunnyFox · Lv. 8`, linked to that character's profile.
   Removing the Characters toggle entirely is a reasonable next step if usage stays near zero;
   it was not done here because it is a product decision.
2. **Live first.** While showing everyone, live rows come first under `LIVE NOW · 12`, then
   `OFFLINE · 132`. Ranks stay those of the whole list, so a live player can read `#47`, and
   the medals stay on the overall top 3. Characters sorted by Name stay alphabetical.
   The existing All / Online / Offline toggle is unchanged.
3. **Paging: "Show more", 50 rows at a time.** The live group is never cut. Numbered pages
   were rejected because rows move on every 4 s refresh and would jump between pages; infinite
   scroll was rejected because it hides the footer and fights the restore-scroll behaviour.
   The page size resets when the mode, search, presence or job filter changes, not on refresh
   or sort, and survives back-navigation (saved with the other list settings).
4. **`/` focuses the search**, as on Google and YouTube, unless the user is typing in a field
   or holds Ctrl/Alt/Meta. A faint `/` key in the box shows it; hidden while focused, filled,
   or on touch screens.

## Trying it

`msxp demo` now adds 80 fictional streamers (`crowd_*`, 9 live, ~130 characters with alts) so
paging and the live/offline split look like production. `msxp demo --crowd 0` is the old small
demo; `--crowd N` takes 0-100. The crowd has no daily history and does not update live.

## Not measured / follow-ups

- Paging renders at most ~50 rows, but the client still downloads the full list every 4 s.
  Server-side paging would cut the 64 KB gzip poll, at the cost of client-side search and job
  counts; worth measuring before doing.
- No usage data yet on whether visitors use `/`, alts search or "Show more".
