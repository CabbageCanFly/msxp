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
   whole roster), and the search matches them. Rows show nothing extra by default (a `+2 alts`
   line was tried and dropped: clunky, and it broke the even row height). When the search matched
   only an alt, `also SunnyFox · Lv. 8` in gold takes the channel's line, linked to that
   character's profile; its tooltip names the channel and every alt. Every row stays 86 px.
   Removing the Characters toggle entirely is a reasonable next step if usage stays near zero;
   it was not done here because it is a product decision.
2. **Online first.** Online rows come first under `ONLINE · 12`, then `OFFLINE · 132`; the
   Online-only and Offline-only filters keep their one label. Ranks stay those of the whole list,
   so an online player can read `#47`, and the medals stay on the overall top 3. Characters
   sorted by Name stay alphabetical, without labels. The labels use the toolbar captions' style
   and left edge, with a rule to the right, 12 px under the pills and 5 px above the row (as
   `SORT BY` sits under the header and above the pills), and 12 px under a previous row.
   An **Online sort** pill beside the All / Online / Offline filter (lit while on, the default)
   switches the grouping off for one plain ranking, as before this change; it is saved with the
   other list settings for back-navigation and hidden for Characters by Name. Every list keeps the
   rule above its first row, unlabeled (and a touch fainter) when ungrouped, so changing sort,
   filter or mode never moves the rows. The count and the filter pill have fixed widths so the
   header never re-wraps as they change; on phones they sit at the right of the job row.
3. **Paging: "Show more", 50 rows at a time.** The live group is never cut. Numbered pages
   were rejected because rows move on every 4 s refresh and would jump between pages; infinite
   scroll was rejected because it hides the footer and fights the restore-scroll behaviour.
   The page size resets when the mode, search, presence or job filter changes, not on refresh
   or sort, and survives back-navigation (saved with the other list settings).
   The button just reads **Show more**, centred under a full-width line that mirrors the list's
   top: `50 OF 85` in the group labels' caption style, then a bar of how much is shown, so the
   totals above (`85 players`, `Offline · 73`) never look wrong while the list is paged.
   Ctrl+F only finds rows on screen; the site search covers everything. Keeping folded rows in
   the page as `hidden="until-found"` was tried and dropped: a real Ctrl+F in Chrome did not
   reveal them.
4. **`/` focuses the search**, as on Google and YouTube, unless the user is typing in a field
   or holds Ctrl/Alt/Meta. A faint `/` key in the box shows it; hidden while focused, filled,
   or on touch screens. **Esc** leaves the box and keeps the search text.

5. **Long names shrink instead of being cut.** On production (2026-12-03) 2 names were cut at full
   width, 13 at 800 px and 5 at 360 px; the tightest needed 68% of the 22 px size. Each name's
   width at 22 px is measured from the font once per name (canvas, no page layout) and written into
   the row as `--fit`; CSS sizes it to the column with container units, down to 13 px, then wraps
   if the full name still cannot fit. 13 px rather than 15 lets a 12-letter all-capitals name with a job icon fit at
   800 px (`MOOSEMUNCHER` needs 14 px there). A refresh or resize needs no new measurement; only wrapping adds row height.
   A measure-on-render version worked (2-4 ms per refresh for 144 rows) but was dropped for this.

   **2026-12-04 browser fix:** reusing a row copied `style` with `setAttribute`, which the public
   Content Security Policy blocks. A cold font load, search or sort could leave a name with no
   size adjustment or the previous name's adjustment. The attribute text could even show the new
   `--fit` while `element.style` and the computed font size retained the old value. The shared
   row updater now compares and copies `style.cssText`, which the policy permits. Keep the policy
   intact. To reproduce, open a fresh session, search for a wide name previously below the first
   row, and compare its style attribute with `element.style.cssText`; delayed font loading also
   exercises the transition from no adjustment to a fitted name. Check both list modes and narrow
   viewports: a 320 px viewport can require wrapping even with the correct adjustment.
   Verified in Chromium 158 against the live site's data and security policy with local asset
   overrides: all 150 streamer names and 287 character names fit or wrap at 11 widths from
   320 to 1920 px, with delayed font loading, filtering and repeated rendering; no CSP violations.
   A synthetic 12-wide-letter name also wraps at 320 px. With the display font request blocked,
   all 150 streamer names still wrap without horizontal clipping. Other browser engines are untested.

6. **Polls send only the rows that changed.** Every reply carries `players_revision`; the next poll
   names it as `?since=`, and the server answers with the rows that differ from that version, plus
   `channels` (the order) when a streamer joined, left or moved. "Differ" means anything except the
   ages (`*age_seconds`, which the page already advances by the time since its last reply) and the
   Twitch status times `checked_at`/`valid_until`, which no page reads. So a streamer going live,
   a new reading, the 24 h bars, 24 h EXP, a pace window ageing out, a job or a new or hidden
   streamer is sent in the next poll, as before; only unchanged rows stay home. The server builds and
   fingerprints the list once per presentation (~10 ms for 144 rows), whoever asks, and remembers the
   last 120 versions (about 2 minutes); an older or unknown version, an API restart, or a page that
   doesn't send `since` gets the full list. Old pages and the old API work with either side.
   Measured on production (2026-12-03, 45 polls 4 s apart): 4.4 of 144 rows changed per poll
   (3.8 live, 0.6 not live, through `day_buckets` and `tracked_windows`): 3.5 KB instead of
   62.5 KB gzipped per poll. The day before, Streamers polls were 350 MB of the API's 0.63 GB.
   Paging or sorting on the server was rejected: more work per request, slower search and sort,
   and rows jumping between pages.

## Trying it

`msxp demo` now adds 80 fictional streamers (`crowd_*`, 9 live, ~130 characters with alts) so
paging and the live/offline split look like production; three wide
capitalised names (`MOOSEMUNCHER`, `WARMBEARHUGS`, `xXMOONBEAMXx`) show the shrinking. Every crowd
character, alts included, has a job its level allows, fixed per name. `msxp demo --crowd 0` is the old small
demo; `--crowd N` takes 0-100. The crowd has no daily history and does not update live.

## Not measured / follow-ups

- Not yet measured on production after the change: the share of polls that fall back to the full
  list, and the presentation time on the VPS (the publisher's `present_seconds` stat).
- No usage data yet on whether visitors use `/`, alts search or "Show more".
