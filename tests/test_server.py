from datetime import datetime, timedelta, timezone
import http.client
from io import BytesIO
import json
import re
from pathlib import Path
import shutil
import sqlite3
import subprocess
import threading

import pytest

from exp_tracker.api import server
from exp_tracker.history.diagnostics import Diagnostics
from exp_tracker.storage.schema import STATEMENTS, VERSION
from exp_tracker.storage.store import Store
from private_data import private_name


STARTED = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "overlay demo #1.sqlite3"
    with Store(path) as store:
        store.add_channel("demo")
        store.select_character("demo", store.add_character("demo", "Synthetic character"), at=STARTED)
        store.start_session("demo", at=STARTED)
    return path


@pytest.fixture
def http_server(database, monkeypatch):
    clock = [STARTED + timedelta(seconds=5)]
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock[0].astimezone(tz)
    monkeypatch.setattr(server, "datetime", Clock)
    with server.create_server(database, port=0) as httpd:
        yield httpd, clock


class MemorySocket:
    """Exercise HTTP parsing/serialization without requiring local network access."""
    def __init__(self, data):
        self.input = BytesIO(data)
        self.output = BytesIO()

    def makefile(self, *_args):
        return self.input

    def sendall(self, data):
        self.output.write(data)


def request(http_server, path="/static/overlay.css", method="GET", origin=None):
    httpd, _ = http_server
    sent = f"Origin: {origin}\r\n" if origin else ""
    wire = MemorySocket(f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n{sent}Connection: close\r\n\r\n".encode("ascii"))
    server.Handler(wire, ("127.0.0.1", 0), httpd)
    response = http.client.HTTPResponse(MemorySocket(wire.output.getvalue()))
    response.begin()
    return response.status, dict(response.getheaders()), response.read()


@pytest.mark.parametrize('path', ['/dashboard/demo', '/dev/api/streams/demo/diagnostics'])
def test_persisted_dashboard_is_opt_in(http_server, path):
    assert request(http_server, path)[0] == 404


def test_persisted_dashboard_uses_only_selected_session(database):
    with Store(database) as store:
        selected = store.state('demo')['selected_character_id']
        Diagnostics(store).begin('run', 'demo', dict(type='configuration', trusted=False, interval=15))
        Diagnostics(store).append('run', dict(type='attempt', index=1, trusted=False,
            attempted_at=datetime.now(timezone.utc).isoformat(), current=True, status='diagnostic_pair',
            source=dict(kind='twitch', channel='demo'), candidate=[98765, 25.0],
            neural=dict(text='98765[25.00%]', token='secret'), visual_level=51))
    with server.create_server(database, port=0, diagnostic_dashboard=True) as httpd:
        fixture = (httpd, None)
        status, headers, body = request(fixture, '/dev/api/streams/demo/diagnostics?file=secret')
        data = json.loads(body)
        assert status == 200 and headers['Cache-Control'] == 'no-store'
        assert headers['Content-Security-Policy'].startswith("default-src 'self'")
        assert data['observations'][0]['candidate']['exp'] == '98765' and not data['trusted']
        assert data['selected_character']['id'] == selected
        assert 'secret' not in body.decode()
        for path in ['/dashboard/demo', '/static/diagnostics.js', '/static/diagnostics.css']:
            assert request(fixture, path)[0] == 200
        assert request(fixture, '/dev/log')[0] == 404
        assert request(fixture, '/dev/api/streams/absent/diagnostics')[0] == 404
        assert request(fixture, '/dev/api/streams/bad!/diagnostics')[0] == 400
        assert request(fixture, '/dev/api/streams/demo/diagnostics', 'POST')[0] == 405
        with Store(database) as store:
            store.end_session('demo')
        empty = json.loads(request(fixture, '/dev/api/streams/demo/diagnostics')[2])
        assert empty['source_status'] == 'unconfigured' and empty['observations'] == []


def test_wrong_dashboard_url_identifies_database_mismatch(database):
    with server.create_server(database, port=0, diagnostic_dashboard=True) as httpd:
        for path in ('/dashboard/other_channel', '/dev/api/streams/other_channel/diagnostics'):
            status, headers, body = request((httpd, None), path)
            assert status == 404 and headers['Cache-Control'] == 'no-store'
            value = json.loads(body)
            assert value['configured_channels'] == ['demo']
            assert 'Check --db and the dashboard URL' in value['message']
            assert 'does not start capture' in value['message']


def test_server_only_startup_prints_real_urls_and_does_not_capture(database, monkeypatch, capsys):
    def stop(self):
        raise KeyboardInterrupt
    monkeypatch.setattr(server.ThreadingHTTPServer, 'serve_forever', stop)
    assert server.main(['--db', str(database), '--port', '0', '--diagnostic-dashboard']) == 0
    output = capsys.readouterr().out
    assert 'capture is NOT started' in output and '/dashboard/demo' in output
    assert '/dashboard/CHANNEL' not in output


def test_public_only_startup_prints_only_public_urls(database, monkeypatch, capsys):
    def stop(self):
        raise KeyboardInterrupt
    monkeypatch.setattr(server.ThreadingHTTPServer, 'serve_forever', stop)
    assert server.main(['--db', str(database), '--port', '0', '--public-only']) == 0
    output = capsys.readouterr().out
    assert '/stream/demo' in output and '/live/overlay/demo' in output and '/dashboard/' not in output
    assert server.main(['--db', str(database), '--port', '0', '--public-only', '--diagnostic-dashboard']) == 1
    assert 'public-only' in capsys.readouterr().err


def test_actual_loopback_http_smoke(http_server):
    httpd, _ = http_server
    worker = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": .01})
    worker.start()
    connection = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=2)
    try:
        try:
            connection.request("GET", "/static/overlay.css")
        except PermissionError as error:
            if getattr(error, "winerror", None) == 10013:
                pytest.skip("Session policy blocks loopback client sockets; HTTP handler tests run in memory")
            raise
        response = connection.getresponse()
        assert response.status == 200
        assert b"background: transparent" in response.read()
    finally:
        connection.close()
        httpd.shutdown()
        worker.join(timeout=5)


@pytest.mark.parametrize("path,status,error", [
    ("/api/streams/demo/state", 404, "not_found"),
    ("/overlay/demo", 404, "not_found"),
    ("/static/../store.py", 404, "not_found"),
    ("/database.sqlite3", 404, "not_found"),
])
def test_bad_paths_and_channels(http_server, path, status, error):
    code, _, body = request(http_server, path)
    assert code == status and json.loads(body) == {"error": error}


def test_http_and_connection_are_read_only(database, http_server):
    before = database.read_bytes()
    assert http_server[0].server_address[0] == "127.0.0.1"
    for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
        code, headers, body = request(http_server, method=method)
        assert code == 405 and json.loads(body) == {"error": "read_only"}
        assert headers["Allow"] == "GET"
    assert database.read_bytes() == before
    with Store(database, read_only=True) as reader:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.db.execute("DELETE FROM sessions")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.add_channel("forbidden")
        assert reader.db.total_changes == 0


@pytest.mark.parametrize("version", [0, 1, VERSION + 1])
def test_reader_refuses_to_initialize_or_migrate_schema(tmp_path, version):
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as db:
        for statement in STATEMENTS:
            db.execute(statement)
        db.execute(f"PRAGMA user_version={version}")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="schema version"):
        server.create_server(path, port=0)
    assert path.read_bytes() == before
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == version
        assert "missing_observations" not in [row[1] for row in db.execute("PRAGMA table_info(observations)")]


def test_missing_database_is_not_created(tmp_path, capsys):
    path = tmp_path / "missing.sqlite3"
    assert server.main(["--db", str(path), "--port", "0"]) == 1
    assert "Cannot start" in capsys.readouterr().err
    assert not path.exists()


def test_unavailable_database_returns_503(database):
    with server.create_server(database, port=0, diagnostic_dashboard=True) as httpd:
        with sqlite3.connect(database) as db:
            db.execute(f"PRAGMA user_version={VERSION + 1}")
        status, _, body = request((httpd, None), "/dev/api/streams/demo/diagnostics")
    assert status == 503 and json.loads(body)["error"] == "database_unavailable"


def test_overlay_assets_are_served_from_allowlist(http_server):
    for path, mime in (("/static/overlay.css", "text/css"), ("/static/live-overlay.css", "text/css")):
        code, headers, body = request(http_server, path)
        assert code == 200 and headers["Content-Type"].startswith(mime) and body
        assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert b"background: transparent" in request(http_server, "/static/overlay.css")[2]
    assert request(http_server, "/static/overlay.js")[0] == 404


def test_shared_assets_keep_existing_http_security(database, http_server, monkeypatch):
    before = database.read_bytes()
    def forbidden(*args, **kwargs):
        pytest.fail("Static assets must not read or write tracking state")
    monkeypatch.setattr(server, "Store", forbidden)
    for path, mime in (("/static/leaderboard.css", "text/css"),
                       ("/static/leaderboard.svg", "image/svg+xml"),
                       ("/static/fonts/fredoka-latin.woff2", "font/woff2"), ("/static/fonts/nunito-latin.woff2", "font/woff2"),
                       ("/static/steely.png", "image/png"), ("/static/sleepywood.webp", "image/webp"),
                       ("/static/sleepywood-forest.webp", "image/webp"), ("/static/kerning.webp", "image/webp"),
                       ("/static/kerning-sky.webp", "image/webp"), ("/static/forgotten-hollow.webp", "image/webp"),
                       ("/static/happyville.webp", "image/webp"),
                       ("/static/happyville-lights.svg", "image/svg+xml"),
                       ("/static/happyville-sleigh.webp", "image/webp"),
                       ("/static/happyville-sky-mask.webp", "image/webp"),
                       ("/static/mobs/blue-snail-move.gif", "image/gif"),
                       ("/static/jobs/cleric.png", "image/png")):
        code, headers, body = request(http_server, path)
        assert code == 200 and headers["Content-Type"].startswith(mime) and body
        assert headers["Cache-Control"] == ("public, max-age=86400" if path in server.CACHED_ASSETS else "no-store")
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert "default-src 'self'" in headers["Content-Security-Policy"]
        assert "Access-Control-Allow-Origin" not in headers
    assert request(http_server, '/demo/leaderboard')[0] == 404
    assert request(http_server, '/static/leaderboard.js')[0] == 404
    assert database.read_bytes() == before


@pytest.mark.parametrize('public_only', [False, True])
def test_install_assets_are_available_without_tracking_state(http_server, monkeypatch, public_only):
    monkeypatch.setattr(http_server[0], 'public_only', public_only)
    def forbidden(*args, **kwargs):
        pytest.fail('Install assets must not read or write tracking state')
    monkeypatch.setattr(server, 'Store', forbidden)
    for name, mime in (
        ('app.webmanifest', 'application/manifest+json'), ('icons/steely.svg', 'image/svg+xml'),
        ('icons/icon-192.png', 'image/png'), ('icons/icon-512.png', 'image/png'),
        ('icons/icon-maskable-512.png', 'image/png'), ('icons/apple-touch-icon.png', 'image/png'),
    ):
        code, headers, body = request(http_server, '/static/' + name)
        assert code == 200 and headers['Content-Type'].startswith(mime)
        assert body == (server.WEB / name).read_bytes()
        assert headers['X-Content-Type-Options'] == 'nosniff'


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def test_leaderboard_has_no_write_endpoint(http_server, method):
    code, headers, body = request(http_server, "/demo/leaderboard", method)
    assert code == 405 and json.loads(body) == {"error": "read_only"}
    assert headers["Allow"] == "GET"


@pytest.mark.parametrize("path", ["/demo/leaderboard/other", "/static/leaderboard.html", "/demo/../private/log.jsonl"])
def test_leaderboard_does_not_expand_file_serving(http_server, path):
    assert request(http_server, path)[0] == 404




@pytest.mark.parametrize('path', ['/dev/log', '/dev/api/log', '/static/diagnostics.js', '/static/diagnostics.css'])
def test_shadow_routes_are_opt_in(http_server, path):
    assert request(http_server, path)[0] == 404


def test_shadow_api_is_sanitized_read_only_and_cannot_select_arbitrary_files(database, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    log = tmp_path / 'private/trial.jsonl'
    log.parent.mkdir()
    row = dict(type='attempt', index=1, status='capture_failed', reasons=['access_denied'],
               attempted_at='2026-01-01T00:00:00Z', source={'kind':'twitch', 'channel':'synthetic', 'url':'secret'})
    log.write_text(json.dumps(row)+'\n')
    before = database.read_bytes(), log.read_bytes()
    with server.create_server(database, port=0, diagnostic_log=log) as httpd:
        def forbidden(*args, **kwargs):
            pytest.fail('Diagnostic HTTP requests must not open Store')
        monkeypatch.setattr(server, 'Store', forbidden)
        code, headers, body = request((httpd, None), '/dev/api/log?path=outside.jsonl')
        assert code == 200 and json.loads(body)['source_status'] == 'capture_failed'
        assert b'secret' not in body and b'outside.jsonl' not in body
        assert headers['Cache-Control'] == 'no-store' and 'default-src' in headers['Content-Security-Policy']
        for path in ['/dev/log', '/static/diagnostics.js', '/static/diagnostics.css']:
            assert request((httpd, None), path)[0] == 200
        assert b'UNVERIFIED' in request((httpd, None), '/dev/log')[2]
        for path in ['/dev/log/raw', '/dev/log/crop.png', '/private/trial.jsonl']:
            assert request((httpd, None), path)[0] == 404
        assert request((httpd, None), '/dev/api/log', 'POST')[0] == 405
    assert (database.read_bytes(), log.read_bytes()) == before


def test_shadow_frontend_logic():
    node = shutil.which('node')
    if not node:
        pytest.skip('Optional Node.js frontend tests')
    subprocess.run([node, '--test', 'tools/diagnostics.test.mjs'], check=True, timeout=20)


def test_stream_directory_frontend_logic():
    node = shutil.which('node')
    if not node: pytest.skip('Optional Node.js frontend tests')
    subprocess.run([node,'--test','tools/streams.test.mjs'],check=True,timeout=20)


@pytest.mark.parametrize('script', ['product', 'number-tween', 'admin-invalidations', 'admin-streamers', 'admin-time', 'obs-client', 'local-tracker'])
def test_site_and_admin_frontend_logic(script):
    node = shutil.which('node')
    if not node: pytest.skip('Optional Node.js frontend tests')
    subprocess.run([node,'--test',f'tools/{script}.test.mjs'],check=True,timeout=20)


def test_directory_opt_in_cache_freshness_and_assignment_isolation(database,monkeypatch):
    with server.create_server(database,port=0) as httpd:
        for path in ('/streams','/dev/api/streams','/static/streams.js'):
            assert request((httpd,None),path)[0]==404
    with Store(database) as store:
        for name in ('alpha','beta','waiting'):
            store.add_channel(name)
            char=store.add_character(name,f'{name} explicitly selected')
            store.select_character(name,char);store.start_session(name)
        d=Diagnostics(store)
        for name in ('alpha','beta'):
            d.begin(name,name,dict(type='configuration',trusted=False,interval=15))
            d.append(name,dict(type='attempt',index=1,trusted=False,current=True,status='malformed_or_unavailable',
                attempted_at='2026-01-01T00:00:00Z',received_at='2026-01-01T00:00:00Z',source=dict(kind='twitch',channel=name),
                neural=dict(text='5,031[33,05%]'),visual_level=64,visual_status='available',localization=dict(count=1),
                secret_url='https://private/playback?token=secret'))
    before=database.read_bytes()
    with server.create_server(database,port=0,diagnostic_dashboard=True) as httpd:
        calls=[];original=Diagnostics._snapshot
        def count(self,channel,**kwargs):
            calls.append(channel);return original(self,channel,**kwargs)
        monkeypatch.setattr(Diagnostics,'_snapshot',count)
        code,headers,body=request((httpd,None),'/dev/api/streams?path=private.jsonl')
        assert code==200 and b'secret' not in body and b'private.jsonl' not in body
        result=json.loads(body);rows={r['channel']:r for r in result['streams']}
        assert rows['alpha']['percentage']['percentage']=='33.05'
        assert rows['alpha']['full_exp'] is None
        assert rows['waiting']['source_status']=='waiting' and rows['waiting']['percentage'] is None
        assert rows['alpha']['stale'] and rows['alpha']['run_status']=='unfinished'
        assert headers['Cache-Control']=='no-store' and 'default-src' in headers['Content-Security-Policy']
        first=len(calls);request((httpd,None),'/dev/api/streams');assert len(calls)==first
        httpd.active_run_ids.add('alpha')
        active=json.loads(request((httpd,None),'/dev/api/streams')[2])
        assert next(r for r in active['streams'] if r['channel']=='alpha')['run_status']=='active'
        assert request((httpd,None),'/streams')[0]==request((httpd,None),'/static/streams.js')[0]==200
        assert request((httpd,None),'/dev/api/streams','POST')[0]==405
        assert request((httpd,None),'/dashboard/beta')[0]==200
        assert request((httpd,None),'/dashboard/no_such_channel')[0]==404
    assert database.read_bytes()==before
    with Store(database) as store:
        char=store.add_character('alpha','Explicit switch')
        store.select_character('alpha',char);store.start_session('alpha')
    with server.create_server(database,port=0,diagnostic_dashboard=True) as httpd:
        rows=json.loads(request((httpd,None),'/dev/api/streams')[2])['streams']
        a=next(r for r in rows if r['channel']=='alpha')
        assert a['percentage'] is None and a['character']['label']=='Explicit switch'


def test_shadow_http_follows_completed_appends_without_touching_log(database, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    log = tmp_path / 'artifacts/growing.jsonl'
    log.parent.mkdir()
    with server.create_server(database, port=0, diagnostic_log=log) as httpd:
        def snapshot():
            return json.loads(request((httpd, None), '/dev/api/log')[2])
        assert snapshot()['log_status'] == 'missing' and not log.exists()
        row = dict(type='attempt', index=1, status='diagnostic_pair', candidate=[0,0.0],
                   attempted_at='2026-01-01T00:00:00Z')
        log.write_text(json.dumps(row))
        assert snapshot()['incomplete_tail'] and not snapshot()['observations']
        with log.open('a') as writer:
            writer.write('\n')
        assert snapshot()['observations'][0]['candidate'] == {'exp':'0','percentage':'0.00'}
        with log.open('a') as writer:
            writer.write(json.dumps({**row,'index':2,'status':'capture_failed','candidate':None,
                                    'reasons':['offline_or_unavailable']})+'\n')
        result = snapshot()
        assert len(result['observations']) == 2 and result['source_status'] == 'offline_or_unavailable'


def test_sitemap_lastmod_is_the_utc_day_a_player_was_last_seen():
    body = server.sitemap("https://s.example", ["a", "b"], {"a": "2026-12-20T23:30:00-05:00"}).decode()
    assert "<loc>https://s.example/stream/a</loc><lastmod>2026-12-21</lastmod>" in body
    assert "<loc>https://s.example/stream/b</loc></url>" in body  # Not yet published: no date.


def test_sitemap_lists_the_directory_player_pages_on_the_configured_frontend(database):
    pages = "https://msxp.pages.dev"
    with server.create_server(database, port=0, public_only=True, cors_origins=[pages]) as httpd:
        listed = sorted(p["channel"] for p in json.loads(request((httpd, None), "/api/players")[2])["players"])
        code, headers, body = request((httpd, None), "/sitemap.xml")
        assert code == 200 and headers["Content-Type"] == "application/xml; charset=utf-8" and listed
        assert re.findall(r"<loc>([^<]+)</loc>", body.decode()) == [f"{pages}/", f"{pages}/local", f"{pages}/exp-table"] + [f"{pages}/stream/{c}" for c in listed]
        assert request((httpd, None), "/sitemap.xml", "POST")[0] == 405
    with server.create_server(database, port=0, public_only=True) as httpd:  # No frontend origin: nothing to list.
        assert request((httpd, None), "/sitemap.xml")[0] == 404
    assert "/sitemap.xml" in (Path(__file__).parents[1] / "deploy" / "Caddyfile").read_text(encoding="utf-8")


def test_cors_allows_only_configured_origins_on_every_response(database, capsys):
    pages = "https://msxp.pages.dev"
    with server.create_server(database, port=0, public_only=True, cors_origins=[pages]) as httpd:
        fixture = (httpd, None)
        for path, method, status in [("/api/players", "GET", 200), ("/api/players/missing", "GET", 404),
                ("/api/players/bad!", "GET", 400), ("/dev/api/streams", "GET", 404), ("/api/players", "POST", 405)]:
            got, headers, _ = request(fixture, path, method, origin=pages)
            assert got == status and headers["Access-Control-Allow-Origin"] == pages and headers["Vary"] == "Origin", path
            assert headers["Access-Control-Expose-Headers"] == "Retry-After" and headers["Cache-Control"] == "no-store"
        for origin in (None, "https://evil.example", "http://msxp.pages.dev", "https://msxp.pages.dev.evil.example", "null"):
            _, headers, _ = request(fixture, "/api/players", origin=origin)
            assert "Access-Control-Allow-Origin" not in headers and headers["Vary"] == "Origin", origin
    with server.create_server(database, port=0, public_only=True) as httpd:  # Not configured: no CORS headers at all.
        assert not {"Access-Control-Allow-Origin", "Vary"} & set(request((httpd, None), "/api/players", origin=pages)[1])
    for bad in ("*", "https://msxp.pages.dev/", "http://msxp.pages.dev", "https://*.pages.dev", "https://MSXP.pages.dev", "null"):
        with pytest.raises(ValueError, match="CORS"):
            server.create_server(database, port=0, cors_origins=[bad])
    assert server.main(["--db", str(database), "--port", "0", "--public-only", "--cors-origin", "*"]) == 1
    assert "CORS origins" in capsys.readouterr().err


def test_legacy_diagnostic_urls_keep_the_same_private_read_only_boundary(database,tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    log=tmp_path/'private/legacy.jsonl';log.parent.mkdir();log.write_text('')
    with server.create_server(database,port=0,diagnostic_log=log) as httpd:
        for old,current in server.DIAGNOSTIC_ROUTE_ALIASES.items():
            before=request((httpd,None),old);after=request((httpd,None),current)
            assert before[0]==after[0]==200
            assert before[1]['Content-Type']==after[1]['Content-Type']
            if current=='/dev/api/log':
                assert json.loads(before[2])['observations']==json.loads(after[2])['observations']
            else:assert before[2]==after[2]
    with server.create_server(database,port=0,public_only=True) as httpd:
        for old in server.DIAGNOSTIC_ROUTE_ALIASES:assert request((httpd,None),old)[0]==404
