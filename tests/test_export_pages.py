"""Public-only Cloudflare Pages export: allowlisted files, routes, API origin and safe rebuilds."""
from datetime import datetime, timezone
from io import BytesIO
import json
import re
import sys
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from PIL import Image

from exp_tracker.api import server

sys.path.insert(0, str(Path(__file__).parents[1] / 'tools'))
import character_demo  # noqa: E402
import export_pages  # noqa: E402
import preview_pages  # noqa: E402

API = 'https://api.example.org'  # Illustrative; the real API hostname is supplied at build time.
EXPECTED = {'.msxp-pages-export', '404.html', '_headers', '_redirects', 'robots.txt', 'sitemap.xml', 'index.html', 'live-overlay.html', 'player.html',
            'static/app.webmanifest', 'static/icons/steely.svg', 'static/icons/icon-192.png', 'static/icons/icon-512.png',
            'static/icons/icon-maskable-512.png', 'static/icons/apple-touch-icon.png',
            'static/fonts/OFL-Fredoka.txt', 'static/fonts/OFL-Nunito.txt', 'static/fonts/fredoka-latin.woff2',
            'static/fonts/nunito-latin.woff2', 'static/leaderboard.css', 'static/live-overlay.css', 'static/product.css',
            'static/product.js', 'static/town-background.js', 'static/number-tween.js', 'static/overlay-style.js', 'static/username-history.js', 'static/overlay-stats.js', 'static/exp-bars.js', 'static/steely.png', 'static/sleepywood.webp', 'static/sleepywood-forest.webp',
            'static/kerning.webp', 'static/kerning-sky.webp', 'static/forgotten-hollow.webp', 'static/happyville.webp', 'static/happyville-lights.svg', 'static/happyville-sleigh.webp', 'static/happyville-sky-mask.webp'} | {f'static/mobs/{p.name}' for p in (export_pages.WEB / 'mobs').glob('*.*')} \
    | {f'static/jobs/{p.name}' for p in (export_pages.WEB / 'jobs').glob('*.png')}     | {f'static/classes/{p.name}' for p in (export_pages.WEB / 'classes').glob('*.gif')}     | {'local.html', 'local-overlay.html', 'exp-table.html', 'static/local/community-exp.json'}     | {f'static/local/{p.relative_to(export_pages.WEB / "local").as_posix()}' for p in (export_pages.WEB / 'local').rglob('*.*')}
ROUTES = ['/streams / 200', '/streams/ / 200', '/stream/:channel /player 200', '/stream/:channel/ /player 200',
          '/live/overlay/:channel /live-overlay 200', '/live/overlay/:channel/ /live-overlay 200',
          '/local/ /local 200', '/local/overlay /local-overlay 200', '/local/overlay/ /local-overlay 200', '/exp-table/ /exp-table 200']


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()}


def get(url, origin=None):
    try:
        with urlopen(Request(url, headers={'Origin': origin} if origin else {}), timeout=30) as response:
            return response.status, response.read(), response.headers
    except HTTPError as error:return error.code, error.read(), error.headers


@pytest.fixture
def out(tmp_path):
    path = tmp_path / 'pages'
    export_pages.export(path, API)
    return path


def test_export_contains_exactly_the_public_allowlist_and_is_repeatable(out):
    first = tree(out)
    assert set(first) == EXPECTED
    assert export_pages.export(out, API) == sorted(EXPECTED)  # A rerun replaces its own output.
    assert tree(out) == first
    # Sources are copied byte for byte; the pages gain only the public attributes and the About popup's updated date.
    web = export_pages.WEB
    assert first['static/product.js'] == (web / 'product.js').read_bytes()
    for name in ('sleepywood.webp', 'sleepywood-forest.webp', 'kerning.webp', 'kerning-sky.webp', 'forgotten-hollow.webp', 'happyville.webp', 'happyville-lights.svg', 'happyville-sleigh.webp', 'happyville-sky-mask.webp'):
        assert first[f'static/{name}'] == (web / name).read_bytes()
        assert f'/static/{name}\n  Cache-Control: public, max-age=86400' in first['_headers'].decode()
    assert first['player.html'] == (web / 'player.html').read_bytes().replace(
        b'<html lang="en">', f'<html lang="en" data-site="public" data-api="{API}">'.encode(), 1).replace(
        b'<!-- site-updated -->', export_pages.updated().encode(), 1)


def test_private_and_developer_files_are_never_exported(out):
    names = set(tree(out))
    for private in ('admin', 'shadow', 'diagnostics', 'streams', 'overlay.js', 'overlay.css', 'leaderboard.html', 'leaderboard.js', '.py', '.sqlite', '.json', '.env'):
        # The two public JSON files: the community EXP table and the monster-drop item list (local tracker).
        assert not any(private in name.replace('live-overlay', '') for name in names - {'static/local/community-exp.json', 'static/local/items/items.json'}), private
    assert (out / 'static/local/community-exp.json').read_bytes() == (export_pages.ROOT / 'src/exp_tracker/data/community-exp-v2.json').read_bytes()
    text = b'\n'.join(tree(out).values())
    assert b'8766' not in text and b'/admin' not in text and b'/dev/api' not in text


def test_install_manifest_and_apple_icons_resolve_on_every_main_page(out, preview):
    for name in ('index.html', 'player.html', 'local.html', 'exp-table.html'):
        html = (out / name).read_text(encoding='utf-8')
        assert '<link rel="manifest" href="/static/app.webmanifest">' in html
        assert '<link rel="apple-touch-icon" sizes="180x180" href="/static/icons/apple-touch-icon.png">' in html
        assert '<meta name="apple-mobile-web-app-capable" content="yes">' in html
    status, body, headers = get(preview + '/static/app.webmanifest')
    assert status == 200 and headers['Content-Type'].startswith('application/manifest+json')
    manifest = json.loads(body)
    assert manifest['id'] == manifest['start_url'] == manifest['scope'] == '/'
    assert manifest['display'] == 'standalone' and manifest['short_name'] == 'msxp'
    assert manifest['background_color'] == manifest['theme_color'] == '#101b32'
    assert {(row['sizes'], row['purpose']) for row in manifest['icons']} == {
        ('192x192', 'any'), ('512x512', 'any'), ('512x512', 'maskable')}
    for icon in [*manifest['icons'], {'src': '/static/icons/apple-touch-icon.png', 'sizes': '180x180'}]:
        status, png, headers = get(preview + icon['src'])
        assert status == 200 and headers['Content-Type'].startswith('image/png')
        image = Image.open(BytesIO(png)).convert('RGBA')
        assert image.size == tuple(map(int, icon['sizes'].split('x')))
        assert image.getextrema()[3] == (255, 255)  # Avoid OS-chosen colours behind transparent icons.
        assert len(image.getcolors(image.width * image.height)) > 10
        if icon.get('purpose') == 'maskable':
            # Android may crop everything outside the central circle with radius 40%.
            background, centre = image.getpixel((0, 0)), image.width / 2
            for y in range(image.height):
                for x in range(image.width):
                    if image.getpixel((x, y)) != background:
                        assert (x + .5 - centre) ** 2 + (y + .5 - centre) ** 2 <= (centre * .8) ** 2


def test_pages_load_only_their_own_static_files_and_developer_links_stay_hidden(out):
    export_pages.references(out)  # Raises on any unresolved or external resource.
    for name in ('index.html', 'player.html', 'live-overlay.html'):
        html = (out / name).read_text(encoding='utf-8')
        assert html.count(f'data-site="public" data-api="{API}"') == 1
        loaded = [ref for tag, attrs in re.findall(r'<([a-z]+)\b([^>]*)>', html) if tag != 'a' and 'rel="canonical"' not in attrs for ref in re.findall(r'\b(?:href|src)="([^"]*)"', attrs)]
        assert loaded and all(ref.startswith('/static/') for ref in loaded), name
    assert '[data-site=public] .dev-link { display:none; }' in (out / 'static/product.css').read_text(encoding='utf-8')
    # A third-party script, stylesheet or font would fail the build.
    for page, bad in (('index.html', '<script src="https://cdn.example.org/x.js"></script>'), ('player.html', '<link rel="stylesheet" href="//cdn.example.org/x.css">')):
        original = (out / page).read_text(encoding='utf-8')
        (out / page).write_text(original.replace('</head>', bad + '</head>'), encoding='utf-8')
        with pytest.raises(ValueError, match='external'):export_pages.references(out)
        (out / page).write_text(original, encoding='utf-8')
    css = out / 'static/product.css'
    css.write_text(css.read_text(encoding='utf-8') + '\n.x{background:url(https://cdn.example.org/a.png)}', encoding='utf-8')
    with pytest.raises(ValueError, match='external'):export_pages.references(out)


def test_product_js_contacts_only_the_configured_api_origin():
    source = (export_pages.WEB / 'product.js').read_text(encoding='utf-8')
    # All three request paths use the configured origin; daily history is separate from live polling.
    assert re.findall(r'fetch\(([^,]*),', source) == ["'/static/local/community-exp.json'",
        '`${apiOrigin}/api/players/${encodeURIComponent(channel)}/daily-history?character=${id}&days=365`',
        "String(query)?`${endpoint}?${query}`:endpoint", '`${apiOrigin}/api/players/${encodeURIComponent(channel)}/history`']
    # The EXP table popup and the level planner are the modules loaded on demand, from this site.
    assert re.findall(r'import\(([^)]*)\)', source) == ["'/static/local/exp-table.js'", "'/static/local/level-plan.js'"]
    assert re.search(r"const endpoint=channel\?`\$\{apiOrigin\}/api/players/\$\{encodeURIComponent\(channel\)\}`:`\$\{apiOrigin\}/api/players`;", source)
    for channel in ('XMLHttpRequest', 'WebSocket', 'EventSource', 'sendBeacon', 'importScripts', 'new Image'):
        assert channel not in source, channel
    # Loaded URLs besides the API: the overlay preview, mob sprites, decoded town layers and job icons, all same-origin.
    assert set(re.findall(r'\.src=([^;]*);', source)) == {'url', "sprite(slug,'move')", "sprite(slug,'hit')", "sprite(slug,'die')", "sprite(pick(BOSSES),'stand')",
                                                         'jobSrc(job)', 'jobBadgeSrc(pick)', 'jobBadgeSrc(value)'}
    scenery = (export_pages.WEB / 'town-background.js').read_text(encoding='utf-8')
    assert re.findall(r'\.src\s*=\s*([^;]*);', scenery) == ['`/static/${file}`']
    for page in ('tracker.html', 'player.html', 'local.html', 'exp-table.html'):
        html = (export_pages.WEB / page).read_text(encoding='utf-8')
        assert html.count('/static/town-background.js') == 1
        assert 'class="brand-hat"' in html
        assert html.count('class="sky" aria-hidden="true"') == 1
    assert 'return `${location.origin}/live/overlay/${encodeURIComponent(channel)}' in source and "sprite=(slug,action)=>`/static/mobs/${slug}-${action}.${slug==='slime'?'webp':'gif'}`" in source
    # Absolute URLs are only outbound links and the SVG namespace, never fetched.
    assert set(re.findall(r'https?://[^`\'"$/]+', source)) == {'https://www.twitch.tv', 'http://www.w3.org'}


def test_mob_sprites_match_the_names_product_js_uses():
    source = (export_pages.WEB / 'product.js').read_text(encoding='utf-8')
    walkers, bosses = (re.findall(r"'([a-z-]+)'", group) for group in re.search(r'const MOBS=\[([^\]]*)\],BOSSES=\[([^\]]*)\]', source).groups())
    wanted = {f'{slug}-{action}.{"webp" if slug == "slime" else "gif"}' for slug in walkers for action in ('move', 'hit', 'die')} | {f'{slug}-stand.gif' for slug in bosses}
    # A typo would 404 silently in the browser; a stray file would be published unused.
    assert walkers and bosses and {p.name for p in (export_pages.WEB / 'mobs').iterdir()} == wanted


def test_robots_and_sitemap_point_search_engines_at_the_public_pages(out, tmp_path):
    # The static entry pages, plus the API's live player-page sitemap (server.py), so new streamers need no rebuild.
    robots = (out / 'robots.txt').read_text(encoding='utf-8')
    assert re.findall(r'^Sitemap: (\S+)$', robots, re.M) == ['https://msxp.pages.dev/sitemap.xml', f'{API}/sitemap.xml']
    assert re.findall(r'<loc>([^<]+)</loc>', (out / 'sitemap.xml').read_text(encoding='utf-8')) == ['https://msxp.pages.dev/', 'https://msxp.pages.dev/local', 'https://msxp.pages.dev/exp-table']
    # The EXP table page carries every level as HTML (no script needed), ending on the level after the last requirement.
    table = (out / 'exp-table.html').read_text(encoding='utf-8')
    assert '<tr id="lv-90"><th scope="row">90</th><td>11,938,059</td><td>103,322,764</td></tr>' in table
    assert re.findall(r'<tr id="lv-(\d+)"', table) == [str(n) for n in range(1, 101)] and '<!-- exp-rows -->' not in table
    for name in ('live-overlay.html', 'local-overlay.html'):assert '<meta name="robots" content="noindex">' in (out / name).read_text(encoding='utf-8')
    # A fork names its own site; canonical and link-preview URLs follow, the visible brand text stays.
    fork = tmp_path / 'fork'
    export_pages.export(fork, API, 'https://fork.example.org')
    index = (fork / 'index.html').read_text(encoding='utf-8')
    assert '<link rel="canonical" href="https://fork.example.org/">' in index and 'https://msxp.pages.dev' not in index
    assert '>msxp.pages.dev</strong>' in index
    assert 'Sitemap: https://fork.example.org/sitemap.xml' in (fork / 'robots.txt').read_text(encoding='utf-8')
    assert '<loc>https://fork.example.org/local</loc>' in (fork / 'sitemap.xml').read_text(encoding='utf-8')
    with pytest.raises(ValueError, match='Site origin'):export_pages.export(tmp_path / 'bad', API, 'https://fork.example.org/')


def test_cloudflare_rewrites_keep_public_routes_and_nothing_else(out):
    assert (out / '_redirects').read_text(encoding='utf-8').splitlines() == ROUTES
    headers = (out / '_headers').read_text(encoding='utf-8')
    # default-src 'self' keeps scripts, styles, fonts, images and frames on the Pages origin; only the API and
    # Cloudflare Web Analytics (its beacon script and its report) are added.
    assert (f"default-src 'self'; script-src 'self' https://static.cloudflareinsights.com; "
            f"connect-src 'self' {API} https://cloudflareinsights.com;") in headers and "frame-ancestors 'self'" in headers


@pytest.fixture
def preview(out):
    httpd = preview_pages.PreviewServer(('127.0.0.1', 0), preview_pages.handler(out.resolve()))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{httpd.server_port}'
    httpd.shutdown();httpd.server_close()


def test_preview_serves_nested_routes_with_intact_urls_and_404s_developer_paths(preview):
    for path, marker in (('/', b'data-view="board"'), ('/streams', b'data-view="board"'), ('/streams/', b'data-view="board"'),
                         ('/stream/some_channel?character=3', b'data-view="player"'), ('/stream/some_channel/', b'data-view="player"'),
                         ('/live/overlay/some_channel?layout=rates&theme=day', b'data-view="overlay"'), ('/live/overlay/some_channel/', b'data-view="overlay"')):
        status, body, headers = get(preview + path)
        assert status == 200 and marker in body, path
        assert f"connect-src 'self' {API}" in headers['Content-Security-Policy']
    for path in ('/dev/streams', '/demo/leaderboard', '/dashboard/some_channel', '/admin', '/api/players', '/overlay/some_channel',
                 '/stream/a/b', '/stream/', '/live/overlay/', '/static/admin.js', '/static/diagnostics.js', '/../README.md'):
        status, body, _ = get(preview + path)
        assert status == 404 and b'Page not found' in body, path
    assert get(preview + '/static/fonts/nunito-latin.woff2')[2]['Cache-Control'] == 'public, max-age=86400'


def test_live_preview_reads_saved_source_edits_without_export_or_restart(out, tmp_path, monkeypatch):
    web = tmp_path / 'web'
    web.mkdir()
    original = (export_pages.WEB / 'tracker.html').read_bytes()
    (web / 'tracker.html').write_bytes(original)
    (web / 'product.css').write_bytes(b'body {color:red}')
    (web / 'private-notes.txt').write_bytes(b'private')
    monkeypatch.setattr(export_pages, 'WEB', web)
    httpd = preview_pages.PreviewServer(('127.0.0.1', 0), preview_pages.handler(out.resolve(), API))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    site = f'http://127.0.0.1:{httpd.server_port}'
    try:
        assert get(site + '/static/product.css')[1] == b'body {color:red}'
        (web / 'product.css').write_bytes(b'body {color:blue}')
        _, body, headers = get(site + '/static/product.css')
        assert body == b'body {color:blue}' and headers['Cache-Control'] == 'no-store'
        (web / 'tracker.html').write_bytes(original.replace(b'Player List', b'Edited heading'))
        _, body, headers = get(site + '/')
        assert b'Edited heading' in body and f'data-api="{API}"'.encode() in body
        assert headers['Cache-Control'] == 'no-store'
        assert get(site + '/static/private-notes.txt')[0] == 404
        assert (out / 'static/product.css').read_bytes() != b'body {color:blue}'
    finally:
        httpd.shutdown();httpd.server_close()


def test_demo_preview_ctrl_c_closes_both_servers_and_removes_temporary_database(tmp_path, monkeypatch, capsys):
    started, databases = [], []
    create, with_api = character_demo.create, preview_pages.with_api
    def demo(**kwargs):
        databases.append(kwargs['path'])
        return create(**kwargs)
    def start(*args, **kwargs):
        result = with_api(*args, **kwargs)
        started.extend(result)
        return result
    def stop(self):raise KeyboardInterrupt
    monkeypatch.setattr(character_demo, 'create', demo)
    monkeypatch.setattr(preview_pages, 'with_api', start)
    monkeypatch.setattr(preview_pages.PreviewServer, 'serve_forever', stop)
    assert preview_pages.main(['--demo', '--live', '--dir', str(tmp_path / 'pages')]) == 0
    assert len(started) == 2 and all(s.socket.fileno() == -1 for s in started)
    statuses=started[1].twitch_availability.snapshot([])
    assert statuses['synthetic_demo']['status']=='live' and statuses['synthetic_demo']['started_at']
    assert statuses['synthetic_quiet']['status']=='offline' and statuses['synthetic_quiet']['started_at'] is None
    assert len(databases) == 1 and not databases[0].parent.exists()
    output = capsys.readouterr().out
    assert 'Ctrl+C' in output and 'refresh' in output and '?background=kerning' in output


def test_demo_live_loop_uses_only_its_supplied_database_and_stops(monkeypatch, tmp_path):
    from types import SimpleNamespace
    calls = []
    class Stop:
        stopped = False
        def is_set(self):return self.stopped
        def wait(self, seconds):
            calls.append(seconds)
            self.stopped = True
    class Store:
        def __init__(self, path):calls.append(path)
        def __enter__(self):return self
        def __exit__(self, *args):pass
    monkeypatch.setattr(character_demo, 'Store', Store)
    monkeypatch.setattr(character_demo, 'tick', lambda store, **kwargs: {'synthetic_demo': 'run-1'})
    server = SimpleNamespace(active_run_ids=set(), coordinator_status={})
    path = tmp_path / 'demo.sqlite3'
    character_demo.live_loop(server, path=path, stop=Stop())
    assert calls == [path, character_demo.LIVE_SECONDS]
    assert server.active_run_ids == {'run-1'}
    assert server.coordinator_status['synthetic_demo']['state'] == 'waiting'


def test_live_preview_requires_a_local_api():
    with pytest.raises(SystemExit):preview_pages.main(['--live'])


def test_local_preview_uses_os_assigned_ports_and_its_own_api(tmp_path, monkeypatch):
    database = tmp_path / 'demo.sqlite3'
    character_demo.create(now=datetime.now(timezone.utc), path=database, characters=1)
    preview, api = preview_pages.with_api(database, tmp_path / 'pages-local')
    for httpd in (preview, api):threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        site, origin = f'http://127.0.0.1:{preview.server_port}', f'http://127.0.0.1:{api.server_port}'
        assert preview.server_port != api.server_port and not preview.allow_reuse_address
        status, body, _ = get(site + '/stream/synthetic_demo')
        assert status == 200 and f'data-api="{origin}"'.encode() in body
        for path in ('/api/players', '/api/players/synthetic_demo', '/api/players/synthetic_demo/history'):
            status, body, headers = get(origin + path, site)
            # 503 warming_up is a normal first answer; CORS headers are present either way.
            assert status in (200, 503) and headers['Access-Control-Allow-Origin'] == site, path
            assert status == 200 or json.loads(body)['error'] == 'warming_up'
        assert get(origin + '/api/players', 'https://elsewhere.example.org')[2]['Access-Control-Allow-Origin'] is None
        assert get(origin + '/stream/synthetic_demo')[0] == 200  # The API server is public-only, never the admin server.
        assert get(origin + '/dev/streams')[0] == 404
    finally:
        for httpd in (preview, api):httpd.shutdown();httpd.server_close()


@pytest.mark.parametrize('origin', ['http://api.example.org', 'https://api.example.org/', 'https://api.example.org/api', 'https://*.example.org',
                                    'javascript:alert(1)', 'https://API.example.org', '', 'https://api.example.org" onload="x'])
def test_malformed_api_origins_fail_clearly(tmp_path, origin):
    with pytest.raises(ValueError, match='API origin'):export_pages.export(tmp_path / 'pages', origin)
    assert not (tmp_path / 'pages').exists()
    assert export_pages.main(['--api-origin', origin, '--out', str(tmp_path / 'pages')]) == 1


def test_a_missing_api_origin_fails_instead_of_guessing(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv('MSXP_API_ORIGIN', raising=False)
    assert export_pages.main(['--out', str(tmp_path / 'pages')]) == 1
    assert 'set --api-origin or MSXP_API_ORIGIN' in capsys.readouterr().err and not (tmp_path / 'pages').exists()
    with pytest.raises(TypeError):export_pages.export(tmp_path / 'pages')


def test_local_and_environment_origins_and_matching_server_rule(tmp_path, monkeypatch, capsys):
    assert export_pages.ORIGIN.pattern == server.ORIGIN.pattern
    export_pages.export(tmp_path / 'local', 'http://localhost:5000')
    assert b'data-api="http://localhost:5000"' in (tmp_path / 'local' / 'index.html').read_bytes()
    monkeypatch.setenv('MSXP_API_ORIGIN', 'https://api.example.org')
    assert export_pages.main(['--out', str(tmp_path / 'env')]) == 0
    assert b'data-api="https://api.example.org"' in (tmp_path / 'env' / 'player.html').read_bytes()
    assert 'API https://api.example.org' in capsys.readouterr().out
    assert export_pages.main(['--out', str(tmp_path / 'flag'), '--api-origin', 'https://other.example.org']) == 0  # The flag wins.
    assert b'data-api="https://other.example.org"' in (tmp_path / 'flag' / 'player.html').read_bytes()


def test_refuses_to_replace_a_directory_it_did_not_create(tmp_path):
    keep = tmp_path / 'pages' / 'notes.txt'
    keep.parent.mkdir();keep.write_text('mine')
    with pytest.raises(ValueError, match='Refusing'):export_pages.export(tmp_path / 'pages', API)
    assert keep.read_text() == 'mine'
    (tmp_path / 'file').write_text('x')
    with pytest.raises(ValueError, match='Refusing'):export_pages.export(tmp_path / 'file', API)


def test_backend_pages_stay_same_origin(tmp_path):
    # The server adds only data-site, so product.js keeps relative /api requests there.
    handler = server.Handler.__new__(server.Handler)
    handler.server = type('S', (), {'public_only': True})()
    assert b'data-api' not in handler.page('player.html') and b'data-site="public"' in handler.page('player.html')


def test_about_popover_is_identical_on_home_and_player_pages():
    # The static pages have no shared include, so the About text is duplicated; keep the copies in step.
    def about(page):
        html = (export_pages.WEB / page).read_text(encoding='utf-8')
        block = re.search(r'<div id="about".*?\n\s*</div>\n', html, re.S).group()
        return [line.strip() for line in block.splitlines()], html.count('popovertarget="about"')
    assert about('tracker.html') == about('player.html')


def test_about_motion_control_exists_on_every_public_page_and_exp_table_stays_simple():
    for name in ('tracker.html', 'player.html', 'local.html', 'exp-table.html'):
        text = (export_pages.WEB / name).read_text(encoding='utf-8')
        assert text.count('id="scenery-toggle"') == text.count('id="scenery-toggle-about"') == 1
        assert '<div class="about-actions"><button id="scenery-toggle-about"' in text
        assert 'aria-label="Town background and animations"' in text
    text = (export_pages.WEB / 'exp-table.html').read_text(encoding='utf-8')
    about = re.search(r'<div id="about".*?\n</div>', text, re.S).group()
    assert 'own formula' in about and 'level planner' in about
    assert '<a href="/">Twitch tracker</a>' in about
    assert '<a href="/local">Track your EXP</a>' in about
    assert 'github.com/cabbagecanfly/msxp' in about and '<!-- site-updated -->' in about
    assert 'An independent fan-made reference' not in about and 'Not affiliated' not in about
    intro = re.search(r'<p class="reading-info">.*?</p>', text, re.S).group()
    assert 'local-link' not in intro and 'local-tab' not in intro
    assert '/static/local/popover-guard.js' in text


def test_local_tracker_pages_get_their_own_policy_and_send_only_a_visit_ping(out, preview):
    """/local runs OCR (WebAssembly in a same-origin worker) and keeps readings in the browser; its only API request
    is one visit ping that carries no data."""
    headers = (out / '_headers').read_text(encoding='utf-8')
    policy = export_pages.local_policy(API)
    for path in export_pages.LOCAL_PATHS:
        assert f'{path}\n  ! Content-Security-Policy\n  Content-Security-Policy: {policy}' in headers
    assert f"connect-src 'self' {API} https://cloudflareinsights.com;" in policy
    for path, marker in (('/local', b'Start tracking'), ('/local/', b'Start tracking'), ('/local/overlay', b'local-overlay'),
                         ('/local/overlay?layout=rates', b'local-overlay')):
        status, body, response = get(preview + path)
        assert status == 200 and marker in body, path
        assert response['Content-Security-Policy'] == policy, path
    _, _, response = get(preview + '/static/local/vendor/worker.min.js')
    assert response['Content-Security-Policy'] == policy  # A worker gets its own script's policy.
    assert get(preview + '/static/local/vendor/tesseract-core-simd-lstm.wasm')[2]['Content-Type'] == 'application/wasm'
    assert "'wasm-unsafe-eval'" not in get(preview + '/')[2]['Content-Security-Policy']  # Other pages keep the strict policy.
    # Local modules fetch only same-origin static files; the API origin is read once, for the visit ping alone.
    readers = []
    for module in (export_pages.WEB / 'local').glob('*.js'):
        # The SVG namespace is an identifier, not a request.
        source = module.read_text(encoding='utf-8').replace("'http://www.w3.org/2000/svg'", "''")
        assert 'data-api' not in source and '/api/' not in source, module.name
        if 'dataset.api' in source:readers.append((module.name, source.count('dataset.api'), source.count('${api}')))
        assert set(re.findall(r"fetch\('([^']*)'", source)) <= {'/static/local/community-exp.json', '/static/local/items/items.json'}, module.name
        assert 'https://' not in source and 'http://' not in source, module.name
    # Only the two visit pings read the API origin: /local's and /exp-table's, each a data-free GET the host answers 404.
    assert sorted(readers) == [('app.js', 1, 1), ('exp-page.js', 1, 1)]
    assert "fetch(`${api}/ping/local`, {mode: 'no-cors', cache: 'no-store', credentials: 'omit'})" in (export_pages.WEB / 'local/app.js').read_text(encoding='utf-8')
    assert "fetch(`${api}/ping/exp-table`, {mode: 'no-cors', cache: 'no-store', credentials: 'omit'})" in (export_pages.WEB / 'local/exp-page.js').read_text(encoding='utf-8')


def test_about_popups_carry_the_deployed_commit_date_written_at_build_time(monkeypatch):
    class Done:
        stdout = '2026-11-27T20:15:00-05:00\n'
    monkeypatch.setattr(export_pages.subprocess, 'run', lambda *a, **k: Done())
    export_pages.updated.cache_clear()
    try:
        for name in ('tracker.html', 'player.html', 'local.html'):
            body = export_pages.page(name, API).decode()
            # The committer's calendar day (20:15 in Toronto stays the 27th, not UTC's 28th); static text, so loading a page asks no one.
            assert ' · Updated <time datetime="2026-11-27">Nov 27, 2026</time></p>' in body and '<!-- site-updated -->' not in body
        # No git in the build: the build's own date, never a failed build.
        monkeypatch.setattr(export_pages.subprocess, 'run', lambda *a, **k: (_ for _ in ()).throw(OSError('no git')))
        export_pages.updated.cache_clear()
        assert re.fullmatch(r' · Updated <time datetime="\d{4}-\d\d-\d\d">\w{3} \d{1,2}, \d{4}</time>', export_pages.updated())
    finally:
        export_pages.updated.cache_clear()
