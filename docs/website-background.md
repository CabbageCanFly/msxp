# Classic town website backgrounds

Outside December, the public pages rotate three town scenes by local day of the month: original
pre-Big Bang Sleepywood and Kerning City (GMS v55) and Classic World's Forgotten
Hollow (added 2026-11-27). Happyville is the default throughout December (added 2026-12-09).
An explicit `?background=` override wins year-round. Winter decorations follow the
active Happyville scene, including a forced Happyville visit outside December.
A navy CSS tint
matches the existing Classic Night palette. Sleepywood uses its dark forest;
Kerning uses its original sunset sky. These are tinted original scenes, not newly
drawn nighttime versions. No claim that every detail matches the earliest
release or the upcoming Classic client.

## Preview and tune

From any checkout or worktree, run:

```powershell
.\msxp demo
```

In a worktree without its own `.venv`, msxp uses the main checkout's. It always loads
this worktree's source and opens the browser once the page answers (`--no-browser` to
skip). It creates temporary fictional players and starts the preview in your
current terminal. No previously generated database or exported folder is needed.

- Town of the day: <http://127.0.0.1:8890/>
- Force Sleepywood: <http://127.0.0.1:8890/?background=sleepywood>
- Force Kerning City: <http://127.0.0.1:8890/?background=kerning>
- Force Forgotten Hollow: <http://127.0.0.1:8890/?background=forgotten-hollow>
- Force Happyville: <http://127.0.0.1:8890/?background=happyville>

Save CSS, HTML or JavaScript and refresh the browser. Live preview reads
allowlisted source files for every request and disables browser caching; no
re-export or restart is needed for these edits. There is no automatic browser
reload. Python changes still need a restart.

Press **Ctrl+C in that terminal** to stop both the preview and its API and remove
the temporary demo database. The launcher leaves no detached server. If port 8890
is occupied, stop your earlier preview or choose another with
`.\msxp demo --port 8891`. It never kills an existing process.

With an active Python environment, the equivalent command on any platform is
`python tools/preview_pages.py --demo --live --port 8890`. To keep your own synthetic
data, use `--api-db PATH --live` instead of `--demo`.

At the top of `src/exp_tracker/web/product.css`, **`--background-tint:15%`** adds a
uniform 15% navy veil over Sleepywood's previous gradients. Increase the percentage
to dim the scene further. Kerning overrides the same variable to **45%**, because
its sunset sky and brickwork are brighter. The underlying gradients now use
readable opacity percentages instead of hex alpha values.
Kerning's fixed background extends 3% past each viewport edge, providing a small
zoom that crops away the original render's uneven transparent bottom border.

Overrides apply to the current URL; add the parameter on a character URL too,
e.g. `/stream/synthetic_demo?background=kerning`. Without an override, the selection
follows the visitor's local day of the month: day 1 Sleepywood, day 2 Kerning, day 3
Forgotten Hollow, then repeating ((day – 1) mod 3). In December, Happyville is fourth
and the rotation uses mod 4. The choice is made on page load,
stays consistent between pages that day, and does not change while a page is open.
Unknown override values use the daily selection. Outside December, the 31st and the
1st both show Sleepywood. Only the chosen town's images are loaded. `town-background.js`
shares selection and loading across Twitch pages, /local and /exp-table.

## Candidates inspected

These are clean original map renders from maplestory.io, without NPCs, monsters,
portals, HUDs or players. They are decorative game assets, not tracking fixtures.

| Town | Map ID (GMS v55) | Native render | Fit |
|---|---|---|---|
| Sleepywood | 105040300 | 2,983 × 1,435 | Shipped: recognizable hotel, leaf-roof houses and naturally dark forest |
| Ellinia | 101000000 | 2,775 × 4,948 | Iconic, but very tall; a viewport crop loses most of the town |
| Kerning City | 103000000 | 5,260 × 1,817 | Shipped: wide rooftops and sunset sky with a stronger navy tint |

Forgotten Hollow candidates (Classic World data, MCW 1.2):

| Map | Map ID | Native render | Fit |
|---|---|---|---|
| Forgotten Hollow (town) | 10006000 | 2,661 × 1,350 | Shipped: cave town, giant trees, light beam; namesake of the region |
| Primeval Forest I | 10006010 | 3,478 × 1,770 | Good stalactite cave, less recognizable |
| Hanging Gardens of Rot | 10006022 | 5,028 × 2,877 | Striking pillars, very large and busy |
| End of Fleeting Light | 10006070 | 4,821 × 1,710 | Scene sits low in a lot of plain rock |
| Cave Fairy Sanctuary, The Faded Threshold, The Faded Canopy | 10006001/3, 10006072 | small or very tall | Not suited to a landscape viewport |

## Sources and transformation

All artwork remains © Nexon; the project's MIT licence does not relicense it.
As with the existing monster sprites, it is credited decoration for an independent,
non-commercial fan site. No separate artwork redistribution licence was obtained.

- [Sleepywood map metadata](https://maplestory.io/api/GMS/55/map/105040300)
- [Sleepywood town render](https://maplestory.io/api/GMS/55/map/105040300/render/0?showLife=false&showPortals=false)
- [Original map background definitions](https://maplestory.io/api/wz/GMS/55/Map/Map/Map1/105040300.img/back): the town uses `darkWood` backgrounds.
- [Original forest backdrop, darkWood/back/0](https://maplestory.io/api/wz/img/GMS/55/Map/Back/darkWood.img/back/0), native 842 × 340.
- [Ellinia render](https://maplestory.io/api/GMS/55/map/101000000/render/0?showLife=false&showPortals=false)
- [Kerning City render](https://maplestory.io/api/GMS/55/map/103000000/render/0?showLife=false&showPortals=false)
- [Kerning City backdrop reference](https://maplestory.io/api/wz/GMS/55/Map/Map/Map1/103000000.img/back/0/bS): `sunsetCity`.
- [Kerning sunset sky](https://maplestory.io/api/wz/img/GMS/55/Map/Back/sunsetCity.img/back/0), native 900 × 799.

### Forgotten Hollow

- [Forgotten Hollow map metadata](https://maplestory.io/api/MCW/1.2/map/10006000) and
  [render](https://maplestory.io/api/MCW/1.2/map/10006000/render/0?showLife=false&showPortals=false),
  native 2,661 × 1,350.
- The map's backdrop list (`Map/Map0/010006000.img/back`) uses `Map/Back/back_grassyCave.img`:
  a misty green sky tile (layer 0), tree silhouettes, canopy, tall cave-tree pillars and bushes.
  maplestory.io serves those MCW backdrop images as 1 × 1 placeholders, so they were decoded
  read-only from the installed Classic World client (build of 2026-11-17) with the local
  maple-client-extractor.

Unlike the other two towns, the backdrop is composed into the image: the renderer leaves the
open cave areas transparent, and the in-game scene fills them with these layers. Each layer
from the town's own list is placed by its x/y, parallax (rx/ry) and origin for a camera fixed at
the map's centre; the sky tile repeats; the render goes on top. The render's world offset
(+359, +693 px) comes from its two ropes (x = 620 and 1,456). The two front vine layers are
left out: they are screen overlays and would form a hard-edged dark block in a still image.
The result is cropped to its central 1/1.12 (2,376 × 1,205), trimming the mossy rock border,
and stored as lossless WebP: 1,178,388 bytes, no separate sky file. CSS uses Kerning's 45% tint.
It is still downscaled at 1080p (0.90×) and upscaled 1.2× at 1440p, 1.8× at 4K.
Private, ignored `private/background-forgotten-hollow-20261127/` keeps the composition and
extraction scripts and layer data; no client files are committed beyond the final image.

The renderer omits the scrolling backdrop. CSS places each transparent town
render over its original forest or sky tile. This is a static composition of those source
layers, not a reconstruction of the game's camera or parallax. Pillow converted
each PNG directly to lossless WebP (`lossless=True, method=6, exact=True`), preserving its size
and decoded pixels. No generated artwork, repainting or AI upscaling is involved.

`sleepywood.webp` is 891,786 bytes; `sleepywood-forest.webp` is 97,010 bytes:
988,796 bytes combined (about 966 KiB), cached for one day on both serving paths.
Images are self-hosted; visiting the website makes no request to the image provider.
Kerning's map is 1,977,206 bytes and its sky is 304,324 bytes (about 2.18 MiB combined).
The unselected town's images are not downloaded. Live preview uses `no-store`;
normal exports and the Python website keep their one-day image cache.

### December Happyville

The installed Classic World 3.0.0 client names map `91000000` Happyville
(`Map/Map0/091000000.img`). The separate maple-client-extractor's pinned wz-python
`MapRenderer` renders it read-only with `region='BMS'`, `life=False`, `reactors=False`
and `portals=False`. Its native bounds are (-840, -677) to (2370, 344): 3,210 × 1,021.
The backdrop is composed into the map, without NPCs, reactor sprites, portal markers
or tracking HUDs. The Santa backdrop layer (`back_snowyDarkrock.img/ani/3`) is omitted
so neither of its two frozen copies remains in the still. `happyville.webp` preserves
that render's RGBA pixels losslessly and is 1,039,400 bytes. CSS uses a 55% navy tint
(the selected B preview).
Private `private/design-sources/winter-preview/` holds the render script and map data.

`happyville-lights.svg` has the same 3,210 × 1,021 coordinate space, with soft warm
gradients over the firepit and four windows, plus faint highlights at four original
star positions. The stars share the existing opacity animation rather than adding
another scene-sized animated texture. Its fixed layer uses the map's same
`center bottom / cover` placement and viewport dimensions, so resizing and scrolling
keep the highlights attached to the source art. The old decorative `.sky` element
hosts this layer behind content. A nine-second CSS opacity animation ranges from
0.16 to 0.30; reduced motion keeps a static 0.23. All selected scene assets decode
before revealing together. Other towns never request Happyville assets.

`happyville-sleigh.webp` is the client's ten-frame Santa animation (150 ms per frame),
padded to 145 × 52 using each frame's origin to preserve its original movement.
It is 25,048 bytes. One CSS fly-by repeats every 60 seconds: about 24 seconds moving
right to left and a 36-second gap, with the first pass starting after six seconds.
`happyville-sky-mask.webp` (31,876 bytes) is the inverse alpha of a foreground-only
client render. A stationary mask with the same `cover` placement as the map keeps
the sleigh behind roofs while allowing it to cross the moon. Only the small sprite
translates; no JavaScript frame loop is added. Reduced motion hides the sleigh;
hidden tabs pause its flight with the other scenery.

With Happyville active, a small inline SVG hat sits over the first `m` in the normal
header title. It is part of the title's existing introduction, with no image
request or separate entrance. Turning scenery off hides the winter decorations;
OBS overlays and the local pop-out have none. Outside December, the three usual
towns return unless Happyville is explicitly selected.
Its final placement uses width `0.55em`, left `-0.17em`, top `0.1em` and height
`0.36em`. Static snow caps on the brown panel headers use inline SVG curves drawn
at each header's actual width. The mounds vary by panel without changing on every
refresh. Smooth rounded ends join the upper and lower curves directly, avoiding
the pointed intersections caused by clipping varied waves with end masks.
A shared ResizeObserver redraws only when headers resize; there is no frame loop.
Successive
panels compress the trim by roughly another pixel, down to a minimum half height.
Each successive trim also shifts down a pixel, keeping its underside seated on
the header instead of exposing the brown top edge as it shrinks.
An additional vertical compression anchored at the underside trims roughly 2px
from the top overall. The waves are broadly spaced rather than tightly repeated.
A pale blue shaded body, white upper surface and faint shadow
give the snow some depth. Rounded ends follow the card corners.
Their 28-pixel canvases sit 14 pixels above the header and compress vertically to
92%, with the inner compression leaving roughly 8 pixels above the card edge and up to 8 pixels inside it,
clear of its controls. Happyville cards allow
this overhang; headers retain their rounded top corners and the final content
element keeps its rounded bottom corners. The caps share the panel fade, with no
separate image or entrance, and render in front of the About/Track tabs. The artwork
is original; online snow-cap illustrations were used only as visual references.

The same Happyville panels carry static window frost along their sides, bottom and
corners. Fine original SVG crystal traces form an irregular angular web, with
varying density and opacity that fades inward. They use no feather or leaf motifs.
A 17% opacity overlay gives the strongest traces 17% opacity and middle traces 7%,
while the faintest stay at 1.5%. The very faint inset rim keeps its previous strength.
Opaque brown headers render above the overlay, keeping crystals on the navy body.
Side patterns stay within 16
pixels of the edges; corner clusters remain small. The overlay clips to the panel's
rounded corners, ignores input, and inherits its loading fade. No extra request,
animation, canvas or blur filter is needed. OBS and local pop-out views are unaffected.

Snow appears only over Happyville: one pseudo-element on the fixed scenery layer, with nine
small radial gradients tiled every 512 × 320 CSS pixels, translated vertically over
20 seconds. It sits behind opaque panels, ignores pointer events, and needs no
particle elements, canvas, JavaScript frame loop or dependency. The picture toggle
removes it with the scene. Reduced motion removes snow; hidden tabs pause snow
and breathing. The body's separate mushroom loading indicator is preserved.
A forced Happyville URL includes the hat, snowfall, panel snow caps, frost and
moving sleigh year-round. Selecting another town or disabling scenery hides them.

## Page behavior

A fixed, viewport-sized pseudo-element in `product.css` keeps the scene behind
normal scrolling content. `cover` preserves image proportions and crops the edges
as needed, rather than stretching the town to the document's height or repeating
it down a long leaderboard. The navy gradients protect text contrast; data panels
retain their opaque surfaces. The older abstract cloud decoration is hidden.

This gives pages of any length the same scene without a scroll handler or animation.
The existing wandering monsters supply movement. Mobile shows a narrower crop.
The selected scene assets download in parallel and decode before the scene fades in
together over 550 ms. The data request runs independently; neither images nor
players wait for the other. If any image fails, the solid navy fallback stays.
A faint navy pill frames the logo/title link, with its outer left edge aligned to the panels;
padding moves the logo and text inward slightly.

The original whole-panel fade is restored: panels and the footer fade in after
the first response, with the existing two-second visibility fallback. There are
no placeholder rows or separate row/stat entrance animations.
Later polls and filters do not replay the entrance. The masthead and description
fade for 280 ms only on the first public page in a tab, remembered in session
storage; blocked storage leaves them visible. Page navigation does not repeat that
introduction. Reduced motion disables these fades. No image bytes or API latency
are reduced by these presentation changes; no additional image variants are loaded.

Walking mobs and their damage numbers disable touch highlighting, selection and
image dragging. Each accepted tap/click shows one floating damage number, including
nonlethal reactions; mobs already dying or falling ignore further input.
The character page's "Bar chart transfers below" tip was removed (2026-12-03): the
overlay builder's own chart pills now say the same.
The town scales up on 4K screens: this is original pixel art, not native 4K detail.
The small forest tile is also enlarged and intentionally subdued by the tint.
If an image fails, the navy body remains the fallback. The OBS overlay uses its own
stylesheet and retains transparent surroundings.

## Verification (2026-10-22)

Measured locally in headless Chrome using the Pages export, a local read-only API
and an isolated synthetic database:

- Homepage at 1,920 × 1,080, 3,840 × 2,160 and 390 × 844; character page at desktop/mobile sizes.
- A long homepage built by cloning synthetic rows, scrolled more than 1,000 pixels:
  the scene remains viewport-sized and fixed, with no horizontal overflow.
- Both background assets load from the site's own origin, with no browser errors
  or third-party requests; OBS body stays transparent with no scene pseudo-element.
- Original PNGs and WebPs decode to identical RGBA pixels.

Local screenshots and browser measurements are under ignored
`artifacts/map-background/`; no screenshots or databases are committed.
The server/export tests cover asset availability, MIME, caching and copied bytes.
The original background milestone passed 2,985 Python tests with one OS symlink
skip on the main workstation. This follow-up in the separate worktree passed
2,869 Python tests, with 119 private-fixture skips and one OS symlink skip;
the worktree does not copy the original directory's ignored private fixtures.
The product JavaScript suite passed all 124 tests, including repeated mob clicks
across all four reactions. On 2026-10-23, Chrome touch emulation verified four taps
and a mouse click each create one damage number, numbers clean up, mob highlighting
and selection are disabled, and ordinary page text remains selectable.
The three-stage character tip was checked with actual mouse clicks, touch taps
and Enter/Space, including reduced motion, focus transfer and restoration on
refresh. Its strikes were visually inspected; test preview servers were stopped.
Both towns were checked at 1080p, 4K and mobile, on long scrolling lists and the
character page; only the selected images loaded and OBS remained transparent.
Tests also change source CSS and HTML while the same live server runs, and verify
that Ctrl+C closes both servers and removes the temporary demo database.

The loading follow-up was checked against main in Chrome with an intentionally
delayed API response containing 25 synthetic players and a held background layer:
data renders before the held image, and the scene reveals after both layers
decode. The revision restores the original whole-panel fade without placeholders.
Each selected image requests once.
Header navigation, the profile, mobile/reduced motion, a failed image fallback and
transparent OBS were checked. These are controlled delays, not deployment timings.
The final main-branch check passed 124 JavaScript tests and 2,952 Python tests
with private-sample tests excluded; one OS symlink test skipped. The full Python
run also found 67 failures from private OCR annotations/banks referencing absent
crop files, plus one private calibration skip. Those fixture dependencies remain
unresolved; the UI and export checks pass.
The rollback to the original panel fade passed all 124 JavaScript tests and 84
focused Python server/export tests (no skips). Chrome verified the restored fade,
absent placeholders, retained background fade and title pill; both test servers
stopped afterward. Date-parity tests cover both pages, valid/invalid overrides,
and the 1st, 2nd, 28th, 29th, 30th and 31st.

Untested: Safari/iOS browser chrome resizing, Firefox, actual 4K hardware/GPU
performance, real mobile-network loading and a real Cloudflare deployment. No publishing
or push is part of this change. Other regions are deferred.
