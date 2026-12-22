"""Database-owned desired capture settings. Admin writes policy; only the coordinator captures."""
from contextlib import closing
import json
import math
from pathlib import Path
import re
import sqlite3
import tempfile
import uuid

from ..identity.automatic_adoption import APP, ownership, marker, states, state as adopted_state
from ..identity.floor_repair import database_digest, digest
from . import streamer_accounts, streamer_aliases
from .schema import MIGRATION_11
from .store import Store, utc
from ..runtime.video import Source
from .writer_lock import writer_lease
from ..ocr.models import PLACEHOLDER_CHARACTER
from ..twitch.twitch_auth import AuthError
from ..twitch.twitch_users import TwitchUsers

# The legacy authorized column remains for database compatibility, not as a capture control.
FLAGS = ('tracking_enabled','public_visible','automatic_characters')
DEFAULTS = dict(interval=20, quality='best', timeout=20, max_age=15, ocr_timeout=10,
                experimental_neural_level=False, save_crops=False, discover_characters=True, capture_1440p=False,
                reviewed_names=[])
_twitch_users = TwitchUsers()


def ready(store):
    return store.schema_version>=11 and bool(store.db.execute('SELECT 1 FROM streamer_roster_bootstrap').fetchone())


def create(path):
    """A NEW, empty database roster: its ownership marker, the current schema and an empty bootstrap.

    Streamers are then added in the admin portal; existing JSON databases keep bootstrap_preview/apply."""
    path=Path(path).absolute()
    if path.exists() or marker(path).exists():raise ValueError(f'{path} already exists; choose a new database path')
    path.parent.mkdir(parents=True,exist_ok=True)
    with marker(path).open('x',encoding='utf-8') as f:json.dump(dict(application=APP),f)
    with Store(path) as store, store._transaction():
        store.db.execute('INSERT INTO streamer_roster_bootstrap VALUES(1,?,?)',('empty:'+uuid.uuid4().hex,utc()))
    return path


def entry(store, channel):
    if store.schema_version<11:return None
    row=store.db.execute(_ENTRY_QUERY+' WHERE s.login=?',(channel,)).fetchone()
    return _entry(row) if row else None


_ENTRY_QUERY = """SELECT c.*,s.login AS channel,s.selected_character_id FROM streamer_capture c
    JOIN streamers s ON s.id=c.streamer_id"""


def _entry(row):
    return dict(channel=row['channel'],streamer_id=row['streamer_id'],origin=row['origin'],revision=row['revision'],
        selected_character_id=row['selected_character_id'],
        **{k:bool(row[k]) for k in FLAGS}, **{**DEFAULTS, **json.loads(row['settings_json'])})


def entries(store):
    if not ready(store):raise ValueError('database roster is not initialized; preview and apply JSON bootstrap first')
    return [_entry(row) for row in store.db.execute(_ENTRY_QUERY+' ORDER BY s.login')]



def discovery_state(store, streamer):
    if store.schema_version<11:return None
    row=store.db.execute('SELECT identity_json FROM streamer_capture WHERE streamer_id=?',(streamer,)).fetchone()
    return json.loads(row[0]) if row and row[0] else None


def save_identity(store, streamer, value):
    store.db.execute('UPDATE streamer_capture SET identity_json=? WHERE streamer_id=?',(json.dumps(value),streamer))


def waiting_for_character(store, value):
    if value['automatic_characters']:return False
    streamer=store._channel(value['channel']);cid=streamer['selected_character_id']
    identity=adopted_state(store,streamer['id']) or discovery_state(store,streamer['id'])
    return bool(cid is None or store._pending_character(cid) or cid in store.invalidated_characters(streamer['id'])
        or identity and (not identity['verified'] or identity['risk']))


def selectable_character(store, channel, cid):
    if type(cid) is not int or not 0<cid<2**63:raise ValueError('select a saved character')
    streamer=store._channel(channel)
    character=store.db.execute('SELECT id,label FROM characters WHERE id=? AND streamer_id=?',(cid,streamer['id'])).fetchone()
    if not character or character['label']==PLACEHOLDER_CHARACTER or cid in store.invalidated_characters(streamer['id']):
        raise ValueError('select a valid saved character belonging to this streamer')
    return dict(character)


def validate_policy(store, value):
    from ..identity.reviewed_names import validate, family
    rules = validate(value.get('reviewed_names', []))
    if rules and not value['automatic_characters']:
        raise ValueError('reviewed names require automatic character recognition')
    existing = store.db.execute('SELECT id FROM streamers WHERE login=?', (value['channel'],)).fetchone()
    if existing:
        invalid = store.invalidated_characters(existing['id'])
        for row in rules:
            found = store.db.execute('SELECT id,label FROM characters WHERE streamer_id=? AND label=? COLLATE NOCASE',
                                    (existing['id'], row['name'])).fetchall()
            if len(found) > 1 or found and (found[0]['label'] != row['name'] or found[0]['id'] in invalid):
                raise ValueError('reviewed name is duplicated, invalidated or has a different saved spelling')
            job = store.character_job(found[0]['id']) if found else None
            if job and family(job['job']) not in (None, row['family']):
                raise ValueError('reviewed family conflicts with the saved character job')
    for k in FLAGS+('experimental_neural_level','save_crops','discover_characters','capture_1440p'):
        if type(value.get(k)) is not bool:raise ValueError(f'{k} must be an explicit boolean')
    for k,low,high in (('interval',5,300),('timeout',1,30),('max_age',1,30),('ocr_timeout',1,30)):
        n=value.get(k)
        if type(n) not in (int,float) or not math.isfinite(n) or not low<=n<=high:
            raise ValueError(f'{k} must be {low}..{high}')
    if not isinstance(value.get('quality'),str):raise ValueError('quality must be a named Twitch rendition')
    Source('twitch',value['channel'],value['quality']).streamlink_command()  # Syntax only, no network.
    existing=store.db.execute('SELECT id,selected_character_id FROM streamers WHERE login=?',(value['channel'],)).fetchone()
    identity=(adopted_state(store,existing['id']) or discovery_state(store,existing['id'])) if existing else None
    if value['automatic_characters']:
        if value['interval']>60:raise ValueError('automatic name confirmation requires interval <=60s')
        if value['origin']=='existing' and not (identity and identity.get('type')=='existing_tracker_state'):
            raise ValueError('historical character identity needs explicit adoption before automatic OCR can be enabled')


def preview(store, raw):
    if not ready(store):raise ValueError('initialize the database roster before editing')
    if not isinstance(raw,dict) or raw.keys()-{'action','channel','reason','selected_character_id','authorized',*FLAGS,*DEFAULTS}:
        raise ValueError('invalid streamer configuration fields')
    action=raw.get('action'); login=raw.get('channel')
    if action not in ('roster_add','roster_update') or not isinstance(login,str) or not re.fullmatch('[A-Za-z0-9_]{1,25}',login):
        raise ValueError('use a Twitch login and a streamer add/update action')
    login=login.lower()
    reason=raw.get('reason','')
    if not isinstance(reason,str) or not reason.strip() or len(reason)>1000 or any(ord(c)<32 for c in reason):
        raise ValueError('a single-line reason is required')
    before=entry(store,login)
    if action=='roster_add':
        if before:raise ValueError('streamer already has roster settings; edit it instead')
        historical=store.db.execute('SELECT id FROM streamers WHERE login=?',(login,)).fetchone()
        if not historical and (former:=streamer_aliases.load(store).get(login)):
            raise ValueError(f'{login} is a former username of {former["channel"]}; review that alias before adding it')
        value=dict(channel=login,origin='existing' if historical else 'discovered',tracking_enabled=False,
                   public_visible=True,automatic_characters=not historical,**DEFAULTS)
    else:
        if not before:raise ValueError('streamer is not managed')
        value=dict(before)
    value.update({k:v for k,v in raw.items() if k in FLAGS or k in DEFAULTS})
    selected=None
    if 'selected_character_id' in raw:
        if not before or before['tracking_enabled']:raise ValueError('pause tracking before selecting a character')
        selected=selectable_character(store,login,raw['selected_character_id'])
        value['selected_character_id']=selected['id']
    validate_policy(store,value)
    plan=dict(event_id='roster:'+uuid.uuid4().hex,channel=login,before=before,after=value,reason=reason)
    if selected:plan['selection']=selected
    plan['fingerprint']=digest(plan)
    return plan


def commit(store, plan):
    if digest({k:v for k,v in plan.items() if k!='fingerprint'})!=plan['fingerprint']:raise ValueError('modified roster preview')
    login = plan['channel']
    first_add = plan['before'] is None and plan['after']['origin'] == 'discovered'
    account = None
    if first_add and not store.db.execute('SELECT 1 FROM streamer_roster_events WHERE event_id=?', (plan['event_id'],)).fetchone():
        try:
            account = _twitch_users.lookup('login', [login]).get(login)
        except AuthError:
            pass  # Local installations can add a channel before configuring Twitch credentials.
    with store._transaction():
        done=store.db.execute('SELECT * FROM streamer_roster_events WHERE event_id=?',(plan['event_id'],)).fetchone()
        if done:
            if done['fingerprint']!=plan['fingerprint']:raise ValueError('roster decision ID reused')
            return dict(saved=True,duplicate=True,configuration=json.loads(done['after_json']))
        if entry(store,plan['channel'])!=plan['before']:raise ValueError('streamer settings changed since preview; review again')
        if plan.get('selection'):
            if selectable_character(store,plan['channel'],plan['selection']['id'])!=plan['selection']:
                raise ValueError('character changed since preview; review again')
        value=plan['after']; validate_policy(store,value)
        if first_add and store.db.execute('SELECT 1 FROM streamers WHERE login=?', (login,)).fetchone():
            raise ValueError('streamer was added since preview; review again')
        sid=store.add_channel(plan['channel'])
        if account:
            streamer_accounts.bind(store, sid, login, account['id'])
        for row in value['reviewed_names']:
            cid=store.add_character(plan['channel'],row['name'])
            if store.character_job(cid) is None:
                store.set_character_job(cid,row['family'],source='manual_admin',evidence=dict(roster_event=plan['event_id']))
        revision=(plan['before'] or {}).get('revision',0)+1
        identity=dict(type='character_discovery',scope_id=f'roster-discovery:{sid}',started=False,verified=False,risk=None)
        store.db.execute('''INSERT INTO streamer_capture VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(streamer_id) DO UPDATE SET authorized=excluded.authorized,tracking_enabled=excluded.tracking_enabled,
                public_visible=excluded.public_visible,automatic_characters=excluded.automatic_characters,
                settings_json=excluded.settings_json,revision=excluded.revision,updated_at=excluded.updated_at''',
            (sid,1,*[int(value[k]) for k in FLAGS],json.dumps({k:value[k] for k in DEFAULTS}),value['origin'],revision,utc(),
             json.dumps(identity) if value['origin']=='discovered' else None))
        if plan.get('selection'):
            selected=plan['selection']
            store.select_character(plan['channel'],selected['id'])
            adopted=adopted_state(store,sid)
            identity=adopted or discovery_state(store,sid) or dict(type='character_discovery',scope_id=f'roster-discovery:{sid}')
            if identity:
                identity.update(started=True,verified=True,risk=None,verification=dict(source='operator_confirmed',
                    character_id=selected['id'],name=selected['label'],event_id=plan['event_id'],recorded_at=utc()))
                if adopted:
                    from ..identity.automatic_adoption import save_state
                    save_state(store,sid,identity)
                else:save_identity(store,sid,identity)
        after=entry(store,plan['channel'])
        store.db.execute('INSERT INTO streamer_roster_events VALUES(?,?,?,?,?,?,?)',(plan['event_id'],sid,plan['fingerprint'],
            json.dumps(plan['before']),json.dumps(after),plan['reason'],utc()))
        result = dict(saved=True,duplicate=False,configuration=after)
        if first_add:result['twitch_account_bound'] = account is not None
        return result


def visible(store):
    if not ready(store):return {}
    return {r[0]:bool(r[1]) for r in store.db.execute('''SELECT s.login,COALESCE(c.public_visible,0)
        FROM streamers s LEFT JOIN streamer_capture c ON c.streamer_id=s.id''')}


def status(store):
    rows=entries(store)
    for row in rows:
        s=store._channel(row['channel']); cid=s['selected_character_id']
        character=store.db.execute('SELECT id,label FROM characters WHERE id=?',(cid,)).fetchone()
        runtime=store.db.execute('SELECT * FROM streamer_runtime WHERE streamer_id=?',(s['id'],)).fetchone()
        session=store._open_session(s['id'])
        latest=store.db.execute('''SELECT a.received_at,a.attempted_at FROM diagnostic_attempts a WHERE a.run_id=(
            SELECT run_id FROM diagnostic_runs WHERE session_id=? ORDER BY rowid DESC LIMIT 1) ORDER BY a.id DESC LIMIT 1''',
            (session['id'],)).fetchone() if session else None
        floor=store.db.execute('SELECT level FROM character_level_guard WHERE character_id=?',(cid,)).fetchone()
        row.update(character=dict(character) if character and character['label']!='PendingOCR' else None,
                   characters=[dict(id=c['id'],label=c['label']) for c in store.state(row['channel'])['characters']
                       if c['label']!=PLACEHOLDER_CHARACTER and c['id'] not in store.invalidated_characters(s['id'])],
                   identity=adopted_state(store,s['id']) or discovery_state(store,s['id']),runtime=dict(runtime) if runtime else None,
                   validated_level=floor[0] if floor else None,
                   last_capture_at=(latest['received_at'] or latest['attempted_at']) if latest else None)
    return rows


def bootstrap_preview(path, rows, automatic, reason):
    path=Path(path).resolve(strict=True); info=ownership(path)
    if not isinstance(reason,str) or not reason.strip():raise ValueError('bootstrap reason is required')
    if not rows or not set(automatic)<={r['channel'] for r in rows}:
        raise ValueError('choose at least one configured channel and an explicit automatic subset')
    with Store(path,read_only=True) as source, source._transaction():
        if source.schema_version not in (10,11) or ready(source):raise ValueError('bootstrap supports schema 10..11 exactly once')
        proposed=[]
        for row in rows:
            if row['source']!='twitch':raise ValueError('database roster currently manages Twitch sources only')
            s=source._channel(row['channel'])
            if s['selected_character_id'] is None:raise ValueError('existing assignment has no selected character; review before bootstrap')
            value=dict(channel=row['channel'],origin='existing',
                tracking_enabled=row.get('enabled',True),public_visible=True,automatic_characters=row['channel'] in automatic,
                **{k:row.get(k,v) for k,v in DEFAULTS.items()})
            value['interval']=row.get('interval',15)  # Preserve the legacy capture default during import.
            validate_policy(source,value)
            proposed.append(value)
        plan=dict(version=1,database=str(path),marker=info,schema=source.schema_version,rows=proposed,
                  state_sha256=database_digest(source),reason=reason)
        plan['identities']=[dict(source.db.execute('''SELECT s.login AS channel,s.id AS streamer_id,c.id AS character_id,c.label AS character
            FROM streamers s JOIN characters c ON c.id=s.selected_character_id WHERE s.login=?''',(row['channel'],)).fetchone()) for row in rows]
        plan['fingerprint']=digest(plan)
        with tempfile.TemporaryDirectory(prefix='exp-roster-preview-') as folder:
            copied=Path(folder)/'preview.sqlite3'
            with closing(sqlite3.connect(copied)) as target:source.db.backup(target)
            with Store(copied) as target, target._transaction():bootstrap_change(target,plan)
        return plan


def bootstrap_change(store, plan):
    if store.schema_version==10:
        for statement in MIGRATION_11:store.db.execute(statement)
        store.schema_version=11
    store.db.execute('PRAGMA user_version=11')
    if ready(store):raise ValueError('roster already bootstrapped')
    store.db.execute('INSERT INTO streamer_roster_bootstrap VALUES(1,?,?)',(plan['fingerprint'],utc()))
    for value in plan['rows']:
        raw=dict(action='roster_add',reason=plan['reason'],**{k:v for k,v in value.items() if k!='origin'})
        commit(store,preview(store,raw))


def bootstrap_apply(path, plan, *, confirm, backup):
    path=Path(path).resolve(strict=True)
    if (not isinstance(plan,dict) or plan.get('version')!=1 or plan.get('database')!=str(path) or
        digest({k:v for k,v in plan.items() if k!='fingerprint'})!=plan.get('fingerprint')):raise ValueError('modified or wrong database preview')
    if confirm!='bootstrap-roster:'+plan['fingerprint'][:16]:raise ValueError('exact bootstrap confirmation token required')
    info=ownership(path)
    with writer_lease(marker(path)) as lease, Store(path,read_only=True) as store:
        if json.load(lease)!=info or info!=plan['marker']:raise ValueError('ownership changed since preview')
        store.db.close();store.db=sqlite3.connect(path,isolation_level=None,timeout=0);store.db.row_factory=sqlite3.Row
        store.db.execute('PRAGMA foreign_keys=ON');store.read_only=False
        if store.db.execute('PRAGMA journal_mode').fetchone()[0]!='wal':raise ValueError('existing WAL database required')
        store.db.execute('BEGIN EXCLUSIVE')
        try:
            if ready(store):
                if store.db.execute('SELECT fingerprint FROM streamer_roster_bootstrap').fetchone()[0]==plan['fingerprint']:return dict(duplicate=True)
                raise ValueError('roster already bootstrapped')
            if database_digest(store)!=plan['state_sha256']:raise ValueError('stale bootstrap preview; review again while stopped')
            with Path(backup).open('xb'):pass
            with Store(path,read_only=True) as source, closing(sqlite3.connect(backup)) as target:source.db.backup(target)
            with Store(backup,read_only=True) as saved:
                if database_digest(saved)!=plan['state_sha256'] or saved.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('backup verification failed')
            bootstrap_change(store,plan)
            if store.db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('roster foreign key check failed')
            store.db.execute('COMMIT')
            return dict(duplicate=False,channels=len(plan['rows']),backup=str(Path(backup).resolve()))
        finally:
            if store.db.in_transaction:store.db.execute('ROLLBACK')
