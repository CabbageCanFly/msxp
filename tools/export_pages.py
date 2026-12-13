"""Build the public-only static frontend for Cloudflare Pages.

    python tools/export_pages.py --api-origin https://api.example.org [--out dist/pages]
    MSXP_API_ORIGIN=https://api.example.org python tools/export_pages.py

Standard library only: Cloudflare's build image has Python but not this project's
dependencies. Only the files named in PAGES and STATIC are exported; everything else
under src/exp_tracker/web (admin, diagnostics, shadow viewer, demo) stays private.
The API origin comes from --api-origin, else MSXP_API_ORIGIN; there is no default, so a
build never silently points at a guessed backend. Canonical, link-preview and sitemap URLs name
--site-origin, else MSXP_SITE_ORIGIN, else https://msxp.pages.dev.
See docs/cloudflare-pages-deployment.md.
"""

import argparse
from datetime import datetime, timezone
from functools import cache
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'src' / 'exp_tracker' / 'web'
DEFAULT_OUT = ROOT / 'dist' / 'pages'
# Lets a rerun replace its own previous output, and nothing else.
MARKER = '.msxp-pages-export'
# Same exact-origin rule as exp_tracker.api.server.ORIGIN (a test keeps them identical): https, or http only for localhost.
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
ORIGIN = re.compile(rf"https://{LABEL}(?:\.{LABEL})+(?::[0-9]{{1,5}})?|http://(?:localhost|127\.0\.0\.1)(?::[0-9]{{1,5}})?")

# Exported path -> source under web/. Anything not listed is never published.
PAGES = {'index.html': 'tracker.html', 'player.html': 'player.html', 'live-overlay.html': 'live-overlay.html',
         'local.html': 'local.html', 'local-overlay.html': 'local-overlay.html', 'exp-table.html': 'exp-table.html'}
STATIC = ('town-background.js', 'number-tween.js', 'overlay-style.js', 'overlay-stats.js', 'exp-bars.js', 'username-history.js', 'product.js', 'product.css', 'leaderboard.css', 'live-overlay.css', 'steely.png', 'sleepywood.webp', 'sleepywood-forest.webp',
          'app.webmanifest', 'icons/steely.svg', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/icon-maskable-512.png', 'icons/apple-touch-icon.png',
          'kerning.webp', 'kerning-sky.webp', 'forgotten-hollow.webp', 'happyville.webp', 'happyville-lights.svg', 'happyville-sleigh.webp', 'happyville-sky-mask.webp',
          'fonts/fredoka-latin.woff2', 'fonts/nunito-latin.woff2', 'fonts/OFL-Fredoka.txt', 'fonts/OFL-Nunito.txt',
          *sorted(f'mobs/{p.name}' for p in WEB.glob('mobs/*.*')),  # Wandering mob sprites; the folder holds only these.
          *sorted(f'jobs/{p.name}' for p in WEB.glob('jobs/*.png')),  # Job skill icons.
          *sorted(f'classes/{p.name}' for p in WEB.glob('classes/*.gif')),  # Class badges for the home job filter.
          # The browser-only personal tracker (/local) and its self-hosted OCR runtime (docs/local-tracker.md).
          *sorted(f'local/{p.name}' for p in WEB.glob('local/*.*')),
          *sorted(f'local/vendor/{p.name}' for p in WEB.glob('local/vendor/*.*')),
          *sorted(f'local/items/{p.name}' for p in WEB.glob('local/items/*.*')),  # Pickup tracker item list and icon sheets.
          'local/community-exp.json')
# Exported files that live outside web/: the local tracker reads the same EXP table as the Python tracker.
DATA = {'local/community-exp.json': ROOT / 'src' / 'exp_tracker' / 'data' / 'community-exp-v2.json'}
# Developer links kept in the shared HTML; [data-site=public] hides them and they 404 on Pages.
DEVELOPER_LINKS = {'/dev/streams', '/demo/leaderboard'}
# Status 200 rewrites keep the browser URL, so product.js still reads the channel from location.pathname
# (with or without a trailing slash). Anything unmatched gets 404.html.
REDIRECTS = ('/streams / 200', '/streams/ / 200', '/stream/:channel /player 200', '/stream/:channel/ /player 200',
             '/live/overlay/:channel /live-overlay 200', '/live/overlay/:channel/ /live-overlay 200',
             '/local/ /local 200', '/local/overlay /local-overlay 200', '/local/overlay/ /local-overlay 200', '/exp-table/ /exp-table 200')
ROUTES = {'/', '/streams', '/local', '/local/overlay', '/exp-table'}
# The public site the canonical, link-preview and sitemap URLs name; a fork sets --site-origin or MSXP_SITE_ORIGIN.
SITE = 'https://msxp.pages.dev'


def robots(site, origin):
    # The API serves the player-page sitemap from its live directory (server.py), so new streamers need no rebuild.
    return f'User-agent: *\nAllow: /\n\nSitemap: {site}/sitemap.xml\nSitemap: {origin}/sitemap.xml\n'


def sitemap(site):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + ''.join(f'  <url><loc>{site}{path}</loc></url>\n' for path in ('/', '/local', '/exp-table')) + '</urlset>\n')
# Cloudflare Web Analytics (enabled on the Pages project, which injects its beacon): its script and its report.
ANALYTICS_SCRIPT, ANALYTICS_REPORT = 'https://static.cloudflareinsights.com', 'https://cloudflareinsights.com'
# The local tracker compiles WebAssembly (OCR) in a same-origin worker. Its only API request is one visit ping per
# page load (app.js), which carries no data: the API host's access log counts /local visits.
LOCAL_PATHS = ('/local', '/local/*', '/local-overlay', '/static/local/*')


def local_policy(origin):
    return (f"default-src 'self'; script-src 'self' 'wasm-unsafe-eval' {ANALYTICS_SCRIPT}; worker-src 'self'; "
            f"connect-src 'self' {origin} {ANALYTICS_REPORT}; object-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'none'")
CACHED = ('/static/fonts/*', '/static/icons/*', '/static/steely.png', '/static/sleepywood.webp', '/static/sleepywood-forest.webp',
          '/static/kerning.webp', '/static/kerning-sky.webp', '/static/forgotten-hollow.webp', '/static/happyville.webp', '/static/happyville-lights.svg', '/static/happyville-sleigh.webp', '/static/happyville-sky-mask.webp', '/static/mobs/*', '/static/jobs/*', '/static/classes/*', '/static/local/vendor/*', '/static/local/items/*')
NOT_FOUND = '''<!doctype html>
<html lang="en" data-site="public"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Not found · EXP Tracker</title><link rel="icon" href="/static/steely.png" type="image/png">
<link rel="stylesheet" href="/static/leaderboard.css"><link rel="stylesheet" href="/static/product.css"></head>
<body class="product"><main>
  <header class="masthead"><a class="brand" href="/"><img class="emblem" src="/static/steely.png" width="42" height="42" alt=""><div><strong>msxp.pages.dev</strong><span>EXP Tracker · MapleStory Classic</span></div></a></header>
  <section class="board"><header class="board-header"><h2>✦ Page not found</h2></header><div class="toolbar"><p>This page doesn't exist. <a href="/">Back to the player list</a></p></div></section>
</main></body></html>
'''


def api_origin(value):
    if not isinstance(value, str) or not ORIGIN.fullmatch(value):
        raise ValueError(f'API origin must be an exact https://host[:port] origin (http only for localhost), got {value!r}')
    return value


def source(name):
    if name in DATA:return DATA[name].read_bytes()
    path = WEB / name
    # Allowlisted names only; a symlink could publish something outside web/.
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(WEB.resolve()):
        raise ValueError(f'Missing or unsafe source file: {path}')
    return path.read_bytes()


def exp_rows():
    """The EXP table page's rows, written into the HTML so search engines read them without running scripts."""
    to_next, rows, total = json.loads(DATA['local/community-exp.json'].read_bytes())['to_next'], [], 0
    for level in range(1, 1000):
        need = to_next.get(str(level))
        rows.append(f'<tr id="lv-{level}"><th scope="row">{level}</th><td>{f"{need:,}" if need else "—"}</td><td>{total:,}</td></tr>')
        if not need:return '\n'.join(rows)
        total += need


@cache
def updated():
    """When the deployed site last changed: the built commit's date, else the build's (no git in the build).
    Written into the About popups at build time, so no visitor's page load asks GitHub or anyone else."""
    try:
        commit = subprocess.run(['git', 'log', '-1', '--format=%cI'], cwd=ROOT, capture_output=True, text=True, timeout=10, check=True)
        when = datetime.fromisoformat(commit.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        when = datetime.now(timezone.utc)
    day = when.date()  # The committer's own calendar day, as git records it (UTC would often show tomorrow's date).
    return f' · Updated <time datetime="{day.isoformat()}">{day:%b} {day.day}, {day.year}</time>'


def page(name, origin, site=SITE):
    body = source(name)
    body = body.replace(b'<!-- site-updated -->', updated().encode(), 1)
    if name == 'exp-table.html':
        if body.count(b'<!-- exp-rows -->') != 1:raise ValueError(f'{name}: expected one <!-- exp-rows --> placeholder')
        body = body.replace(b'<!-- exp-rows -->', exp_rows().encode())
    tag = b'<html lang="en">'
    if body.count(tag) != 1:raise ValueError(f'{name}: expected exactly one {tag.decode()}')
    # The same public-site attribute the Python server adds in public-only mode, plus the API origin.
    body = body.replace(tag, f'<html lang="en" data-site="public" data-api="{origin}">'.encode(), 1)
    return body.replace(SITE.encode(), site.encode())  # Canonical and link-preview URLs; the visible brand text stays.


def headers(origin):
    policy = (f"default-src 'self'; script-src 'self' {ANALYTICS_SCRIPT}; connect-src 'self' {origin} {ANALYTICS_REPORT}; "
              "object-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'none'")
    lines = ['/*', f'  Content-Security-Policy: {policy}', '  X-Content-Type-Options: nosniff',
             '  Referrer-Policy: strict-origin-when-cross-origin']
    # '!' detaches the site-wide policy so these paths get their own (Cloudflare _headers syntax).
    for path in LOCAL_PATHS:lines += [path, '  ! Content-Security-Policy', f'  Content-Security-Policy: {local_policy(origin)}']
    for path in CACHED:lines += [path, '  Cache-Control: public, max-age=86400']
    lines += ['/static/app.webmanifest', '  Content-Type: application/manifest+json', '  Cache-Control: no-cache']
    return '\n'.join(lines) + '\n'


def references(out, site=SITE):
    """Everything a page loads is an exported /static/ file on the site's own origin; only <a> links may go elsewhere."""
    problems = []
    for html in sorted(out.glob('*.html')):
        for tag, attributes in re.findall(r'<([a-z]+)\b([^>]*)>', html.read_text(encoding='utf-8')):
            for ref in re.findall(r'\b(?:href|src)="([^"]*)"', attributes):
                if tag == 'a' or tag == 'link' and 'rel="canonical"' in attributes and ref.startswith(site + '/'):
                    if ref == '#' or ref.startswith('https://') or ref in ROUTES or ref in DEVELOPER_LINKS:continue
                elif ref.startswith('/static/') and (out / ref[1:]).is_file():continue
                problems.append(f'{html.name}: <{tag}> {ref}')
    for css in sorted(out.glob('static/*.css')):
        text = css.read_text(encoding='utf-8')
        if '@import' in text:problems.append(f'{css.name}: @import')
        for ref in re.findall(r'url\(([^)]*)\)', text):
            file = (css.parent / ref.strip('\'"')).resolve()
            if ':' in ref or not file.is_relative_to(out.resolve() / 'static') or not file.is_file():problems.append(f'{css.name}: {ref}')
    if problems:raise ValueError('Unresolved or external references: ' + ', '.join(problems))


def export(out, origin, site=SITE):
    origin = api_origin(origin)
    if not isinstance(site, str) or not ORIGIN.fullmatch(site):
        raise ValueError(f'Site origin must be an exact https://host[:port] origin (http only for localhost), got {site!r}')
    out = Path(out).resolve()
    if out.exists():
        if not out.is_dir() or any(out.iterdir()) and not (out / MARKER).is_file():
            raise ValueError(f'Refusing to replace {out}: not empty and not a previous export')
        shutil.rmtree(out)
    files = {name: page(src, origin, site) for name, src in PAGES.items()}
    files.update({f'static/{name}': source(name) for name in STATIC})
    files.update({'404.html': NOT_FOUND.encode(), '_redirects': ('\n'.join(REDIRECTS) + '\n').encode(),
                  '_headers': headers(origin).encode(), 'robots.txt': robots(site, origin).encode(),
                  'sitemap.xml': sitemap(site).encode(), MARKER: b'Generated by tools/export_pages.py; safe to delete.\n'})
    for name, body in sorted(files.items()):
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(body)
    references(out, site)
    return sorted(files)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--api-origin', default=os.environ.get('MSXP_API_ORIGIN'), help='Public API origin; or set MSXP_API_ORIGIN')
    cli.add_argument('--site-origin', default=os.environ.get('MSXP_SITE_ORIGIN') or SITE, help=f'Public site origin for canonical and sitemap URLs; or set MSXP_SITE_ORIGIN (default {SITE})')
    cli.add_argument('--out', type=Path, default=DEFAULT_OUT)
    args = cli.parse_args(argv)
    if not args.api_origin:
        print('Pages export failed: set --api-origin or MSXP_API_ORIGIN to the public API origin, e.g. https://api.example.org', file=sys.stderr)
        return 1
    try:
        files = export(args.out, args.api_origin, args.site_origin)
    except (OSError, ValueError) as error:
        print(f'Pages export failed: {error}', file=sys.stderr)
        return 1
    print(f'Exported {len(files)} files to {args.out.resolve()} (API {args.api_origin})')
    for name in files:print(f'  {name}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
