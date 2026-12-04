"""Read-only username metadata; tables are installed only by an explicit merge or rename."""
import json
from urllib.parse import parse_qs, urlencode


DDL = (
    '''CREATE TABLE IF NOT EXISTS streamer_aliases (
        source_streamer_id INTEGER PRIMARY KEY REFERENCES streamers(id),
        login TEXT NOT NULL UNIQUE, streamer_id INTEGER NOT NULL REFERENCES streamers(id),
        character_map_json TEXT NOT NULL, recorded_at TEXT NOT NULL,
        CHECK(source_streamer_id!=streamer_id))''',
    '''CREATE TABLE IF NOT EXISTS streamer_merges (
        id INTEGER PRIMARY KEY, source_streamer_id INTEGER NOT NULL REFERENCES streamers(id),
        streamer_id INTEGER NOT NULL REFERENCES streamers(id), receipt_json TEXT NOT NULL, recorded_at TEXT NOT NULL)''',
    # A rename keeps one streamer row; its former login has no row of its own.
    '''CREATE TABLE IF NOT EXISTS streamer_renames (
        login TEXT PRIMARY KEY, streamer_id INTEGER NOT NULL REFERENCES streamers(id), recorded_at TEXT NOT NULL)''',
    '''CREATE TRIGGER IF NOT EXISTS retired_streamer_capture BEFORE UPDATE ON streamer_capture
        WHEN (NEW.tracking_enabled=1 OR NEW.public_visible=1)
            AND EXISTS(SELECT 1 FROM streamer_aliases WHERE source_streamer_id=NEW.streamer_id)
        BEGIN SELECT RAISE(ABORT,'retired Twitch username; configure its current profile'); END''',
    *tuple(f'''CREATE TRIGGER IF NOT EXISTS streamer_merge_no_{action.lower()} BEFORE {action} ON streamer_merges
        BEGIN SELECT RAISE(ABORT,'streamer merge audit is append-only'); END''' for action in ('UPDATE','DELETE')),
)


QUERIES = dict(
    streamer_aliases='''SELECT a.login,s.login,a.character_map_json,a.recorded_at FROM streamer_aliases a JOIN streamers s ON s.id=a.streamer_id''',
    streamer_renames='''SELECT r.login,s.login,'{}',r.recorded_at FROM streamer_renames r JOIN streamers s ON s.id=r.streamer_id''')


def load(store):
    queries=[q for table,q in QUERIES.items()
        if store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()]
    if not queries:return {}
    return {r[0]:dict(channel=r[1],characters=json.loads(r[2]))
        for r in store.db.execute(' UNION ALL '.join(queries)+' ORDER BY 4 DESC,1')}


def previous(aliases):
    result={}
    for old,record in aliases.items():result.setdefault(record['channel'],[]).append(old)
    return result


def canonical(aliases,channel,query):
    """Keep query options intact, remapping only explicitly merged character IDs."""
    target=aliases.get(channel,{}).get('channel',channel)
    records=[record for record in aliases.values() if record['channel']==target]
    if not records:return channel,query
    values=parse_qs(query,keep_blank_values=True)
    character=values.get('character')
    if character and len(character)==1:
        mapped=next((record['characters'][character[0]] for record in records if character[0] in record['characters']),character[0])
        if str(mapped)!=character[0]:
            values['character']=[str(mapped)];query=urlencode(values,doseq=True)
    return target,query
