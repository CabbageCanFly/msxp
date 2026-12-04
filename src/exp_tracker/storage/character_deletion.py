"""Permanent deletion of an invalidated character: every row that names it goes, and one receipt stays.

Its name is then free: if capture reads it again, it starts as a new character.
"""
import json

from .retention import live_runs
from .store import utc

# Append-only audit tables lose only this character's rows; their guards are recreated in the same transaction.
GUARDS = ('manual_no_delete', 'rename_no_delete', 'reading_batches_no_delete', 'reading_events_no_delete', 'reading_commits_no_delete')
BATCHES = 'SELECT id FROM reading_batches WHERE character_id=:c'
SESSIONS = 'SELECT id FROM sessions WHERE character_id=:c'
RUNS = 'SELECT run_id FROM diagnostic_runs WHERE character_id=:c'
# Children before parents: foreign keys are checked after every statement, so a missed reference aborts the whole deletion.
STEPS = (('reading_commits', f'batch_id IN ({BATCHES})'),
         ('reading_events', f'batch_id IN ({BATCHES}) OR session_id IN ({SESSIONS})'),
         *((table, 'character_id=:c') for table in ('reading_batches', 'manual_corrections', 'character_renames',
             'character_invalidations', 'character_jobs', 'character_resets', 'level_releases', 'daily_character_exp', 'character_level_guard', 'retention_state',
             'automatic_character_events', 'tracking_state', 'observations')),
         ('trusted_checkpoints', f'session_id IN ({SESSIONS})'),
         ('diagnostic_attempts', f'run_id IN ({RUNS}) OR session_id IN ({SESSIONS})'),
         ('diagnostic_runs', 'character_id=:c'), ('sessions', 'character_id=:c'), ('characters', 'id=:c'))


def delete(store, login, character_id, *, reason):
    if type(character_id) is not int or character_id < 1:raise ValueError('invalid character ID')
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000 or any(ord(c) < 32 for c in reason):
        raise ValueError('a reason of 1..1000 characters without controls is required')
    db = store.db
    with store._transaction():
        streamer = store._channel(login)
        character = db.execute('SELECT * FROM characters WHERE id=? AND streamer_id=?', (character_id, streamer['id'])).fetchone()
        if character is None:raise ValueError('character does not belong to channel')
        if character_id not in store.invalidated_characters(streamer['id']):raise ValueError('invalidate the character before deleting it')
        if streamer['selected_character_id'] == character_id:raise ValueError('the selected character cannot be deleted')
        sessions = {r[0] for r in db.execute(SESSIONS, dict(c=character_id))}
        if (db.execute('SELECT 1 FROM sessions WHERE character_id=? AND ended_at IS NULL', (character_id,)).fetchone()
                or {r[0] for r in db.execute(RUNS, dict(c=character_id))} & live_runs(store)):
            raise ValueError('the character still has an open session or capture run; delete it once capture has moved on')
        # SQLite gives a new row the highest ID plus one: deleting the newest would hand its ID, which the API and tracker
        # key caches on, to the next character or session.
        if (character_id == db.execute('SELECT MAX(id) FROM characters').fetchone()[0]
                or db.execute('SELECT MAX(id) FROM sessions').fetchone()[0] in sessions):
            raise ValueError('this is the newest character or session in the database; delete it after another is recorded (usually within the hour)')
        if db.execute("SELECT 1 FROM automatic_character_events WHERE character_id=? AND event_id LIKE 'existing-auto-state:%'",
                      (character_id,)).fetchone():
            raise ValueError("the channel's adoption record names this character; it cannot be deleted")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='streamer_aliases'").fetchone():
            for (mapping,) in db.execute('SELECT character_map_json FROM streamer_aliases'):
                if character_id in {int(k) for k in json.loads(mapping)} | set(json.loads(mapping).values()):
                    raise ValueError('a username merge maps this character; it cannot be deleted')
        # Raw IDs are never recycled (as after retention), even when this character held the newest run or reading.
        db.execute('''UPDATE retention_meta SET attempt_id=MAX(attempt_id,(SELECT COALESCE(MAX(rowid),0) FROM diagnostic_attempts)),
            run_id=MAX(run_id,(SELECT COALESCE(MAX(rowid),0) FROM diagnostic_runs)),
            observation_id=MAX(observation_id,(SELECT COALESCE(MAX(rowid),0) FROM observations)) WHERE id=1''')
        guards = db.execute(f"SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name IN ({','.join('?' * len(GUARDS))})",
                            GUARDS).fetchall()
        for name, _ in guards:db.execute(f'DROP TRIGGER {name}')
        removed = {}
        for table, where in STEPS:
            count = db.execute(f'DELETE FROM {table} WHERE {where}', dict(c=character_id)).rowcount
            if count:removed[table] = count
        for _, sql in guards:db.execute(sql)
        row = db.execute('''INSERT INTO character_deletions(streamer_id,character_id,label,reason,removed_json,recorded_at)
            VALUES(?,?,?,?,?,?)''', (streamer['id'], character_id, character['label'], reason, json.dumps(removed), utc())).lastrowid
        return dict(id=row, character_id=character_id, label=character['label'], reason=reason, removed=removed)
