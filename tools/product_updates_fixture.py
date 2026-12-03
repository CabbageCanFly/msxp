"""Private browser-test server: immutable saved replay + explicitly synthetic window control.

No OCR, network capture, HTTP writes or source retiming. stdin controls replay stages.
"""
import argparse
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import sys
import threading

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from exp_tracker.storage.store import Store
from exp_tracker.history.diagnostics import Diagnostics
from exp_tracker.api.server import create_server


def log_trial(database,port,path,*,commands=None):
    """Step forward through one saved log; future rows never enter the preview DB."""
    from exp_tracker.evidence.diagnostic_log import DiagnosticLog,MAX_LINE
    from exp_tracker.history.diagnostics import MAX_REPLAY_BYTES
    path=DiagnosticLog(path).validate_path()
    with path.open('rb') as handle:payload=handle.read(MAX_REPLAY_BYTES+1)
    lines=payload.splitlines()
    if len(payload)>MAX_REPLAY_BYTES or not payload.endswith(b'\n') or not 3<=len(lines)<=62 or any(len(s)>MAX_LINE for s in lines):
        raise ValueError('Expected a completed shadow log, at most 60 attempts / 4 MiB')
    records=[json.loads(s) for s in lines]
    configuration=records[0];summary=records[-1];rows=records[1:-1]
    if configuration.get('type')!='configuration' or summary.get('type')!='summary' or any(r.get('type')!='attempt' for r in rows):
        raise ValueError('Expected configuration, attempts and summary')
    if any(r.get('source',{}).get('kind')!='file' for r in rows):
        raise ValueError('This step-through preview requires local-video evidence')
    seconds=[r['source']['requested_video_offset_seconds'] for r in rows]
    if any(type(t) not in (int,float) or not 0<=t<=86400 for t in seconds) or seconds!=sorted(set(seconds)):
        raise ValueError('Expected distinct increasing video offsets')
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    previous=(server_module.datetime,diagnostic_module.datetime)
    class Clock(datetime):
        at=datetime.fromisoformat(rows[0]['received_at'])
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=Clock
    try:
        with Store(database) as store:
            channel='video_review';store.add_channel(channel)
            cid=store.add_character(channel,'Local video replay');store.select_character(channel,cid)
            store.start_session(channel,at=Clock.at)
            d=Diagnostics(store);run=configuration.get('run_id') or 'video-review'
            d.begin(run,channel,configuration);last=0
            def stage(stop):
                nonlocal last
                for row in rows[last:stop]:d.append(run,row)
                last=stop;Clock.at=datetime.fromisoformat(rows[last-1]['received_at'])
                if last==len(rows):d.append(run,summary)
                assert not store.db.execute('SELECT 1 FROM observations').fetchone()
                print(json.dumps(dict(through_seconds=seconds[last-1],attempts=last,as_of=Clock.at.isoformat(),offline=True)),flush=True)
            stage(1)
            with create_server(database,port=port,diagnostic_dashboard=True) as http:
                http.quiet=True;thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
                print(f'Offline preview: http://127.0.0.1:{http.server_port}/stream/{channel}\nEnter video seconds, next, or all; forward only. Ctrl+C stops.',flush=True)
                try:
                    for line in sys.stdin if commands is None else commands:
                        action=line.strip()
                        try:
                            stop=(last+1 if action=='next' else len(rows) if action=='all' else
                                  sum(t<=float(action) for t in seconds))
                        except ValueError:
                            print('Enter video seconds, next, or all.',flush=True);continue
                        if not last<stop<=len(rows):
                            print('Choose a later sampled video time.',flush=True);continue
                        stage(stop)
                finally:http.shutdown();thread.join(2)
    finally:server_module.datetime,diagnostic_module.datetime=previous


def window_trial(database,port):
    """Actual rotation logs, causal prefix clock; never retimes or recaptures sources."""
    root=Path('private/multi-alpha/runs/20261018T005419Z-6d0af805')
    logs={}
    for channel in ('streamer_a','streamer_b'):
        paths=list((root/channel).rglob('capture.jsonl'))
        logs[channel]=sorted(([json.loads(s) for s in p.read_text().splitlines()] for p in paths),
            key=lambda records:next(r['attempted_at'] for r in records if r['type']=='attempt'))[:2]
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    class ReviewClock(datetime):
        at=None
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=ReviewClock
    with Store(database) as store:
        d=Diagnostics(store)
        def stage(stop):
            stamps=[]
            for channel,runs in logs.items():
                if stop==42:
                    store.add_channel(channel);cid=store.add_character(channel,'Saved review')
                    store.select_character(channel,cid);store.start_session(channel)
                    d.begin(runs[0][0]['run_id'],channel,runs[0][0])
                for number,records in enumerate(runs):
                    if number and stop<=60:continue
                    if number and stop==61:d.begin(records[0]['run_id'],channel,records[0])
                    for r in records[1:]:
                        ordinal=number*60+r.get('index',60)
                        lower=0 if stop==42 else 42 if stop==61 else 61
                        if r['type']=='attempt' and lower<ordinal<=stop:d.append(records[0]['run_id'],r)
                        if r['type']=='summary' and number==0 and stop==61:d.append(records[0]['run_id'],r)
                        if r['type']=='attempt' and ordinal<=stop and r.get('received_at'):stamps.append(datetime.fromisoformat(r['received_at']))
            ReviewClock.at=max(stamps)
            assert not store.db.execute('select 1 from observations').fetchone()
        stage(42)
        with create_server(database,port=port,diagnostic_dashboard=True) as http:
            http.quiet=True;thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True,port=http.server_port)),flush=True)
            try:
                for expected,stop in (('advance',61),('finish',70)):
                    command=next(sys.stdin,None)
                    if command is None:break
                    if command.strip()!=expected:raise ValueError('Ordered replay only')
                    stage(stop);print(json.dumps(dict(stage=expected,as_of=ReviewClock.at.isoformat())),flush=True)
                for command in sys.stdin:
                    if command.strip()!='stale':raise ValueError('Replay complete')
                    ReviewClock.at+=timedelta(seconds=90)
                    print(json.dumps(dict(stage='stale',as_of=ReviewClock.at.isoformat())),flush=True)
            finally:http.shutdown();thread.join(2)


def rolling_trial(database,port):
    """Actual existing character/session payloads, two causal replay stages."""
    with Store('private/local-alpha/live/streamer_a.sqlite3',read_only=True) as source:
        streamer=source._channel('streamer_a')
        character=source.db.execute('select * from characters where id=?',(streamer['selected_character_id'],)).fetchone()
        runs=[dict(r) for r in source.db.execute('select * from diagnostic_runs where character_id=? order by rowid',(character['id'],))]
        assert len({r['session_id'] for r in runs})==1
        records={r['run_id']:[json.loads(a[0]) for a in source.db.execute('select payload_json from diagnostic_attempts where run_id=? order by attempt_index',(r['run_id'],))] for r in runs}
    second='d747b5b42eef47bd843ce2fa4bf82748'
    assert runs[-1]['run_id']==second and len(records[second])==10
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    class ReviewClock(datetime):
        at=None
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=ReviewClock
    with Store(database) as store:
        store.add_channel('streamer_a');cid=store.add_character('streamer_a',character['label'])
        store.select_character('streamer_a',cid);store.start_session('streamer_a')
        d=Diagnostics(store)
        def load(run):
            rid=run['run_id'];d.begin(rid,'streamer_a',json.loads(run['configuration_json']))
            for record in records[rid]:d.append(rid,record)
            if run['summary_json']:d.append(rid,json.loads(run['summary_json']))
            ReviewClock.at=max(datetime.fromisoformat(r.get('received_at') or r['attempted_at']) for r in records[rid])+timedelta(seconds=4)
        for run in runs[:-1]:load(run)
        with create_server(database,port=port,diagnostic_dashboard=True) as http:
            http.quiet=True;thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True,port=http.server_port)),flush=True)
            try:
                for command in sys.stdin:
                    if command.strip()=='advance':load(runs[-1])
                    elif command.strip()=='expire':ReviewClock.at+=timedelta(days=2)
                    else:raise ValueError('Ordered replay commands only')
                    assert not store.db.execute('select 1 from observations').fetchone()
                    print(json.dumps(dict(stage=command.strip(),as_of=ReviewClock.at.isoformat())),flush=True)
            finally:http.shutdown();thread.join(2)


def historical_trial(database,port):
    root=Path('private/multi-alpha/runs/20261018T043432Z-c0b93f52')
    records={c:[[json.loads(s) for s in p.read_text().splitlines()] for p in sorted((root/c).rglob('capture.jsonl'),key=lambda p:len(p.parts))] for c in ('streamer_a','streamer_b')}
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    class ReviewClock(datetime):
        at=None
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=ReviewClock
    with Store(database) as store:
        d=Diagnostics(store)
        for channel,logs in records.items():
            store.add_channel(channel);cid=store.add_character(channel,'Saved review')
            store.select_character(channel,cid);store.start_session(channel)
            assert len(logs)==2
            for n,log in enumerate(logs):
                d.begin(log[0]['run_id'],channel,log[0])
                for row in log[1:]:
                    if n==0 or row['type']=='attempt' and row['index']<=28:d.append(log[0]['run_id'],row)
        ReviewClock.at=max(datetime.fromisoformat(row['received_at']) for logs in records.values() for row in logs[1] if row['type']=='attempt' and row['index']==28)+timedelta(seconds=4)
        with create_server(database,port=port,diagnostic_dashboard=True) as http:
            http.quiet=True;thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True)),flush=True)
            try:
                for command in sys.stdin:
                    action=command.strip()
                    if action=='finish':
                        for logs in records.values():
                            for row in logs[1][1:]:
                                if row['type']=='summary' or row['index']>28:d.append(logs[1][0]['run_id'],row)
                        ReviewClock.at=max(datetime.fromisoformat(row['received_at']) for logs in records.values() for row in logs[1] if row['type']=='attempt')+timedelta(seconds=4)
                    elif action=='age':ReviewClock.at+=timedelta(minutes=78)
                    else:raise ValueError('finish then age only')
                    assert not store.db.execute('select 1 from observations').fetchone()
                    print(json.dumps(dict(stage=action,as_of=ReviewClock.at.isoformat())),flush=True)
            finally:http.shutdown();thread.join(2)


def resilience_trial(database,port):
    """Frozen actual observations; simulated coordinator/Helix evidence, no network."""
    import os
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    from exp_tracker.twitch.twitch_probe import StreamAvailability
    from exp_tracker.twitch.twitch_auth import AppTokens
    root=Path('private/multi-alpha/runs/20261018T070644Z-33a2d9e1')
    records={c:[json.loads(s) for s in (root/c/'capture.jsonl').read_text().splitlines()] for c in ('streamer_a','streamer_b')}
    class ReviewClock(datetime):
        at=None
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=ReviewClock
    os.environ['TWITCH_CLIENT_ID']=os.environ['TWITCH_ACCESS_TOKEN']='synthetic-fixture-only'
    with Store(database) as store:
        d=Diagnostics(store);last=0
        for c,rows in records.items():
            store.add_channel(c);cid=store.add_character(c,'Saved review');store.select_character(c,cid);store.start_session(c)
            d.begin(rows[0]['run_id'],c,rows[0])
        def load(stop):
            nonlocal last
            for c,rows in records.items():
                for row in rows[1:]:
                    if row['type']=='attempt' and last<row['index']<=stop:d.append(rows[0]['run_id'],row)
            last=stop
            ReviewClock.at=max(datetime.fromisoformat(r.get('received_at') or r['attempted_at'])
                for rows in records.values() for r in rows if r['type']=='attempt' and r['index']==stop)+timedelta(seconds=3)
        load(10)
        with create_server(database,port=port,diagnostic_dashboard=True) as http:
            http.quiet=True
            http.twitch_availability=StreamAvailability(enabled=True,
                fetch=lambda *a,**kw:dict(data=[dict(user_login='streamer_a',type='live')]),clock=lambda:ReviewClock.at.timestamp(),
                auth=AppTokens(env_file=database.parent/'absent.env',environ=dict(TWITCH_CLIENT_ID='synthetic',TWITCH_ACCESS_TOKEN='synthetic'),
                    request=lambda request:dict(client_id='synthetic',expires_in=7200),clock=lambda:ReviewClock.at.timestamp()))
            def running():
                for c,rows in records.items():
                    http.active_run_ids.add(rows[0]['run_id'])
                    http.coordinator_status[c]=dict(state='waiting',updated_at=ReviewClock.at.isoformat(),
                        next_due_at=(ReviewClock.at+timedelta(seconds=20)).isoformat(),requested_interval_seconds=20)
            running();thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True,helix='mocked',coordinator='simulated_saved_replay')),flush=True)
            try:
                for command in sys.stdin:
                    action=command.strip()
                    if action=='gap':load(13);running()
                    elif action=='recover':load(19);running()
                    elif action=='pause':ReviewClock.at+=timedelta(seconds=320);running()
                    elif action=='restart':http.active_run_ids.clear();http.coordinator_status.clear()
                    elif action=='finish':
                        for c,rows in records.items():d.append(rows[0]['run_id'],rows[-1])
                        http.active_run_ids.clear();http.coordinator_status.clear()
                    else:raise ValueError('Bounded resilience commands only')
                    assert not store.db.execute('select 1 from observations').fetchone()
                    print(json.dumps(dict(stage=action,as_of=ReviewClock.at.isoformat())),flush=True)
            finally:http.shutdown();thread.join(2)


def numerical_window_trial(database,port):
    """Saved #21 failure, causal SQLite commits and an explicitly simulated clock."""
    root=Path('private/multi-alpha/runs/20261018T185429Z-fdb644c0')
    saved={c:sorted(([json.loads(s) for s in p.read_text().splitlines()] for p in (root/c).rglob('capture.jsonl')),
        key=lambda records:next(r['attempted_at'] for r in records if r['type']=='attempt')) for c in ('streamer_a','streamer_b')}
    target=next(records for records in saved['streamer_a'] if records[0]['run_id']=='096543bcaabb45f18f07f30eebc4111e')
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    class Clock(datetime):
        at=None
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=Clock
    with Store(database) as store:
        d=Diagnostics(store)
        for channel,runs in saved.items():
            store.add_channel(channel);cid=store.add_character(channel,'Saved review');store.select_character(channel,cid)
            store.start_session(channel,at=datetime.fromisoformat(runs[0][1]['attempted_at']))
        def stage(index):
            Clock.at=datetime.fromisoformat(next(r['received_at'] for r in target if r.get('type')=='attempt' and r['index']==index))
            for channel,runs in saved.items():
                for records in runs:
                    attempts=[r for r in records if r['type']=='attempt']
                    eligible=[r for r in attempts if datetime.fromisoformat(r.get('received_at') or r['attempted_at'])<=Clock.at]
                    if not eligible:continue
                    d.begin(records[0]['run_id'],channel,records[0])
                    for r in eligible:d.append(records[0]['run_id'],r)
                    if len(eligible)==len(attempts):
                        for r in records:
                            if r['type']=='summary':d.append(records[0]['run_id'],r)
            assert not store.db.execute('select 1 from observations').fetchone()
        stage(20)
        with create_server(database,port=port,diagnostic_dashboard=True) as http:
            http.quiet=True
            def activity():
                http.active_run_ids.clear()
                for channel in saved:
                    run=store.db.execute('select run_id from diagnostic_runs where streamer_id=(select id from streamers where login=?) order by rowid desc limit 1',(channel,)).fetchone()[0]
                    http.active_run_ids.add(run)
                    http.coordinator_status[channel]=dict(state='waiting',updated_at=Clock.at.isoformat(),next_due_at=(Clock.at+timedelta(seconds=20)).isoformat(),requested_interval_seconds=20)
            activity();thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True,clock='simulated_as_of',port=http.server_port)),flush=True)
            try:
                for expected,index in (('reject',21),('recover',22),('next',23),('stale',None)):
                    command=next(sys.stdin,None)
                    if command is None:break
                    if command.strip()!=expected:raise ValueError('Ordered replay only')
                    if index:stage(index)
                    else:Clock.at+=timedelta(seconds=400)
                    activity();print(json.dumps(dict(stage=expected,as_of=Clock.at.isoformat())),flush=True)
                for _ in sys.stdin:raise ValueError('Replay complete')
            finally:http.shutdown();thread.join(2)


def eta_followup_trial(database,port):
    """Saved source prefixes; explicitly simulated lifecycle/clock, no retiming."""
    root=Path('private/multi-alpha/runs')
    target=root/'20261018T195958Z-eee70469/streamer_a/93dddb3313a5445e86d7d12dd3fb9917/capture.jsonl'
    streamer_e=root/'20261018T211439Z-794bf39d/streamer_e/capture.jsonl'
    paths=sorted(target.parent.parent.rglob('capture.jsonl'),key=lambda p:next(
        json.loads(s)['attempted_at'] for s in p.read_text().splitlines() if json.loads(s)['type']=='attempt'))
    saved={c:[json.loads(s) for s in p.read_text().splitlines()] for c,p in (('streamer_e',streamer_e),('streamer_a',target))}
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    class Clock(datetime):
        at=None
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=Clock
    with Store(database) as store:
        d=Diagnostics(store)
        for channel,records in saved.items():
            store.add_channel(channel);cid=store.add_character(channel,'Saved review');store.select_character(channel,cid)
            store.start_session(channel,at=datetime.fromisoformat(records[1]['attempted_at']))
        for path in paths:
            if path!=target:d.replay('streamer_a',path)
        for channel,records in saved.items():
            d.begin(records[0]['run_id'],channel,records[0])
        last={'streamer_e':0,'streamer_a':0}
        def stage(n,t):
            for channel,stop in (('streamer_e',n),('streamer_a',t)):
                records=saved[channel]
                for r in records:
                    if r['type']=='attempt' and last[channel]<r['index']<=stop:d.append(records[0]['run_id'],r)
                last[channel]=stop
            Clock.at=datetime.fromisoformat(next(r['received_at'] for r in saved['streamer_e'] if r.get('index')==n and r['type']=='attempt'))
        stage(3,4)
        with create_server(database,port=port,diagnostic_dashboard=True) as http:
            http.quiet=True
            def activity():
                for channel,records in saved.items():
                    http.active_run_ids.add(records[0]['run_id'])
                    http.coordinator_status[channel]=dict(state='waiting',updated_at=Clock.at.isoformat(),
                        next_due_at=(Clock.at+timedelta(seconds=20)).isoformat(),requested_interval_seconds=20)
            activity();thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True,clock='simulated_as_of',port=http.server_port)),flush=True)
            try:
                for action in ('gap','recover','next','restart','expire','age'):
                    command=next(sys.stdin,None)
                    if command is None:break
                    if command.strip()!=action:raise ValueError('Ordered replay only')
                    if action in ('gap','recover','next'):
                        n,t={'gap':(4,5),'recover':(5,6),'next':(7,7)}[action];stage(n,t);activity()
                    elif action=='restart':
                        configuration=dict(saved['streamer_e'][0],run_id='eta-fixture-restart',start_reason='process_start',
                            previous_run_id=None,coordinator_instance='f'*32)
                        d.begin('eta-fixture-restart','streamer_e',configuration)
                        http.active_run_ids.clear();http.coordinator_status.clear()
                    else:Clock.at+=timedelta(hours=2 if action=='expire' else 1)
                    assert not store.db.execute('select 1 from observations').fetchone()
                    print(json.dumps(dict(stage=action,as_of=Clock.at.isoformat())),flush=True)
                for _ in sys.stdin:raise ValueError('Replay complete')
            finally:http.shutdown();thread.join(2)


def cross_level_trial(database,port):
    """Original 67/68 and 57 crops/logs, isolated SQLite with an explicit as-of clock."""
    root=Path('private/multi-alpha/runs')
    saved={c:[json.loads(s) for s in (root/'20261019T003226Z-cbe9ba29'/c/'capture.jsonl').read_text().splitlines()]
        for c in ('streamer_a','streamer_e')}
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    class Clock(datetime):
        at=None
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=Clock
    with Store(database) as store:
        d=Diagnostics(store)
        for channel,records in saved.items():
            store.add_channel(channel);cid=store.add_character(channel,'Saved review');store.select_character(channel,cid)
            store.start_session(channel,at=datetime.fromisoformat(records[1]['attempted_at']))
            for path in (root/'20261019T001945Z-65cc75a7'/channel).rglob('capture.jsonl'):d.replay(channel,path)
            d.begin(records[0]['run_id'],channel,records[0])
        last=0
        def stage(stop):
            nonlocal last
            stamps=[]
            for channel,records in saved.items():
                for r in records:
                    if r['type']=='attempt' and last<r['index']<=stop:d.append(records[0]['run_id'],r)
                    if r['type']=='attempt' and r['index']<=stop and r.get('received_at'):stamps.append(r['received_at'])
            last=stop;Clock.at=datetime.fromisoformat(max(stamps))
        stage(4)
        with create_server(database,port=port,diagnostic_dashboard=True) as http:
            http.quiet=True;thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True,port=http.server_port,clock='explicit_saved_as_of')),flush=True)
            try:
                for action in ('advance','restart','expire'):
                    command=next(sys.stdin,None)
                    if command is None:break
                    if command.strip()!=action:raise ValueError('Ordered saved replay only')
                    if action=='advance':stage(10)
                    elif action=='restart':
                        configuration=dict(saved['streamer_a'][0],run_id='cross-level-fixture-restart',
                            start_reason='process_start',previous_run_id=None,coordinator_instance='f'*32)
                        d.begin(configuration['run_id'],'streamer_a',configuration)
                    else:Clock.at+=timedelta(hours=2)
                    assert not store.db.execute('select 1 from observations').fetchone()
                    print(json.dumps(dict(stage=action,as_of=Clock.at.isoformat())),flush=True)
                for _ in sys.stdin:raise ValueError('Replay complete')
            finally:http.shutdown();thread.join(2)


def tracked_exp_trial(database,port):
    """Saved Streamer_F discrepancy, causal prefixes and explicit replay time only."""
    root=Path('private/multi-alpha/runs')
    paths=sorted([p for folder in ('20261019T001842Z-5817cb05','20261019T001945Z-65cc75a7','20261019T003226Z-cbe9ba29')
        for p in (root/folder/'streamer_f').rglob('capture.jsonl')],key=lambda p:json.loads(p.read_text().splitlines()[1])['attempted_at'])
    import exp_tracker.api.server as server_module
    import exp_tracker.history.diagnostics as diagnostic_module
    class Clock(datetime):
        at=datetime.fromisoformat('2026-10-19T01:03:54.273738+00:00')
        @classmethod
        def now(cls,tz=None):return cls.at
    server_module.datetime=diagnostic_module.datetime=Clock
    with Store(database) as store:
        store.add_channel('streamer_f');cid=store.add_character('streamer_f','Saved review');store.select_character('streamer_f',cid)
        store.start_session('streamer_f',at=datetime.fromisoformat('2026-10-19T00:18:00+00:00'))
        d=Diagnostics(store);tail=None
        for path in paths:
            records=[json.loads(s) for s in path.read_text().splitlines()];rid=records[0]['run_id']
            if datetime.fromisoformat(records[1]['attempted_at'])>Clock.at:continue
            d.begin(rid,'streamer_f',records[0])
            attempts=[r for r in records if r['type']=='attempt']
            for r in attempts:
                if datetime.fromisoformat(r.get('received_at') or r['attempted_at'])<=Clock.at:d.append(rid,r)
            if all(datetime.fromisoformat(r.get('received_at') or r['attempted_at'])<=Clock.at for r in attempts):
                for r in records:
                    if r['type']=='summary':d.append(rid,r)
            else:tail=(rid,attempts)
        with create_server(database,port=port,diagnostic_dashboard=True) as http:
            http.quiet=True;thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True,port=http.server_port,clock='explicit_saved_as_of')),flush=True)
            try:
                for action in ('advance','expire'):
                    command=next(sys.stdin,None)
                    if command is None:break
                    if command.strip()!=action:raise ValueError('Ordered replay only')
                    if action=='advance':
                        rid,attempts=tail
                        for r in attempts:
                            if 11<=r['index']<=12:d.append(rid,r)
                        Clock.at=datetime.fromisoformat(next(r['received_at'] for r in attempts if r['index']==12))
                    else:Clock.at+=timedelta(hours=2)
                    assert not store.db.execute('select 1 from observations').fetchone()
                    print(json.dumps(dict(stage=action,as_of=Clock.at.isoformat())),flush=True)
                for _ in sys.stdin:raise ValueError('Replay complete')
            finally:http.shutdown();thread.join(2)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--directory',type=Path,required=True)
    cli.add_argument('--port',type=int,required=True)
    cli.add_argument('--replay-log',type=Path,help='Isolated forward-only preview of a completed local-video shadow log')
    cli.add_argument('--usability',action='store_true',help='Saved two-stream trial, explicitly as-of replay clock')
    cli.add_argument('--level-up',action='store_true',help='Saved level-up trial; as-of replay, no source retiming')
    cli.add_argument('--windows',action='store_true',help='Saved fixed-window/60-attempt rotation review')
    cli.add_argument('--rolling',action='store_true',help='Actual new Streamer_A runs and existing character history, as-of replay')
    cli.add_argument('--historical',action='store_true',help='Actual completed 90-attempt two-stream trial, as-of clock')
    cli.add_argument('--resilience',action='store_true',help='Actual unreadable-HUD replay, mocked Helix and coordinator activity')
    cli.add_argument('--numerical-windows',action='store_true',help='Saved wrong-pair veto and selected-window card replay')
    cli.add_argument('--eta-followup',action='store_true',help='Saved short HUD gap, token recovery and dated ETA restoration')
    cli.add_argument('--cross-level',action='store_true',help='Saved 67/68 level reset and preceding run, as-of clock')
    cli.add_argument('--tracked-exp',action='store_true',help='Saved Streamer_F nested-window discrepancy, as-of clock')
    args=cli.parse_args()
    directory=args.directory.resolve()
    if not any(directory.is_relative_to(Path(p).resolve()) for p in ('private','artifacts')):
        raise ValueError('Private test directory required')
    database=directory/'updates.sqlite3'
    if database.exists():raise ValueError('Never overwrite an existing database')
    if args.replay_log:
        directory.mkdir(parents=True,exist_ok=False)
        return log_trial(database,args.port,args.replay_log)
    if args.tracked_exp:
        tracked_exp_trial(database,args.port)
        return
    if args.cross_level:
        cross_level_trial(database,args.port)
        return
    if args.eta_followup:
        eta_followup_trial(database,args.port)
        return
    if args.resilience:
        resilience_trial(database,args.port)
        return
    if args.historical:
        historical_trial(database,args.port)
        return
    if args.rolling:
        rolling_trial(database,args.port)
        return
    if args.numerical_windows:
        numerical_window_trial(database,args.port)
        return
    if args.windows:
        window_trial(database,args.port)
        return
    logs={channel:Path('private/local-alpha/runs')/run/'capture.jsonl' for channel,run in (
        ('streamer_a','streamer_a-20261017T214539Z-620539d6'),('streamer_b','streamer_b-20261017T214659Z-eba94e1c'))}
    saved={c:[json.loads(s) for s in p.read_text().splitlines()] for c,p in logs.items()}
    saved_trial=args.usability or args.level_up
    initial=13 if args.level_up else 7
    if saved_trial:
        root=Path('private/multi-alpha/runs')/('20261018T001050Z-b970792e' if args.level_up else '20261017T232522Z-d1ee1838')
        saved={c:[json.loads(s) for s in (root/c/'capture.jsonl').read_text().splitlines()] for c in logs}
        # As-of inspection only: original timestamps/payloads remain untouched.
        import exp_tracker.api.server as server_module
        import exp_tracker.history.diagnostics as diagnostic_module
        class ReviewClock(datetime):
            at=None
            @classmethod
            def now(cls,tz=None):return cls.at
        def as_of(index):
            ReviewClock.at=max(datetime.fromisoformat(r['received_at']) for records in saved.values()
                for r in records if r['type']=='attempt' and r['index']<=index and r.get('received_at'))
        as_of(initial)
        server_module.datetime=diagnostic_module.datetime=ReviewClock
    now=datetime.now(timezone.utc)
    with Store(database) as store:
        d=Diagnostics(store)
        for channel in (logs if saved_trial else (*logs,'synthetic_window')):
            store.add_channel(channel);cid=store.add_character(channel,'Synthetic window test' if channel=='synthetic_window' else 'Saved review')
            store.select_character(channel,cid);store.start_session(channel)
        for channel,records in saved.items():
            d.begin(records[0]['run_id'],channel,records[0])
            for record in records[1:]:
                if record['type']=='attempt' and record['index']<=(initial if saved_trial else 3 if channel=='streamer_a' else 40):d.append(records[0]['run_id'],record)
        if not saved_trial:d.begin('synthetic-window','synthetic_window',dict(type='configuration',trusted=False,interval=15,source_kind='file'))
        def synthetic(index):
            # Test-generated historical timestamps, not a capture throughput/accuracy claim.
            stamp=(now-timedelta(seconds=5+15*(21-index))).isoformat()
            pct=f'{(6750+index)//100}.{(6750+index)%100:02}'
            return dict(type='attempt',trusted=False,index=index,current=True,attempted_at=stamp,received_at=stamp,frame_sha256=f'{index:064x}',
                source=dict(kind='file',channel=None),status='diagnostic_percentage_only',localization=dict(count=1),
                neural=dict(text=f'[{pct}%]'),visual_level=65,visual_status='available',
                neural_level=dict(status='numeric_candidate',text='65',level=65,score=.99,preprocessing='neutral4'))
        if not saved_trial:
            for i in range(1,20):d.append('synthetic-window',synthetic(i))
        with create_server(database,port=args.port,diagnostic_dashboard=True) as http:
            http.quiet=True
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print(json.dumps(dict(ready=True,port=http.server_port)),flush=True)
            advanced=False;change_index=22;last_saved=initial
            try:
                for command in sys.stdin:
                    action=command.strip()
                    if saved_trial:
                        expected={13:('levelup',14),14:('advance',15),15:('finish',42)} if args.level_up else {7:('advance',10),10:('finish',25)}
                        if last_saved not in expected or action!=expected[last_saved][0]:raise ValueError('Ordered saved replay commands only')
                        lower,upper=last_saved,expected[last_saved][1]
                        for channel,records in saved.items():
                            for record in records[1:]:
                                if record['type']=='attempt' and lower<record['index']<=upper:d.append(records[0]['run_id'],record)
                                if action=='finish' and record['type']=='summary':d.append(records[0]['run_id'],record)
                        as_of(upper);advanced=True;last_saved=upper
                        assert not store.db.execute('SELECT 1 FROM observations').fetchone()
                        print(json.dumps(dict(stage=action,as_of=ReviewClock.at.isoformat())),flush=True)
                        continue
                    if advanced and action in ('decrease','confirm','recover'):
                        expected,pct={22:('decrease','67.50'),23:('confirm','67.55'),24:('recover','67.60')}[change_index]
                        if action!=expected:raise ValueError('Quarantine test commands must be ordered')
                        record=synthetic(change_index);stamp=datetime.now(timezone.utc).isoformat()
                        record.update(attempted_at=stamp,received_at=stamp,neural=dict(text=f'[{pct}%]'))
                        d.append('synthetic-window',record);change_index+=1
                        print(json.dumps(dict(stage=action)),flush=True);continue
                    if command.strip()!='advance' or advanced:raise ValueError('One bounded advance only')
                    for channel,records in saved.items():
                        for record in records[1:]:
                            if record['type']=='attempt' and record['index']>(3 if channel=='streamer_a' else 40):d.append(records[0]['run_id'],record)
                        d.append(records[0]['run_id'],records[-1])
                    for i in (20,21):d.append('synthetic-window',synthetic(i))
                    assert not store.db.execute('SELECT 1 FROM observations').fetchone()
                    advanced=True;print(json.dumps(dict(advanced=True)),flush=True)
            finally:
                http.shutdown();thread.join(timeout=2)


if __name__=='__main__':main()
