"""Report and apply account-ID-confirmed Twitch login changes."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading

from ..twitch.twitch_auth import AuthError
from ..twitch.twitch_users import TwitchUsers
from . import streamer_accounts, streamer_aliases, streamer_merge, streamer_roster
from .store import Store

CHECK_SECONDS = 15 * 60


def profiles(store):
    aliases = streamer_aliases.load(store)
    return {row['channel']: row['streamer_id'] for row in streamer_roster.entries(store) if row['channel'] not in aliases}


def check(database, users, *, backup_dir=None, include_candidates=True, cancelled=lambda: False):
    with Store(database, read_only=True) as store, store._transaction():
        roster = profiles(store)
        bindings = streamer_accounts.bindings(store)
    bound = {login: bindings[sid] for login, sid in roster.items() if sid in bindings}
    unbound = sorted(roster.keys() - bound.keys())
    current = users.lookup('id', bound.values())
    candidates = users.lookup('login', unbound) if include_candidates else {}
    report = dict(bound=len(bound), unbound=unbound, candidates=[], unresolved=[], changes=[])
    for login, row in candidates.items():
        report['candidates'].append(dict(login=login, twitch_id=row['id'], already_bound=row['id'] in bindings.values()))
    for login, account in sorted(bound.items()):
        row = current.get(account)
        if not row:
            report['unresolved'].append(dict(login=login, twitch_id=account))
        elif row['login'] != login and not cancelled():
            new = row['login']
            change = dict(old=login, new=new, twitch_id=account)
            try:
                with Store(database, read_only=True) as store, store._transaction():
                    plan = streamer_merge.rename_preview(store, login, new)
                    if plan['streamer_id'] != roster[login]:raise ValueError('roster changed since Twitch lookup')
                if backup_dir is None:
                    change['status'] = 'ready'
                else:
                    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
                    backup = Path(backup_dir) / f'before-twitch-rename-{stamp}-{plan["streamer_id"]}.sqlite3'
                    saved = streamer_merge.rename_verified(database, plan, account, users, backup, cancelled=cancelled)
                    change.update(status='saved', backup=saved['backup'])
            except (AuthError, OSError, ValueError, sqlite3.Error) as error:
                change.update(status='review', reason=str(error))
            report['changes'].append(change)
    return report


def bind(database, users, pairs=None):
    """Explicitly approve reviewed IDs, including historical logins that no longer resolve."""
    with Store(database, read_only=True) as store, store._transaction():
        roster = profiles(store)
        bindings = streamer_accounts.bindings(store)
    if pairs is None:
        candidates = users.lookup('login', [login for login, sid in roster.items() if sid not in bindings])
        pairs = [(login, row['id']) for login, row in candidates.items() if row['id'] not in bindings.values()]
    else:
        if any(login not in roster for login, _ in pairs):raise ValueError('bind requires a current MSXP profile login')
        accounts = users.lookup('id', [account for _, account in pairs])
        if any(account not in accounts for _, account in pairs):raise ValueError('Twitch did not resolve one or more supplied account IDs')
    with Store(database, allow_migration=False) as store, store._transaction():
        for login, account in pairs:
            streamer_accounts.bind(store, roster[login], login, account)
    return dict(bound=[dict(login=login, twitch_id=account) for login, account in pairs])


def watch(database, mode, stop, wake):
    users = TwitchUsers()
    backup_dir = Path(database).parent / 'backups' if mode == 'apply' else None

    def run():
        previous = None
        while not stop.is_set():
            wake.clear()
            try:
                result = check(database, users, backup_dir=backup_dir, include_candidates=False, cancelled=stop.is_set)
            except (AuthError, OSError, ValueError, sqlite3.Error) as error:
                result = dict(error=str(error))
            if result != previous:
                print('Twitch renames: ' + json.dumps(result), flush=True)
                previous = result
            if not stop.is_set():wake.wait(CHECK_SECONDS)

    worker = threading.Thread(target=run, name='twitch-renames', daemon=True)
    worker.start()
    return worker
