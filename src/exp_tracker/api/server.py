"""Read-only leaderboard, player API, OBS overlay and developer views: python -m exp_tracker.api.server --db PATH."""

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
import sys
import threading
from urllib.parse import parse_qs, quote, unquote, urlsplit

from ..legacy import DIAGNOSTIC_ROUTE_ALIASES
from ..storage.store import Store
from ..evidence.diagnostic_log import DiagnosticLog
from ..history.diagnostics import Diagnostics, operation
from ..history.product import reading, PACE_TREND_SECONDS
from .publisher import Publisher
from ..history.pace_intervals import collect
from ..twitch.twitch_probe import StreamAvailability
from ..twitch.twitch_auth import AppTokens


WEB = Path(__file__).parents[1] / "web"
# Wandering mob sprites for product.js (credited in README); the folder holds only these GIF/WebP files.
MOB_ASSETS = {f"/static/mobs/{p.name}" for p in WEB.glob("mobs/*.*")}
# Skill icon per job (web/jobs/<slug>.png, named in data/jobs.json) and the old class badges for the home job filter.
JOB_ASSETS = {f"/static/{p.parent.name}/{p.name}" for p in (*WEB.glob("jobs/*.png"), *WEB.glob("classes/*.gif"))}
APP_ASSETS = {
    '/static/app.webmanifest': ('app.webmanifest', 'application/manifest+json'),
    '/static/icons/steely.svg': ('icons/steely.svg', 'image/svg+xml'),
    **{f'/static/icons/{name}': (f'icons/{name}', 'image/png') for name in
       ('icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'apple-touch-icon.png')},
}
ASSETS = {
    **APP_ASSETS,
    **{path: (path.removeprefix("/static/"), f"image/{path.rsplit('.', 1)[1]}") for path in MOB_ASSETS | JOB_ASSETS},
    "/static/overlay.css": ("overlay.css", "text/css"),
    "/static/live-overlay.css": ("live-overlay.css", "text/css"),
    "/static/leaderboard.css": ("leaderboard.css", "text/css"),
    "/static/leaderboard.svg": ("leaderboard.svg", "image/svg+xml"),
    "/static/steely.png": ("steely.png", "image/png"),
    "/static/sleepywood.webp": ("sleepywood.webp", "image/webp"),
    "/static/sleepywood-forest.webp": ("sleepywood-forest.webp", "image/webp"),
    "/static/kerning.webp": ("kerning.webp", "image/webp"),
    "/static/kerning-sky.webp": ("kerning-sky.webp", "image/webp"),
    "/static/forgotten-hollow.webp": ("forgotten-hollow.webp", "image/webp"),
    "/static/happyville.webp": ("happyville.webp", "image/webp"),
    "/static/happyville-lights.svg": ("happyville-lights.svg", "image/svg+xml"),
    "/static/happyville-sleigh.webp": ("happyville-sleigh.webp", "image/webp"),
    "/static/happyville-sky-mask.webp": ("happyville-sky-mask.webp", "image/webp"),
    "/static/fonts/fredoka-latin.woff2": ("fonts/fredoka-latin.woff2", "font/woff2"),
    "/static/fonts/nunito-latin.woff2": ("fonts/nunito-latin.woff2", "font/woff2"),
}
DIAGNOSTIC_ASSETS = {
    "/static/diagnostics.css": ("diagnostics.css", "text/css"),
    "/static/diagnostics.js": ("diagnostics.js", "text/javascript"),
}
DIRECTORY_ASSETS = {'/static/streams.js': ('streams.js','text/javascript')}
PRODUCT_ASSETS = {'/static/town-background.js':('town-background.js','text/javascript'),'/static/number-tween.js':('number-tween.js','text/javascript'),'/static/overlay-style.js':('overlay-style.js','text/javascript'),'/static/overlay-stats.js':('overlay-stats.js','text/javascript'),'/static/exp-bars.js':('exp-bars.js','text/javascript'),
                  '/static/local/popover-guard.js':('local/popover-guard.js','text/javascript'),'/static/local/share-link.js':('local/share-link.js','text/javascript'),
                  '/static/username-history.js':('username-history.js','text/javascript'),
                  '/static/product.css':('product.css','text/css'),'/static/product.js':('product.js','text/javascript')}
# Public-only mode also serves these shared assets; everything else outside the product is refused.
PUBLIC_ASSETS = {'/static/leaderboard.css', '/static/leaderboard.svg', '/static/overlay.css', '/static/live-overlay.css', '/static/steely.png',
                 '/static/sleepywood.webp', '/static/sleepywood-forest.webp',
                 '/static/kerning.webp', '/static/kerning-sky.webp', '/static/forgotten-hollow.webp', '/static/happyville.webp', '/static/happyville-lights.svg', '/static/happyville-sleigh.webp', '/static/happyville-sky-mask.webp',
                 '/static/fonts/fredoka-latin.woff2', '/static/fonts/nunito-latin.woff2'} | MOB_ASSETS | JOB_ASSETS | APP_ASSETS.keys()
# Unchanging binary assets may be cached briefly so page changes don't re-download them and re-flow text.
CACHED_ASSETS = {'/static/steely.png', '/static/sleepywood.webp', '/static/sleepywood-forest.webp',
                 '/static/kerning.webp', '/static/kerning-sky.webp', '/static/forgotten-hollow.webp', '/static/happyville.webp', '/static/happyville-lights.svg', '/static/happyville-sleigh.webp', '/static/happyville-sky-mask.webp',
                 '/static/fonts/fredoka-latin.woff2', '/static/fonts/nunito-latin.woff2'} | MOB_ASSETS | JOB_ASSETS
CHANNEL = re.compile(r"[A-Za-z0-9_]{1,25}")
REVISION = re.compile(r"[0-9a-f]{16}")  # publisher.revision()
# Exact browser origins allowed to read responses cross-origin (a separately hosted frontend).
# https only; plain http only for a local development origin. Never a wildcard.
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
ORIGIN = re.compile(rf"https://{LABEL}(?:\.{LABEL})+(?::[0-9]{{1,5}})?|http://(?:localhost|127\.0\.0\.1)(?::[0-9]{{1,5}})?")


class TrackerHTTPServer(ThreadingHTTPServer):
    # The socketserver default of 5 refused connections at 100 viewers while a build held the GIL.
    request_queue_size = 128

    def server_close(self):
        super().server_close()
        publisher=getattr(self,'publisher',None)
        if publisher:publisher.close()
        cache=getattr(self,'publication_cache',None)
        if cache and (not publisher or not publisher.thread or not publisher.thread.is_alive()):cache.close()
        availability=getattr(self,'twitch_availability',None)
        if availability:availability.auth.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        if not getattr(self.server, 'quiet', False):
            super().log_message(format, *args)

    def reply(self, status, body, content_type="application/json", headers=(), cache="no-store"):
        # Bytes are a body the publisher already serialized for every viewer.
        payload = json.dumps(body, allow_nan=False).encode() if content_type == "application/json" and not isinstance(body, bytes) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", cache)
        if status == 405:
            self.send_header("Allow", "GET")
        if self.server.cors_origins:
            # Every response, errors included: the frontend reads warming_up/unknown_channel bodies.
            self.send_header("Vary", "Origin")
            origin = self.headers.get("Origin")
            if origin in self.server.cors_origins:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Expose-Headers", "Retry-After")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        path = DIAGNOSTIC_ROUTE_ALIASES.get(path,path)
        dashboard = re.fullmatch(r"/dashboard/([^/]*)", path)
        diagnostic_api = re.fullmatch(r"/dev/api/streams/([^/]*)/diagnostics", path)
        history_api = re.fullmatch(r'/dev/api/streams/([^/]*)/(sessions|runs)',path)
        product_api=re.fullmatch(r'/api/players/([^/]*)',path)
        product_history=re.fullmatch(r'/api/players/([^/]*)/history',path)
        product_daily=re.fullmatch(r'/api/players/([^/]*)/daily-history',path)
        product_page=re.fullmatch(r'/(stream|live/overlay)/([^/]*)',path)
        product = path in ('/','/streams','/api/players','/sitemap.xml') or product_api or product_history or product_daily or product_page or path in PRODUCT_ASSETS
        if self.server.public_only and not (product or path in PUBLIC_ASSETS):
            # Deny by default: developer, shadow, trusted-state and demo routes do not exist here.
            self.reply(404,{'error':'not_found'});return
        if product:
            if not (self.server.diagnostic_dashboard or self.server.public_only):
                self.reply(404,{'error':'not_found'});return
            try:
                if path in PRODUCT_ASSETS:
                    name,kind=PRODUCT_ASSETS[path];self.reply(200,(WEB/name).read_bytes(),kind)
                elif path in ('/','/streams'):
                    self.reply(200,self.page('tracker.html'),'text/html')
                elif path=='/sitemap.xml':
                    # Lists the directory's player pages on the frontend, so search engines find new streamers without a
                    # frontend rebuild; the Pages robots.txt points here. No frontend origin configured: no sitemap.
                    if not self.server.site_origin:self.reply(404,{'error':'not_found'});return
                    publisher=self.server.publisher
                    if not publisher.background:publisher.settle()
                    with publisher.lock:
                        logins=sorted(publisher.directory_logins)
                        # Channels still warming up have no published roster yet: listed without <lastmod>.
                        seen={login:max((r['last_seen_at'] for r in entry.get('roster',()) if r.get('last_seen_at')),default=None)
                              for login in logins if (entry:=publisher.entries.get(login))}
                    self.reply(200,sitemap(self.server.site_origin,logins,seen),'application/xml',cache='public, max-age=3600')
                elif path=='/api/players':
                    # Requests only present published state; inline servers settle it first.
                    publisher=self.server.publisher
                    if not publisher.background:publisher.settle()
                    query=parse_qs(urlsplit(self.path).query);mode=query.get('mode', ['streamers'])
                    if mode not in (['streamers'], ['characters']):
                        self.reply(400,{'error':'invalid_mode'});return
                    # since names the list version this page holds; anything unrecognised gets the full list.
                    since=query.get('since',[''])[0]
                    self.reply(200,publisher.characters() if mode==['characters'] else publisher.homepage(since if REVISION.fullmatch(since) else None))
                else:
                    channel=(product_api or product_history or product_daily or product_page)[2 if product_page else 1].lower()
                    if not CHANNEL.fullmatch(channel):self.reply(400,{'error':'invalid_channel'});return
                    canonical,query=self.server.publisher.canonical(channel,urlsplit(self.path).query)
                    if canonical!=channel or query!=urlsplit(self.path).query:
                        route=product_api or product_history or product_daily or product_page
                        group=2 if product_page else 1
                        target=path[:route.start(group)]+canonical+path[route.end(group):]
                        self.reply(307,{},headers=[('Location',target+('?' + query if query else ''))]);return
                    if product_daily:
                        try:query=parse_qs(urlsplit(self.path).query,keep_blank_values=True,max_num_fields=4)
                        except ValueError:self.reply(400,{'error':'invalid_history_query'});return
                        if (query.keys()-{'character','days'} or any(len(v)!=1 for v in query.values())
                                or 'character' in query and not re.fullmatch(r'[1-9][0-9]{0,17}',query['character'][0])
                                or 'days' in query and not re.fullmatch(r'[1-9][0-9]{0,2}',query['days'][0])):
                            self.reply(400,{'error':'invalid_history_query'});return
                        days=int(query.get('days',['30'])[0])
                        if days>365:self.reply(400,{'error':'invalid_history_query'});return
                        from ..history.historical import daily_history
                        try:
                            with Store(self.server.database,read_only=True) as store:
                                body=daily_history(store,channel,character=int(query['character'][0]) if 'character' in query else None,
                                                   days=days,now=datetime.now(timezone.utc))
                        except LookupError:
                            self.reply(404,{'error':'unknown_character'});return
                        self.reply(200,body,cache='private, max-age=86400');return
                    if product_page:
                        with Store(self.server.database,read_only=True) as store:store._channel(channel)
                        self.reply(200,self.page('live-overlay.html' if product_page[1]=='live/overlay' else 'player.html'),'text/html')
                        return
                    publisher=self.server.publisher
                    if not publisher.background:publisher.settle()
                    if product_api:
                        query=parse_qs(urlsplit(self.path).query)  # The request line is already bounded.
                        # Revisions of the chart history and tracked packet the page already holds; anything else means none.
                        known=tuple(v[0] if (v:=query.get(name)) and len(v)==1 and re.fullmatch(r'[0-9a-f]{16}',v[0]) else None for name in ('history','tracked'))
                        # View-only: one of this channel's saved characters; never changes the selection.
                        view=query.get('character')
                        if view is not None and (len(view)!=1 or not re.fullmatch(r'[1-9][0-9]{0,17}',view[0])):
                            self.reply(400,{'error':'invalid_character'});return
                        try:body=publisher.character(channel,known,int(view[0]) if view else None)
                        except LookupError:
                            self.reply(404,{'error':'unknown_character'})
                            return
                    else:body=publisher.history(channel)
                    if body is None:
                        with Store(self.server.database,read_only=True) as store:store._channel(channel)  # Unknown: 404.
                        publisher.want(channel)
                        preview=publisher.preview(channel,int(view[0]) if product_api and view else None) if product_api else {}
                        self.reply(503,{'error':'warming_up','retry_after_seconds':2,**preview},headers=[('Retry-After','2')])
                    else:
                        self.reply(200,body)
            except ValueError as error:
                self.reply(404 if str(error)=='unknown channel' else 503,{'error':'unknown_channel' if str(error)=='unknown channel' else 'database_unavailable'})
            except sqlite3.Error:
                self.reply(503,{'error':'database_unavailable'})
        elif path in ('/dev/streams','/dev/api/streams') or path in DIRECTORY_ASSETS:
            if not self.server.diagnostic_dashboard:
                self.reply(404, {'error':'not_found'})
            elif path == '/dev/api/streams':
                try:
                    with self.server.directory_lock, Store(self.server.database,read_only=True) as store:
                        self.reply(200,Diagnostics(store).directory(self.server.directory_cache,
                            active_runs=self.server.active_run_ids.copy(),coordinator_status=self.server.coordinator_status.copy()))
                except (ValueError,sqlite3.Error):
                    self.reply(503,{'error':'database_unavailable'})
            else:
                name,kind = DIRECTORY_ASSETS.get(path,('streams.html','text/html'))
                self.reply(200,(WEB/name).read_bytes(),kind)
        elif dashboard or diagnostic_api or history_api:
            channel = (dashboard or diagnostic_api or history_api)[1].lower()
            if not self.server.diagnostic_dashboard:
                self.reply(404, {"error": "not_found"})
            elif not CHANNEL.fullmatch(channel):
                self.reply(400, {"error": "invalid_channel"})
            else:
                try:
                    with Store(self.server.database, read_only=True) as store:
                        channels = [row[0] for row in store.db.execute('SELECT login FROM streamers ORDER BY login')]
                        store._channel(channel)
                        query=parse_qs(urlsplit(self.path).query,keep_blank_values=True,max_num_fields=8)
                        allowed={'session','run','before','start','end'} if diagnostic_api or dashboard else {'session','before'} if history_api else set()
                        query={k:v for k,v in query.items() if k in allowed}
                        if any(len(v)!=1 or not v[0] for v in query.values()):
                            raise ValueError('Invalid history query')
                        for name in ('session','before'):
                            if name in query and (not re.fullmatch(r'[1-9][0-9]{0,17}',query[name][0])): raise ValueError('Invalid history cursor')
                        session=int(query['session'][0]) if 'session' in query else None
                        before=int(query['before'][0]) if 'before' in query else None
                        diagnostic=Diagnostics(store)
                        if diagnostic_api:
                            value=diagnostic.snapshot(channel,active_runs=self.server.active_run_ids.copy(),session_id=session,
                                before=before,run_id=query.get('run',[None])[0],start=query.get('start',[None])[0],end=query.get('end',[None])[0])
                            value['operation']=dict(state='historical_session') if value['historical'] else operation(value,self.server.coordinator_status.get(channel),datetime.now(timezone.utc))
                            recoveries=collect(value,now=datetime.now(timezone.utc),read=reading,max_interval_seconds=PACE_TREND_SECONDS)['recoveries']
                            for row in value['observations']:
                                row['conditional_percent']=next((r for r in recoveries if r['event_id']==row['event_id']),None)
                        elif history_api:
                            value=diagnostic.sessions(channel,before=before) if history_api[2]=='sessions' else diagnostic.runs(channel,session,before=before)
                    if dashboard:
                        self.reply(200, (WEB / 'diagnostics.html').read_bytes(), 'text/html')
                    else:
                        self.reply(200, value)
                except ValueError as error:
                    unknown = str(error) == 'unknown channel'
                    body = {'error': 'unknown_channel' if unknown else 'database_unavailable'}
                    if unknown:
                        body.update(message='This channel is not in the selected database. Check --db and the dashboard URL. Starting this server does not start capture.',
                                    configured_channels=channels)
                    query_error=not unknown and ('history' in str(error).lower() or any(word in str(error).lower() for word in ('session','cursor','timestamp','window','run')))
                    if query_error: body={'error':'invalid_history_query'}
                    self.reply(404 if unknown else 400 if query_error else 503, body)
                except sqlite3.Error:
                    self.reply(503, {'error': 'database_unavailable'})
        elif path in ("/dev/log", "/dev/api/log") or path in DIAGNOSTIC_ASSETS:
            if self.server.diagnostic_log is None and not (path in DIAGNOSTIC_ASSETS and self.server.diagnostic_dashboard):
                self.reply(404, {"error": "not_found"})
            elif path == "/dev/api/log":
                self.reply(200, self.server.diagnostic_log.snapshot())
            else:
                name, content_type = DIAGNOSTIC_ASSETS.get(path, ("diagnostics.html", "text/html"))
                self.reply(200, (WEB / name).read_bytes(), content_type)
        elif path in ASSETS:
            name, content_type = ASSETS[path]
            self.reply(200, (WEB / name).read_bytes(), content_type, cache="public, max-age=86400" if path in CACHED_ASSETS else "no-store")
        else:
            self.reply(404, {"error": "not_found"})

    def page(self, name):
        body = (WEB / name).read_bytes()
        # Public pages hide links to the developer routes this server refuses (see product.css).
        return body.replace(b'<html lang="en">', b'<html lang="en" data-site="public">', 1) if self.server.public_only else body

    def reject_write(self):
        self.reply(405, {"error": "read_only"})

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = reject_write


def sitemap(site, logins, seen=None):
    """seen: login -> latest character last_seen_at; it becomes <lastmod>, so search engines recrawl active players first."""
    # The static pages repeat the Pages sitemap, which Google reports it "could not read" on pages.dev.
    urls = ''.join(f'  <url><loc>{site}{path}</loc></url>\n' for path in ('/', '/local', '/exp-table'))
    for login in logins:
        at = (seen or {}).get(login)
        lastmod = f'<lastmod>{datetime.fromisoformat(at).astimezone(timezone.utc).date()}</lastmod>' if at else ''
        urls += f'  <url><loc>{site}/stream/{quote(login)}</loc>{lastmod}</url>\n'
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'.encode()


def create_server(database, *, port=8765, diagnostic_log=None, diagnostic_dashboard=False,twitch_status=False,background=False,public_only=False,cors_origins=(),publication_cache=None,runtime_state=None):
    """background=True runs the publisher thread; otherwise requests settle it inline.
    public_only serves only the homepage, character pages, OBS overlay and their APIs/assets.
    cors_origins: exact origins (e.g. https://msxp.pages.dev) whose browsers may read responses."""
    if any(not isinstance(o, str) or not ORIGIN.fullmatch(o) for o in cors_origins):
        raise ValueError('CORS origins must be exact https://host[:port] origins (http only for localhost)')
    if public_only and (diagnostic_dashboard or diagnostic_log is not None):
        raise ValueError('public-only mode excludes developer diagnostics and the shadow viewer')
    database = Path(database).resolve()
    if publication_cache and runtime_state and Path(publication_cache).resolve()==Path(runtime_state).resolve():
        raise ValueError('publication cache and runtime state must be separate files')
    with Store(database, read_only=True) as store:
        schema=store.schema_version  # Validate without creating, migrating or changing journal mode.
    diagnostics = DiagnosticLog(diagnostic_log) if diagnostic_log is not None else None
    server = TrackerHTTPServer(("127.0.0.1", port), Handler)
    server.database = database
    server.diagnostic_log = diagnostics
    server.diagnostic_dashboard = diagnostic_dashboard
    server.public_only = public_only
    server.cors_origins = frozenset(cors_origins)
    server.site_origin = next(iter(cors_origins), None)  # The first --cors-origin is the public frontend /sitemap.xml lists.
    server.active_run_ids = set()
    server.coordinator_status = {}
    server.directory_cache = {}
    server.directory_lock = threading.Lock()
    server.eta_cache={}
    server.checkpoints={}  # Exact resumable causal replay state; see rolling_history.replay().
    server.publication_cache=None;server.runtime_reader=None;server.publication_cache_error=None
    try:
        if publication_cache:
            from .publication_cache import PublicationCache
            try:server.publication_cache=PublicationCache(publication_cache,database,schema)
            except (sqlite3.DatabaseError,OSError):server.publication_cache_error='cache_unavailable'
        if runtime_state:
            from ..runtime.capture_runtime import RuntimeReader
            server.runtime_reader=RuntimeReader(runtime_state,database)
    except Exception:
        server.server_close();raise
    server.twitch_availability=StreamAvailability(enabled=twitch_status,auth=AppTokens(maintain=twitch_status))
    # Module-level datetime, so replay fixtures that pin this module's clock pin the publisher.
    server.publisher=Publisher(server,clock=lambda:datetime.now(timezone.utc),background=background)
    if diagnostic_dashboard or public_only:server.publisher.start()
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="Existing current-schema database; never initialized by HTTP")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--diagnostic-log", "--shadow-log", dest="diagnostic_log", type=Path, help="Opt in to /dev/log for one private/artifacts JSONL; read-only")
    parser.add_argument('--diagnostic-dashboard', action='store_true', help='Enable the experimental homepage, live overlay and advanced SQLite diagnostics')
    parser.add_argument('--public-only', action='store_true', help='Serve only the public homepage, character pages and OBS overlay; developer routes return 404')
    parser.add_argument('--twitch-status',action='store_true',help='Opt in to cached Helix live status using server environment credentials')
    parser.add_argument('--cors-origin', action='append', default=[], metavar='ORIGIN', help='Exact frontend origin allowed to read responses, e.g. https://msxp.pages.dev; repeatable')
    parser.add_argument('--publication-cache',type=Path,help='Separate disposable SQLite cache for published results and history checkpoints')
    parser.add_argument('--runtime-state',type=Path,help='Read the capture-only coordinator heartbeat; never starts capture')
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("port must be 0..65535")
    try:
        with create_server(args.db, port=args.port, diagnostic_log=args.diagnostic_log,
                           diagnostic_dashboard=args.diagnostic_dashboard,twitch_status=args.twitch_status,background=True,public_only=args.public_only,
                           cors_origins=args.cors_origin,publication_cache=args.publication_cache,runtime_state=args.runtime_state) as server:
            print(f'Database: {server.database}', flush=True)
            print('Read-only HTTP server; capture is NOT started by this command.', flush=True)
            if args.publication_cache:
                print(f"Publication cache: {args.publication_cache}; restored {server.publisher.stats['restored']} channel(s); "
                    +('cold rebuild (cache unavailable)' if server.publication_cache_error else 'enabled'),flush=True)
            if server.diagnostic_log:
                print(f"Capture diagnostics viewer: http://127.0.0.1:{server.server_port}/dev/log", flush=True)
            if server.diagnostic_dashboard or server.public_only:
                print(f"EXP Tracker homepage: http://127.0.0.1:{server.server_port}/",flush=True)
                with Store(server.database, read_only=True) as store:
                    channels = [row[0] for row in store.db.execute('SELECT login FROM streamers ORDER BY login')]
                for channel in channels:
                    print(f"Character: http://127.0.0.1:{server.server_port}/stream/{channel}",flush=True)
                    print(f"Experimental OBS overlay (500x160): http://127.0.0.1:{server.server_port}/live/overlay/{channel}",flush=True)
                    if server.diagnostic_dashboard:
                        print(f"SQLite diagnostic dashboard: http://127.0.0.1:{server.server_port}/dashboard/{channel}", flush=True)
                if not channels:
                    print('No channels configured in this database.', flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f"Cannot start local server: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
