"""Twitch identity belongs to the stable streamer row, independent of its login."""
from ..twitch.twitch_users import ACCOUNT_ID
from .store import utc


def bindings(store):
    if not store.db.execute("SELECT 1 FROM sqlite_master WHERE name='streamer_twitch_accounts'").fetchone():
        return {}
    return dict(store.db.execute('SELECT streamer_id,twitch_id FROM streamer_twitch_accounts'))


def logins(store):
    saved = bindings(store)
    return {row['login']: saved[row['id']] for row in store.db.execute('SELECT id,login FROM streamers') if row['id'] in saved} if saved else {}


def bind(store, streamer_id, login, account_id):
    if not ACCOUNT_ID.fullmatch(account_id):
        raise ValueError('invalid Twitch account ID')
    with store._transaction():
        if store._channel(login)['id'] != streamer_id:
            raise ValueError('roster changed since Twitch lookup')
        saved = bindings(store)
        if saved.get(streamer_id) == account_id:
            return
        if streamer_id in saved:
            raise ValueError('profile already has a different Twitch account ID')
        if account_id in saved.values():
            raise ValueError('Twitch account already belongs to another profile; check for a username change')
        store.db.execute('''CREATE TABLE IF NOT EXISTS streamer_twitch_accounts (
            streamer_id INTEGER PRIMARY KEY REFERENCES streamers(id), twitch_id TEXT NOT NULL UNIQUE,
            bound_login TEXT NOT NULL, bound_at TEXT NOT NULL)''')
        store.db.execute('INSERT INTO streamer_twitch_accounts VALUES(?,?,?,?)', (streamer_id, account_id, login, utc()))


def held(store, now):
    if not store.db.execute("SELECT 1 FROM sqlite_master WHERE name='streamer_rename_hold'").fetchone():
        return set()
    return {row[0] for row in store.db.execute('SELECT streamer_id FROM streamer_rename_hold WHERE expires_at>?', (now,))}
