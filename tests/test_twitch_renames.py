from datetime import datetime, timedelta, timezone
from threading import Event, Thread
from urllib.error import HTTPError

import pytest

from exp_tracker.api.admin_server import AdminServer
from exp_tracker.msxp import main
from exp_tracker.runtime.roster_runtime import Reconciler
from exp_tracker.storage import streamer_accounts, streamer_aliases, streamer_merge, streamer_roster, twitch_renames
from exp_tracker.storage.store import Store, utc
from exp_tracker.twitch.twitch_auth import AuthError
from exp_tracker.twitch.twitch_probe import StreamAvailability, capture_paused
from exp_tracker.twitch.twitch_users import TwitchUsers


class Users:
    def __init__(self, rows):
        self.rows = rows

    def lookup(self, key, values):
        return {row[key]: row for row in self.rows if row[key] in values}


def add(store, login):
    plan = streamer_roster.preview(store, dict(action='roster_add', channel=login,
                                             reason='Synthetic account', tracking_enabled=True))
    return streamer_roster.commit(store, plan)


def test_add_binds_through_the_shared_roster_and_refuses_duplicate_owner(tmp_path, monkeypatch):
    database = streamer_roster.create(tmp_path / 'tracker.sqlite3')
    users = Users([dict(login='streamer_a', id='123')])
    monkeypatch.setattr(streamer_roster, '_twitch_users', users)
    with AdminServer(database, 0) as server:
        preview = server.preview(dict(action='roster_add', channel='streamer_a', reason='Synthetic account'))
        assert server.save(preview['preview_id'])['twitch_account_bound']
    users.rows = [dict(login='streamer_b', id='123')]
    assert main(['streamer', 'add', 'streamer_b', '--db', str(database)]) == 1
    users.rows = []
    assert main(['streamer', 'add', 'streamer_c', '--db', str(database)]) == 0
    with Store(database, read_only=True) as store:
        assert streamer_accounts.logins(store) == {'streamer_a': '123'}
        assert streamer_roster.entry(store, 'streamer_b') is None
        assert streamer_roster.entry(store, 'streamer_c')['tracking_enabled']


def test_report_backfill_and_conflicts_are_safe(tmp_path):
    database = streamer_roster.create(tmp_path / 'tracker.sqlite3')
    with Store(database) as store:
        for name in ('streamer_a', 'streamer_b', 'streamer_c', 'streamer_d'):
            add(store, name)
    users = Users([dict(login='streamer_a',id='123'),dict(login='streamer_b',id='456')])
    assert len(twitch_renames.check(database, users)['candidates']) == 2
    with Store(database, read_only=True) as store:
        assert streamer_accounts.bindings(store) == {}
    assert len(twitch_renames.bind(database, users)['bound']) == 2
    users.rows = [dict(login='streamer_c',id='123'),dict(login='streamer_x',id='789')]
    assert twitch_renames.bind(database, users, [('streamer_d', '789')])['bound']
    report = twitch_renames.check(database, users)
    assert report['unresolved'] == [dict(login='streamer_b', twitch_id='456')]
    assert report['changes'][0]['status'] == 'review'  # Destination already tracked.
    assert report['changes'][1]['status'] == 'ready'
    assert not (tmp_path / 'backups').exists()


def test_verified_rename_uses_the_coordinator_and_preserves_settings(tmp_path):
    database = streamer_roster.create(tmp_path / 'tracker.sqlite3')
    users = Users([dict(login='streamer_x', id='123')])
    with Store(database) as store:
        original = add(store, 'streamer_a')['configuration']
        sid = original['streamer_id']
        cid = store.add_character('streamer_a', 'CharA')
        streamer_accounts.bind(store, sid, 'streamer_a', '123')
    stop = Event()

    def acknowledge():
        with Store(database) as store:
            reconciler = Reconciler(store, [], lambda _: {}, lambda _: None, lambda *_: None, {}, set())
            step = 0
            while not stop.wait(.02):
                if streamer_accounts.held(store, utc()):reconciler(set(), step)
                step += 1

    coordinator = Thread(target=acknowledge)
    coordinator.start()
    try:
        result = twitch_renames.check(database, users, backup_dir=tmp_path / 'backups')
    finally:
        stop.set()
        coordinator.join()
    assert result['changes'][0]['status'] == 'saved'
    with Store(database, read_only=True) as store:
        assert streamer_roster.entry(store, 'streamer_x') == original | {'channel': 'streamer_x'}
        assert streamer_accounts.logins(store) == {'streamer_x':'123'}
        assert store.db.execute('SELECT streamer_id FROM characters WHERE id=?', (cid,)).fetchone()[0] == sid
        assert streamer_aliases.load(store)['streamer_a']['channel'] == 'streamer_x'
        assert not streamer_accounts.held(store, utc())
    with Store(result['changes'][0]['backup'], read_only=True) as backup:
        assert streamer_roster.entry(backup, 'streamer_a') == original


def test_drain_does_not_acknowledge_an_in_flight_capture_or_keep_expired_hold(tmp_path):
    database = streamer_roster.create(tmp_path / 'tracker.sqlite3')
    with Store(database) as store:
        original = add(store, 'streamer_a')['configuration']
        sid = original['streamer_id']
        streamer_accounts.bind(store, sid, 'streamer_a', '123')
        plan = streamer_merge.rename_preview(store, 'streamer_a', 'streamer_b')
    with pytest.raises(ValueError, match='did not confirm lane drain'):
        streamer_merge.rename_verified(database, plan, '123', Users([]), tmp_path / 'backup.sqlite3', timeout=0)
    with Store(database) as store:
        now = datetime.now(timezone.utc)
        store.db.execute('INSERT INTO streamer_rename_hold VALUES(?,?,?,?)',
                         (sid, utc(now), utc(now+timedelta(minutes=1)), original['revision']))
        lane = dict(channel='streamer_a',roster_policy={},roster_revision=original['revision'],run_id='run_a')
        lanes = [lane]
        reconciler = Reconciler(store, lanes, lambda _: dict(channel='streamer_a',run_id='run_b'), lambda _: None, lambda *_: None, {}, set())
        reconciler({'streamer_a'}, 1)
        assert lanes == [lane] and lane['paused']
        assert not streamer_merge._held_and_drained(store, plan, utc(now))
        reconciler(set(), 2)
        assert not lanes and streamer_merge._held_and_drained(store, plan, utc(now))
        store.db.execute('UPDATE streamer_rename_hold SET expires_at=?', (utc(now-timedelta(seconds=1)),))
        reconciler(set(), 3)
        assert len(lanes) == 1 and streamer_roster.entry(store, 'streamer_a') == original


def test_live_lookup_by_id_pauses_old_login_on_rename_or_unknown():
    class Auth:
        def get(self):return 'client','token'

    calls = []
    def fetch(endpoint, params, *_args, **_kwargs):
        calls.append((endpoint,params))
        if len(calls) == 1:return dict(data=[dict(user_id='123',user_login='streamer_x',type='live')])
        raise OSError('unavailable')

    clock = [0]
    cache = StreamAvailability(enabled=True, auth=Auth(), fetch=fetch, clock=lambda: clock[0])
    now = datetime.now(timezone.utc)
    binding = {'streamer_a':'123'}
    status = cache.snapshot(['streamer_a','streamer_b'], now=now, account_ids=binding)
    assert calls[0][1] == {'user_id':['123'],'first':100}
    assert calls[1][1] == {'user_login':['streamer_b'],'first':100}
    assert status['streamer_a']['current_login'] == 'streamer_x'
    assert capture_paused(status['streamer_a'], now=now)
    assert not capture_paused(status['streamer_b'], now=now)
    clock[0] = 150
    status = cache.snapshot(['streamer_a'], now=now+timedelta(seconds=150), account_ids=binding)
    assert capture_paused(status['streamer_a'], now=now+timedelta(seconds=150))


def test_user_lookup_batches_and_backs_off_on_quota_reset():
    class Auth:
        def get(self):return 'client','token'

    calls = []
    def fetch(endpoint, params, *_args, **_kwargs):
        assert endpoint == 'users'
        batch = params['id']
        calls.append(len(batch))
        if len(calls) == 2:raise HTTPError('',429,'limited',{'Ratelimit-Reset':'4102444800'},None)
        return dict(data=[dict(id=account, login='streamer_'+account) for account in batch])

    users = TwitchUsers(auth=Auth(),fetch=fetch)
    with pytest.raises(AuthError, match='rate_limited'):users.lookup('id', map(str,range(1,158)))
    with pytest.raises(AuthError, match='rate_limited'):users.lookup('id', ['1'])
    assert calls == [100,57]
