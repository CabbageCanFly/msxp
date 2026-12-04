"""Writer-thread ownership of capture logs, run rotation and identity-switch receipts.

SQLite commits precede lane/identity changes. Failed persistence leaves the run
unfinished and its private log available for explicit replay recovery.
"""
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

from exp_tracker.runtime import capture
from exp_tracker.runtime.capture_report import report_attempt
from exp_tracker.identity.character_automation import AutonomousCharacters, original
from exp_tracker.identity.jobs import min_level
from exp_tracker.identity.automatic_adoption import APP
from exp_tracker.history.diagnostics import Diagnostics, identity_held
from exp_tracker.ocr.models import PLACEHOLDER_CHARACTER
from exp_tracker.storage.retention_files import OperatorLog


class RunWriter:
    def __init__(self, store, database, directory, monitor, active_runs, args, *, native=None, streamlink=None):
        self.store, self.database, self.directory = store, database, directory
        self.monitor, self.active_runs, self.args = monitor, active_runs, args
        self.native, self.streamlink = native, streamlink
        self.diagnostic, self.automation = Diagnostics(store), AutonomousCharacters(store)
        self.instance, self.handles = uuid.uuid4().hex, {}
        self.operator = OperatorLog(directory)

    def close(self):
        try:
            for handle in self.handles.values():handle.close()
        finally:
            self.operator.__exit__(None,None,None)

    def report(self, lane, record, committed):
        print(report_attempt(record,committed,database=self.database,channel=lane['channel'],
            neural_enabled=lane['args'].experimental_neural_level).replace('#',
                f"{lane['channel']} [{lane.get('character')}] #",1),flush=True)

    def open_run(self, lane, run_id, previous=None):
        lane['run_id']=run_id
        if previous:
            lane['args'].output=self.directory/lane['channel']/run_id/'capture.jsonl'
        lane['args'].output.parent.mkdir(parents=True, exist_ok=False)
        lane['log'] = lane['args'].output.open('x', encoding='utf-8'); self.handles[lane['channel']]=lane['log']
        header = capture.configuration(lane['args'], lane['table_bytes'], lane['table'], lane['run_id'])
        source=lane['source']
        identity=(source.kind, str(Path(source.value).resolve()) if source.kind=='file' else source.value)
        header.update(coordinator=APP,coordinator_instance=self.instance,
            source_identity=hashlib.sha256(json.dumps(identity).encode()).hexdigest(),
            source_kind=source.kind,start_reason='scheduled_rotation' if previous else 'process_start',
            previous_run_id=previous,offline_fast_test=self.args.offline_fast_test,timing_mode='real',
            **({'stagger_capture':True} if self.args.stagger_capture else {}),
            **({'resident_tesseract':self.native} if self.native else {}),
            **({'layout_first_hud':True} if lane['args'].layout_first_hud else {}),
            **({'preloaded_streamlink':True} if self.streamlink else {}))
        if self.args.db_roster is not None:header.update(database_roster=True,roster_revision=lane['roster_revision'])
        lane['log'].write(json.dumps(header)+'\n'); lane['log'].flush()
        lane['configuration']=header
        return header

    def persist(self, lane, record):
        if lane['args'].automatic_characters and record['type']=='attempt':
            return self.automatic(lane,record)
        record = identity_held(record)  # Before the log too, so replay stores the same payload.
        if record['type']=='summary' and lane.get('rotation_failed'):
            raise ValueError('Rotation intent already logged; keep database run unfinished')
        record['resources'] = self.monitor.snapshot()
        lane['log'].write(json.dumps(record,allow_nan=False)+'\n'); lane['log'].flush()
        committed = False
        try:
            if record['type']=='summary' and lane.get('persistence_failed'):
                raise ValueError('Keep database run unfinished for explicit replay recovery')
            self.diagnostic.append(lane['run_id'], record)
            committed = True
            if record['type']=='attempt': lane['commits'] += 1
        finally:
            self.operator.write(json.dumps(dict(channel=lane['channel'],run_id=lane['run_id'],
                index=record.get('index'),type=record['type'],sqlite_committed=committed,
                status=record.get('status'),reasons=record.get('reasons',[]),
                timings=record.get('timings',{})))+'\n'); self.operator.flush()
            if record['type']=='attempt':
                self.report(lane,record,committed)

    def automatic(self, lane, record):
        record['resources']=self.monitor.snapshot()
        following=uuid.uuid4().hex
        header=capture.configuration(lane['args'],lane['table_bytes'],lane['table'],following)
        old_header=lane['configuration']
        header.update({k:old_header[k] for k in ('coordinator','coordinator_instance','source_identity','source_kind','offline_fast_test','timing_mode','database_roster','roster_revision','stagger_capture','resident_tesseract','layout_first_hud','preloaded_streamlink') if k in old_header})
        pending={}
        def write(receipt, payload):
            handle=lane['log']
            if receipt['switched']:
                path=self.directory/lane['channel']/following/'capture.jsonl'
                path.parent.mkdir(parents=True,exist_ok=False)
                handle=path.open('x',encoding='utf-8')
                pending.update(log=handle,path=path)
                lane['log'].write(json.dumps(receipt['summary'])+'\n');lane['log'].flush()
                handle.write(json.dumps(receipt['configuration'])+'\n')
            handle.write(json.dumps(payload,allow_nan=False)+'\n');handle.flush()
        try:
            receipt=self.automation.append(lane['run_id'],record,following,header,write=write)
        except BaseException:
            if pending: pending['log'].close()
            raise
        if receipt['switched']:
            previous,old=lane['run_id'],lane['log']
            lane.update(run_id=receipt['run_id'],character_id=receipt['character_id'],
                session_id=receipt['session_id'],character=receipt['name'],run_attempts=1,log=pending['log'])
            lane['configuration']=receipt['configuration']
            lane['args'].output=pending['path'];self.handles[lane['channel']]=lane['log']
            self.active_runs.discard(previous);self.active_runs.add(lane['run_id'])
            lane['options']['identity'].select(receipt['name'],record['received_at'],source='automatic_two_frame')
            lane['options']['identity'].known=self.saved_names(lane['channel'])
            old.close()
            print(f"{lane['channel']}: automatically selected {receipt['name']} / character {receipt['character_id']} / session {receipt['session_id']}",flush=True)
        else:
            evidence = (record.get('character_name') or {}).get('evidence') or {}
            if (evidence.get('job') or {}).get('status') in ('candidate', 'stale_local_frame'):
                # A vote rejected by the writer must leave job checks enabled.
                saved_job = self.store.character_job(lane['character_id'])
                lane['options']['identity'].job = saved_job['job'] if saved_job else None
        self.sync_identity(lane)
        lane['commits']+=1
        self.report(lane,receipt['record'],True)

    def emit(self, lane, record):
        self.persist(lane, record)
        cache = lane['options'].get('hud_cache')
        if cache is not None and record.get('current'):
            # Level confirmation counts only full-frame name votes: two for a skip, five for a
            # percentage-only level-up, so cached captures must not wait out the vote window.
            # A neural read above the floor needs them too: a skip's chain starts only on one.
            pending_jump = self.store.db.execute('''SELECT 1 FROM character_level_guard
                WHERE character_id=? AND (json_extract(pending_json, '$.level') > level OR ? > level)''',
                (lane['character_id'], (record.get('neural_level') or {}).get('level'))).fetchone()
            # A misread name holds frames until a full-frame read clears it; one rescan can be blurry too.
            saved = self.store.db.execute('SELECT payload_json FROM diagnostic_attempts WHERE run_id=? AND attempt_index=?',
                (lane['run_id'], record['index'])).fetchone()
            if pending_jump or saved and original(json.loads(saved[0])).get('automatic_identity_risk'):
                cache.doubt = True

    def rotate(self, lane):
        previous=lane['run_id']; following=uuid.uuid4().hex
        summary=dict(type='summary',trusted=False,attempts=60,interrupted=False,
            completion_reason='scheduled_rotation',next_run_id=following)
        old,old_output,old_header=lane['log'],lane['args'].output,lane['configuration']
        try:
            old.write(json.dumps(summary)+'\n');old.flush()
            header=self.open_run(lane,following,previous)
            self.diagnostic.rotate(previous,following,lane['channel'],summary,header)
        except (OSError,sqlite3.Error,ValueError):
            lane['rotation_failed']=True
            if lane['log'] is not old: lane['log'].close()
            lane.update(run_id=previous,log=old,configuration=old_header)
            lane['args'].output=old_output
            self.handles[lane['channel']]=old
            self.operator.write(json.dumps(dict(type='lifecycle_failure',channel=lane['channel'],
                run_id=previous,proposed_run_id=following,state='stopped',
                reason='rotation_failed',sqlite_committed=False))+'\n');self.operator.flush()
            print(f"{lane['channel']}: rotation NOT committed; capture stopped for this channel; original run preserved, inspect private logs",flush=True)
            raise
        else:
            old.close()
        self.active_runs.discard(previous);self.active_runs.add(following)
        print(f"{lane['channel']}: scheduled rotation after 60 committed attempts; session {lane['session_id']} retained",flush=True)

    def sync_identity(self, lane):
        """Job checks follow the saved level and job, not one frame's readings: a restart or switch reads
        the job only when the character could have advanced."""
        identity=lane['options'].get('identity')
        if identity is None:return
        row=self.store.db.execute('SELECT level FROM character_level_guard WHERE character_id=?',(lane['character_id'],)).fetchone()
        identity.level=row[0] if row else None
        if identity.job is None and (saved:=self.store.character_job(lane['character_id'])):
            if identity.level is None or min_level(saved['job'])<=identity.level:  # A restarted character starts over.
                identity.job=identity.job_seen=saved['job']

    def saved_names(self, channel):
        # shortcut: admin renames/invalidations mid-run reach capture on the next switch or restart; automation still refuses ruled-out names.
        streamer=self.store._channel(channel);ruled=self.store.invalidated_characters(streamer['id'])
        return tuple(label for id,label in self.store.db.execute('SELECT id,label FROM characters WHERE streamer_id=?',(streamer['id'],))
                     if id not in ruled and label!=PLACEHOLDER_CHARACTER)
