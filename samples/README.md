# Private sample fixtures

`twitch/` is for the live Twitch tracker and `browser-tracker/` is for the `/local` page. Both are private;
see `docs/private-test-data.md`.

| Folder | What it is |
| --- | --- |
| `twitch/labelled-frames/` | Full frames from the source recordings, with known readings |
| `twitch/fixed-misreads/` | A few frames for each live-reading bug that was fixed |
| `twitch/two-game-screens/` | Streams showing a second game screen |
| `twitch/screenshots/` | The original example screenshots |
| `browser-tracker/safari-captures/` | EXP bar and pickup captures from Safari |
| `browser-tracker/level-badge/` | A level badge on orange scenery |
| `browser-tracker/pickup-recordings/` | Item and meso pickup recordings |

## Example screenshots

Place the supplied screenshots in `twitch/screenshots/` as `maplestory-classic-stream1.png` and
`maplestory-classic-stream2.png`. They are deliberately ignored by Git, as are
all crops and debug outputs. Do not force-add third-party screenshots.

Expected game HUD values (test assertions only):

| Fixture | Level | Current EXP | Percent |
| --- | ---: | ---: | ---: |
| stream1 | 60 | 71,441 | 5.90 |
| stream2 | 56 | 641,122 | 65.59 |

stream1 also has a third-party tracker displaying a different reading. It must
not supply OCR data. Public checkouts run synthetic tests and skip private fixtures.

