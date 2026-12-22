"""Explicit username merge or rename: preserve archived evidence; never combine live OCR state machines."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time

from ..identity.character_automation import PLACEHOLDER_CHARACTER
from . import streamer_accounts, streamer_aliases, streamer_roster
from .store import Store, utc


def _digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def preview(store, source, destination, mapping):
    if not streamer_roster.ready(store):raise ValueError('database-managed streamers required')
    if any(not re.fullmatch('[a-z0-9_]{1,25}',n) for n in (source,destination)) or source==destination:
        raise ValueError('two distinct Twitch usernames required')
    aliases=streamer_aliases.load(store)
    if source in aliases:
        saved=aliases[source]
        if saved['channel']==destination and all(saved['characters'].get(str(k))==v for k,v in mapping.items()):
            return dict(duplicate=True,source=source,destination=destination)
        raise ValueError('source username already merged; use its current profile')
    if destination in aliases:raise ValueError('destination must be the current username')
    old,new=(dict(store._channel(n)) for n in (source,destination))
    chars=[dict(r) for r in store.db.execute('SELECT * FROM characters WHERE streamer_id=? ORDER BY id',(old['id'],))
        if r['label']!=PLACEHOLDER_CHARACTER]
    targets={r['id']:dict(r) for r in store.db.execute('SELECT * FROM characters WHERE streamer_id=?',(new['id'],))
        if r['label']!=PLACEHOLDER_CHARACTER}
    if store.invalidated_characters(old['id']):raise ValueError('source has invalidated characters; review them before merging')
    if not chars or new['selected_character_id'] not in targets:raise ValueError('both profiles need recognized characters; track the new username first')
    if set(mapping)-{c['id'] for c in chars}:raise ValueError('mapping contains a character outside the old profile')
    if len(set(mapping.values()))!=len(mapping):raise ValueError('duplicate destination character mapping')
    moves=[];duplicates=[]
    for char in chars:
        cid=char['id'];target=mapping.get(cid)
        if target is not None:
            if target not in targets:raise ValueError('mapped character is outside the destination profile')
            # Archived duplicates have no recoverable minute-by-minute evidence to move. Preserve their original audit.
            raw=store.db.execute('''SELECT COUNT(*) FROM diagnostic_attempts a JOIN diagnostic_runs r ON r.run_id=a.run_id
                WHERE r.character_id=?''',(cid,)).fetchone()[0]
            checkpoint=store.db.execute('SELECT cutoff FROM retention_state WHERE character_id=?',(cid,)).fetchone()
            if raw or not checkpoint:raise ValueError('duplicate character still has raw evidence; this merge supports archived duplicates only')
            latest=store.db.execute('SELECT MAX(observed_at) FROM daily_character_exp WHERE character_id=?',(cid,)).fetchone()[0]
            first=store.db.execute('SELECT MIN(started_at) FROM sessions WHERE character_id=?',(target,)).fetchone()[0]
            if not latest or not first or datetime.fromisoformat(latest)>=datetime.fromisoformat(first):
                raise ValueError('duplicate histories overlap or lack dated evidence; review separately')
            levels={r['character_id']:r['level'] for r in store.db.execute(
                'SELECT character_id,level FROM character_level_guard WHERE character_id IN (?,?)',(cid,target))}
            if levels.get(cid) is not None and (levels.get(target) is None or levels[target]<levels[cid]):
                raise ValueError('destination validated level is below the archived character')
            duplicates.append(dict(id=cid,target=target,label=char['label'],daily=store.db.execute(
                'SELECT count(*) FROM daily_character_exp WHERE character_id=?',(cid,)).fetchone()[0]))
        else:
            candidates=[c['id'] for c in targets.values() if c['label'].casefold()==char['label'].casefold()]
            if candidates:
                raise ValueError(f'duplicate character {cid}; review destination IDs {candidates} and supply --map-character {cid}:DESTINATION_ID after verifying identity')
            # These records are append-only ownership evidence; refusing beats rewriting their provenance.
            for table in ('manual_corrections','character_renames','reading_batches','character_invalidations'):
                if store.db.execute(f'SELECT 1 FROM {table} WHERE character_id=? LIMIT 1',(cid,)).fetchone():
                    raise ValueError('character has ownership-bound operator audit; review separately before moving')
            moves.append(dict(id=cid,label=char['label']))
    result=dict(duplicate=False,source=source,destination=destination,source_id=old['id'],destination_id=new['id'],
        source_selected=old['selected_character_id'],destination_selected=new['selected_character_id'],moves=moves,duplicates=duplicates)
    result['fingerprint']=_digest(result)
    return result


def _paused(store, login, *, after=None):
    config=streamer_roster.entry(store,login)
    row=store.db.execute('SELECT * FROM streamer_runtime WHERE streamer_id=?',(config['streamer_id'],)).fetchone()
    now=datetime.now(timezone.utc)
    return (not config['tracking_enabled'] and row and row['state']=='paused' and row['revision']==config['revision']
        and datetime.fromisoformat(row['heartbeat_at'])>=max(after or now-timedelta(seconds=15),now-timedelta(seconds=15)))


def commit(store, plan):
    """Only drained lanes; one atomic, foreign-key-checked operation with an append-only receipt."""
    if plan.get('duplicate'):return plan
    mapping={r['id']:r['target'] for r in plan['duplicates']}
    with store._transaction():
        current=preview(store,plan['source'],plan['destination'],mapping)
        if current.get('duplicate'):return current
        if current!=plan:raise ValueError('merge preview changed; review again')
        if not all(_paused(store,n) for n in (plan['source'],plan['destination'])):
            raise ValueError('both streamer lanes must be paused and confirmed drained by the running tracker')
        for statement in streamer_aliases.DDL:store.db.execute(statement)
        store.db.execute('PRAGMA defer_foreign_keys=ON')
        old,new=plan['source_id'],plan['destination_id']
        moved={r['id'] for r in plan['moves']}
        if plan['source_selected'] in moved:store.db.execute('UPDATE streamers SET selected_character_id=NULL WHERE id=?',(old,))
        for cid in moved:
            store.db.execute('UPDATE sessions SET streamer_id=? WHERE character_id=?',(new,cid))
            store.db.execute('UPDATE diagnostic_runs SET streamer_id=? WHERE character_id=?',(new,cid))
            store.db.execute('UPDATE characters SET streamer_id=? WHERE id=?',(new,cid))
        for duplicate in plan['duplicates']:
            columns='utc_date,observed_at,level,current_exp,percentage_bp,source,level_basis,exp_basis,percentage_basis'
            store.db.execute(f'''INSERT INTO daily_character_exp SELECT ?,{columns} FROM daily_character_exp WHERE character_id=?
                ON CONFLICT(character_id,utc_date) DO UPDATE SET {','.join(c+'=excluded.'+c for c in columns.split(',') if c!='utc_date')}
                WHERE excluded.observed_at>daily_character_exp.observed_at''',(duplicate['target'],duplicate['id']))
        mapping.update({cid:cid for cid in moved})
        # Flatten older aliases when an account changes username again, including its old character links.
        store.db.execute('UPDATE streamer_renames SET streamer_id=? WHERE streamer_id=?',(new,old))
        for row in store.db.execute('SELECT * FROM streamer_aliases WHERE streamer_id=?',(old,)).fetchall():
            composed={k:mapping.get(v,v) for k,v in json.loads(row['character_map_json']).items()}
            store.db.execute('UPDATE streamer_aliases SET streamer_id=?,character_map_json=? WHERE source_streamer_id=?',
                (new,json.dumps(composed),row['source_streamer_id']))
        # Retire the invalid login before installing its guard; no unrelated capture settings change.
        change=streamer_roster.preview(store,dict(action='roster_update',channel=plan['source'],tracking_enabled=False,
            public_visible=False,reason='Twitch username merge'))
        streamer_roster.commit(store,change)
        store.db.execute('INSERT INTO streamer_aliases VALUES(?,?,?,?,?)',
            (old,plan['source'],new,json.dumps({str(k):v for k,v in mapping.items()}),utc()))
        store.db.execute('INSERT INTO streamer_merges(source_streamer_id,streamer_id,receipt_json,recorded_at) VALUES(?,?,?,?)',
            (old,new,json.dumps(plan),utc()))
        store.db.execute('UPDATE retention_meta SET revision=revision+1 WHERE id=1')
        if store.db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('merge foreign key check failed')
    return dict(saved=True,**plan)


def _tracking(store,login,enabled,reason='Twitch username merge lane drain'):
    if streamer_roster.entry(store,login)['tracking_enabled']==enabled:return
    plan=streamer_roster.preview(store,dict(action='roster_update',channel=login,tracking_enabled=enabled,reason=reason))
    streamer_roster.commit(store,plan)


def _backup(database,backup):
    if backup==database:raise ValueError('backup must be a new, separate file')
    backup.parent.mkdir(parents=True,exist_ok=True)
    with backup.open('xb'):pass
    os.chmod(backup,0o600)
    with sqlite3.connect(database) as original,sqlite3.connect(backup) as copy:
        original.backup(copy)
        if copy.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('backup validation failed')


def apply(database,source,destination,mapping,backup,*,timeout=180):
    """Backup, drain just these lanes, apply, then restore the surviving lane's tracking setting."""
    database=Path(database).resolve();backup=Path(backup).resolve()
    with Store(database,read_only=True) as store,store._transaction():
        initial=preview(store,source,destination,mapping)
        if initial.get('duplicate'):return initial
        restore={n:streamer_roster.entry(store,n)['tracking_enabled'] for n in (source,destination)}
    _backup(database,backup)
    saved=False
    try:
        with Store(database,allow_migration=False) as store:
            since=datetime.now(timezone.utc)
            for login in restore:_tracking(store,login,False)
            deadline=time.monotonic()+timeout
            while not all(_paused(store,n,after=since) for n in restore):
                if time.monotonic()>=deadline:raise ValueError('tracker did not confirm lane drain; merge not applied')
                time.sleep(.25)
            plan=preview(store,source,destination,mapping)
            if any(plan[k]!=initial[k] for k in ('source_id','destination_id','source_selected','destination_selected','moves','duplicates')):
                raise ValueError('characters changed while draining; merge not applied')
            result=commit(store,plan);saved=True
            return dict(result,backup=str(backup))
    finally:
        with Store(database,allow_migration=False) as store:
            for login,enabled in restore.items():
                if saved and login==source:continue
                _tracking(store,login,enabled)


def rename_preview(store, old, new):
    """Same streamer row and IDs under a new login; the old login becomes a redirecting alias."""
    if not streamer_roster.ready(store):raise ValueError('database-managed streamers required')
    if any(not re.fullmatch('[a-z0-9_]{1,25}',n) for n in (old,new)) or old==new:
        raise ValueError('two distinct Twitch usernames required')
    aliases=streamer_aliases.load(store)
    if old in aliases:raise ValueError(f'{old} is a former username of {aliases[old]["channel"]}; rename its current profile')
    if store.db.execute('SELECT 1 FROM streamers WHERE login=?',(new,)).fetchone():
        raise ValueError(f'{new} already has a profile; use streamer merge to combine them')
    if new in aliases and aliases[new]['channel']!=old:
        raise ValueError(f'{new} is a former username of {aliases[new]["channel"]}; review that alias before reusing it')
    row=store._channel(old)
    if not streamer_roster.entry(store,old):raise ValueError('streamer is not managed')
    return dict(old=old,new=new,streamer_id=row['id'],characters=[r[0] for r in store.db.execute(
        'SELECT label FROM characters WHERE streamer_id=? AND label!=? ORDER BY id',(row['id'],PLACEHOLDER_CHARACTER))])


def rename_commit(store, plan, *, hold=None):
    """Only a drained lane; one transaction with an append-only receipt."""
    with store._transaction():
        if rename_preview(store,plan['old'],plan['new'])['streamer_id']!=plan['streamer_id']:
            raise ValueError('rename preview changed; review again')
        drained = _paused(store,plan['old']) if hold is None else _held_and_drained(store, plan, hold)
        if not drained:raise ValueError('the streamer lane must be paused and confirmed drained by the running tracker')
        for statement in streamer_aliases.DDL:store.db.execute(statement)
        sid=plan['streamer_id']
        store.db.execute('DELETE FROM streamer_renames WHERE login=?',(plan['new'],))  # Renamed back to an earlier login.
        store.db.execute('UPDATE streamers SET login=? WHERE id=?',(plan['new'],sid))
        store.db.execute('INSERT INTO streamer_renames VALUES(?,?,?)',(plan['old'],sid,utc()))
        store.db.execute('INSERT INTO streamer_merges(source_streamer_id,streamer_id,receipt_json,recorded_at) VALUES(?,?,?,?)',
            (sid,sid,json.dumps(dict(action='rename',**plan)),utc()))
    return dict(saved=True,**plan)


def _held_and_drained(store, plan, hold):
    now = datetime.now(timezone.utc)
    sid = plan['streamer_id']
    return store.db.execute('''SELECT 1 FROM streamer_rename_hold h
        JOIN streamer_runtime r USING(streamer_id) JOIN streamer_capture c USING(streamer_id)
        WHERE h.streamer_id=? AND h.started_at=? AND h.expires_at>?
        AND c.revision=h.revision AND r.revision=h.revision AND r.state='paused' AND r.run_id IS NULL
        AND r.heartbeat_at>=h.started_at AND r.heartbeat_at>=?''',
        (sid, hold, utc(now), utc(now-timedelta(seconds=15)))).fetchone() is not None


def rename_verified(database, plan, account_id, users, backup, *, timeout=180, cancelled=lambda: False):
    """An expiring drain request keeps desired tracking settings intact across interruption."""
    sid = plan['streamer_id']
    with Store(database, read_only=True) as store, store._transaction():
        if rename_preview(store, plan['old'], plan['new'])['streamer_id'] != sid or streamer_accounts.bindings(store).get(sid) != account_id:
            raise ValueError('profile or Twitch account changed since detection')
        config = streamer_roster.entry(store, plan['old'])
    with Store(database, allow_migration=False) as store:
        with store._transaction():
            if streamer_roster.entry(store, plan['old']) != config:
                raise ValueError('roster settings changed since detection')
            store.db.execute('''CREATE TABLE IF NOT EXISTS streamer_rename_hold (
                streamer_id INTEGER PRIMARY KEY REFERENCES streamers(id), started_at TEXT NOT NULL,
                expires_at TEXT NOT NULL, revision INTEGER NOT NULL)''')
            started = datetime.now(timezone.utc)
            hold = utc(started)
            if streamer_accounts.held(store, hold):raise ValueError('another Twitch rename is already draining')
            store.db.execute('DELETE FROM streamer_rename_hold WHERE expires_at<=?', (hold,))
            store.db.execute('INSERT INTO streamer_rename_hold VALUES(?,?,?,?)',
                             (sid, hold, utc(started+timedelta(seconds=timeout+60)), config['revision']))
        try:
            deadline = time.monotonic()+timeout
            while not _held_and_drained(store, plan, hold):
                if cancelled() or time.monotonic() >= deadline:
                    raise ValueError('tracker did not confirm lane drain; rename not applied')
                time.sleep(.25)
            if cancelled() or users.lookup('id', [account_id]).get(account_id, {}).get('login') != plan['new']:
                raise ValueError('Twitch did not confirm the new login; rename not applied')
            _backup(Path(database).resolve(), Path(backup).resolve())
            with store._transaction():
                if cancelled():raise ValueError('rename interrupted before commit')
                if streamer_accounts.bindings(store).get(sid) != account_id:
                    raise ValueError('Twitch account binding changed since detection')
                result = rename_commit(store, dict(plan,twitch_id=account_id), hold=hold)
                store.db.execute('DELETE FROM streamer_rename_hold WHERE streamer_id=? AND started_at=?', (sid, hold))
            return dict(result, backup=str(backup))
        except BaseException:
            store.db.execute('DELETE FROM streamer_rename_hold WHERE streamer_id=? AND started_at=?', (sid, hold))
            raise


def rename(database,old,new,backup,*,timeout=180):
    """Backup, drain this lane, rename, then restore its tracking setting under the new login."""
    database=Path(database).resolve();backup=Path(backup).resolve()
    with Store(database,read_only=True) as store,store._transaction():
        plan=rename_preview(store,old,new)
        enabled=streamer_roster.entry(store,old)['tracking_enabled']
        account = streamer_accounts.bindings(store).get(plan['streamer_id'])
    if account:
        from ..twitch.twitch_users import TwitchUsers
        users = TwitchUsers()
        if users.lookup('id', [account]).get(account, {}).get('login') != new:
            raise ValueError('new login does not match the saved Twitch account ID')
        return rename_verified(database, plan, account, users, backup, timeout=timeout)
    _backup(database,backup)
    saved=False;reason='Twitch username rename lane drain'
    try:
        with Store(database,allow_migration=False) as store:
            since=datetime.now(timezone.utc)
            _tracking(store,old,False,reason)
            deadline=time.monotonic()+timeout
            while not _paused(store,old,after=since):
                if time.monotonic()>=deadline:raise ValueError('tracker did not confirm lane drain; rename not applied')
                time.sleep(.25)
            result=rename_commit(store,plan);saved=True
            return dict(result,backup=str(backup))
    finally:
        with Store(database,allow_migration=False) as store:_tracking(store,new if saved else old,enabled,reason)
