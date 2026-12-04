"""Bounded, causal, read-only 24h projection. Never trusted EXP accounting."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from fractions import Fraction
import json
import threading

from ..evidence.diagnostic_evidence import project
from ..evidence.manual import revision, active
from ..evidence.invalidations import revision as invalidation_revision, barriers
from ..evidence.diagnostic_percentage import review
from ..evidence.diagnostic_progress import percentage_point, rational, elapsed_seconds
from .product import reading, fraction, card_rows, WINDOWS, PACE_TREND_SECONDS
from .pace_intervals import collect_observed as collect, endpoint_interval, window_endpoints, usable_endpoint, PUBLIC_POLICY as TRACKED_POLICY

MAX_RUNS=1024
MAX_EVENTS=65536
MAX_BYTES=128*1024*1024


class HistoryLimit(ValueError):
    pass


def select_runs(diagnostic,channel,*,start,now,character=None):
    """The full-replay run sequence: time-range runs plus verified rotation predecessors.

    character: an explicit character of this channel (default: the selected one)."""
    from .diagnostics import rotation_link
    store=diagnostic.store;db=diagnostic.db;streamer=store._channel(channel)
    character=streamer['selected_character_id'] if character is None else character
    from ..storage.retention import checkpoint
    saved=checkpoint(store,character)
    floor=saved.get('through_run',0)
    if getattr(diagnostic,'_retention_prefix',None) is not None:
        ids=diagnostic._retention_prefix
        return [dict(r) for r in db.execute('SELECT rowid,* FROM diagnostic_runs WHERE character_id=? AND rowid>? ORDER BY rowid',
            (character,floor)) if r['run_id'] in ids]
    owner='a.session_id IN (SELECT id FROM sessions WHERE streamer_id=? AND character_id=?)'
    runs=[dict(r) for r in db.execute('SELECT DISTINCT r.rowid,r.* FROM diagnostic_attempts a JOIN diagnostic_runs r ON r.run_id=a.run_id '
        'WHERE '+owner+' AND a.attempted_at>=? AND a.attempted_at<=? ORDER BY r.rowid LIMIT ?',
        (streamer['id'],character,start.isoformat(),now.isoformat(),MAX_RUNS+1))] if character else []
    runs=[r for r in runs if r['rowid']>floor]
    # Resume the prefix even when no retained attempt falls inside the window.
    if saved:
        runs=[dict(r) for r in db.execute('''SELECT rowid,* FROM diagnostic_runs r WHERE character_id=? AND rowid>?
            AND EXISTS(SELECT 1 FROM diagnostic_attempts a WHERE a.run_id=r.run_id AND a.attempted_at<=?)
            ORDER BY rowid LIMIT ?''',(character,floor,now.isoformat(),MAX_RUNS+1))]
    selected={r['run_id']:r for r in runs}
    if len(selected)>MAX_RUNS:raise HistoryLimit('run_limit')
    known=dict(selected)  # Same rows and transaction: a predecessor already read needs no query.
    for current in runs:
        while True:
            config=json.loads(current['configuration_json'])
            previous=None
            if config.get('start_reason')=='scheduled_rotation':
                previous=known.get(config.get('previous_run_id'))
                if previous is None:
                    previous=db.execute('SELECT rowid,* FROM diagnostic_runs WHERE run_id=?',(config.get('previous_run_id'),)).fetchone()
            if not rotation_link(previous,current) or previous['run_id'] in selected:break
            if previous['rowid']<=floor:break
            selected[previous['run_id']]=dict(previous);current=selected[previous['run_id']]
            if len(selected)>MAX_RUNS:raise HistoryLimit('run_limit')
    return sorted(selected.values(),key=lambda r:r['rowid'])


def run_rows(diagnostic,channel,run,*,now,receipt):
    """Bounded source read of one run using the existing sanitized decoder."""
    receipt['run_count']+=1
    lengths=diagnostic.db.execute('SELECT COUNT(*),COALESCE(SUM(LENGTH(CAST(payload_json AS BLOB))),0),MAX(id) FROM diagnostic_attempts WHERE run_id=?',(run['run_id'],)).fetchone()
    receipt['context_attempts']+=lengths[0];receipt['source_bytes']+=lengths[1]
    if lengths[0]>60 or receipt['context_attempts']>MAX_EVENTS or receipt['source_bytes']>MAX_BYTES:
        raise HistoryLimit('attempt_or_byte_limit')
    rows=diagnostic._snapshot(channel,now=now,session_id=run['session_id'],run_id=run['run_id'],limit=60,_rows_only=True)
    return (run['run_id'],run['configuration_json'],run['summary_json'],lengths[0],lengths[2],lengths[1]),[
        r for r in rows if datetime.fromisoformat(r.get('received_at') or r['attempted_at'])<=now]


RECEIPT=('run_count','context_attempts','source_bytes')


def folded(diagnostic,saved,runs,floor):
    """How many leading checkpointed runs a retention fold has since absorbed, or None if it cannot resume.

    Retention folds a run prefix by replaying it with these same steps (``_retention_prefix``), so the
    frozen state equals this checkpoint's state after those runs. The checkpoint still holds when the
    runs it covered up to the new floor are its leading ones and the rest begin the current sequence;
    a fold that reached past the checkpoint's last run cannot be told apart, so it replays in full."""
    current={r['run_id'] for r in runs}
    skip=next((i for i,f in enumerate(saved['runs']) if f[0] in current),len(saved['runs']))
    if not skip:return 0
    if skip==len(saved['runs']):return None
    ids=[f[0] for f in saved['runs'][:skip]]
    above=diagnostic.db.execute('SELECT 1 FROM diagnostic_runs WHERE rowid>? AND run_id IN ('+','.join('?'*len(ids))+') LIMIT 1',
        (floor,*ids)).fetchone()
    return None if above else skip


def replay(diagnostic,channel,*,start,now,receipt,state,step,checkpoints=None,key=None,keep=lambda state:state,character=None):
    """Full causal replay, resumed after the longest unchanged checkpointed run prefix.

    Attempts are INSERT-only and contiguous within an unfinished run, and a summary
    is written once, which closes the run. A checkpoint therefore stays exact while
    the clock has not regressed, the current full-replay run sequence begins with
    the covered runs, and each covered run keeps its configuration, summary, attempt
    count and last attempt ID. Anything else is a full replay from the first run.
    A retention fold moves the floor; a checkpoint from the previous floor resumes (see folded()).
    ``step`` mutates ``state`` for one run batch and returns its percentage reviews.
    """
    runs=select_runs(diagnostic,channel,start=start,now=now,character=character)
    from ..storage.retention import checkpoint
    frozen=checkpoint(diagnostic.store,diagnostic.store._channel(channel)['selected_character_id'] if character is None else character)
    mode=key[0] if key else None
    if mode in frozen:
        state.clear();state.update(thaw(frozen[mode]))
    if frozen:key=(*key,frozen['through_run'])
    with LOCK:
        saved=checkpoints.get(key) if checkpoints is not None else None;source=key
        if saved is None and checkpoints is not None and mode in frozen:
            older=[k for k in checkpoints if k[:-1]==key[:-1] and k[-1]<key[-1]]
            if older:source=max(older,key=lambda k:k[-1]);saved=checkpoints[source]
    skip=folded(diagnostic,saved,runs,frozen['through_run']) if saved and frozen else 0
    covered=0;resumed=False  # A partial checkpoint may cover no complete run.
    # Rows before the saved start were dropped: an earlier start (the card window reaching back further) replays.
    if saved and skip is not None and now>=saved['now'] and start>=saved.get('start',start) and len(saved['runs'])-skip<=len(runs) and all(
            (r['run_id'],r['configuration_json'],r['summary_json'])==f[:3] for r,f in zip(runs,saved['runs'][skip:])):
        kept=saved['runs'][skip:];ids=[f[0] for f in kept]
        counts={row[0]:(row[1],row[2]) for row in diagnostic.db.execute('SELECT run_id,COUNT(*),MAX(id) FROM diagnostic_attempts WHERE run_id IN ('
            +','.join('?'*len(ids))+') GROUP BY run_id',ids)} if ids else {}
        if all(counts.get(f[0],(0,None))==f[3:5] for f in kept) and partial_holds(diagnostic,saved.get('partial'),runs,len(ids),now):
            # In place: a later HistoryLimit leaves the caller with the progress made so far.
            state.clear();state.update(thaw(saved['state']));receipt.update({k:saved['receipt'][k] for k in RECEIPT});covered=len(ids);resumed=True
            if skip:
                # The folded runs now count toward the frozen state, as in a full replay from the new floor.
                for f in saved['runs'][:skip]:receipt['run_count']-=1;receipt['context_attempts']-=f[3];receipt['source_bytes']-=f[5]
                for name in ('retained_etas','retained_paces'):  # Written only by retention's fold (recent_snapshot's step).
                    if name in frozen[mode]:state[name]=thaw(frozen[mode])[name]
                    else:state.pop(name,None)
                with LOCK:
                    checkpoints.pop(source,None)
                    checkpoints[key]=dict(saved,runs=list(kept),receipt={k:receipt[k] for k in RECEIPT},state=thaw(state))
    if not resumed and checkpoints is not None:
        with LOCK:checkpoints.pop(key,None);checkpoints.pop(source,None)
    fingerprints=list(saved['runs'][skip:skip+covered]) if resumed else []
    # The open run's settled prefix (see save_partial), already checked by partial_holds().
    partial=saved.get('partial') if resumed else None
    for i,run in enumerate(runs[covered:],covered):
        if partial is not None and i==covered:
            # Its share of the receipt is replaced by run_rows' count of the whole run, as in a full replay.
            receipt['run_count']-=1;receipt['context_attempts']-=partial['counts'][0];receipt['source_bytes']-=partial['counts'][1]
        fingerprint,rows=run_rows(diagnostic,channel,run,now=now,receipt=receipt)
        done=len(partial['events']) if partial is not None and i==covered else 0
        split=SPLITS.get(key) if checkpoints is not None and i==len(runs)-1 else None
        decisions=[]
        if split and split['run']==run['run_id'] and done+PARTIAL_STEP<=split['rows']<=len(rows) and (
                [r['event_id'] for r in rows[:split['rows']]]==split['events']):
            # A prefix ending on a decision without a deadline: review() relabels nothing there, so
            # stepping it alone and then the rest equals one step over the whole run.
            decisions+=step(state,run,rows[done:split['rows']]);done=split['rows']
            save_partial(checkpoints,key,now,start,fingerprints,receipt,state,keep,run,rows[:done],fingerprint)
        decisions+=step(state,run,rows[done:])
        # Only a complete, closed (or superseded) run whose last quarantine deadline has
        # passed is final: review() re-labels an unexpired final row from the clock.
        settled=(len(rows)==fingerprint[3] and (i<len(runs)-1 or run['summary_json'] is not None)
            and (not decisions or not decisions[-1]['verification_deadline']
                or now>datetime.fromisoformat(decisions[-1]['verification_deadline'])))
        if checkpoints is not None and len(fingerprints)==i and settled:
            fingerprints.append(fingerprint)
            value=dict(now=now,start=start,runs=list(fingerprints),receipt={k:receipt[k] for k in RECEIPT},state=thaw(keep(state)))
            with LOCK:
                if key not in checkpoints and len(checkpoints)>=MAX_CHECKPOINTS:checkpoints.pop(next(iter(checkpoints)))
                checkpoints[key]=value
        elif checkpoints is not None and len(fingerprints)==i and i==len(runs)-1:
            remember_split(key,run,rows,decisions,done)
    if getattr(diagnostic,'_retention_prefix',None) is not None:
        diagnostic._retention_states[mode]=thaw(state)
    return state


PARTIAL_STEP=12  # A partial checkpoint copies the replay state: saved only once the settled prefix grew this much.
SPLITS={}  # Checkpoint key -> the open run's settled prefix seen by the previous replay (bounded with checkpoints).


def remember_split(key,run,rows,decisions,done):
    """The longest prefix of the open run ending on a decision without a verification deadline.

    review() relabels only a batch's final decision, and only when its deadline has passed, so a prefix
    ending on a decision with no deadline can be stepped as its own batch without changing anything.
    """
    end=next((j+1 for j in range(len(decisions)-1,-1,-1) if not decisions[j]['verification_deadline']),0)+done
    with LOCK:
        if end>done:
            if key not in SPLITS and len(SPLITS)>=MAX_CHECKPOINTS:SPLITS.pop(next(iter(SPLITS)))
            SPLITS[key]=dict(run=run['run_id'],rows=end,events=[r['event_id'] for r in rows[:end]])
        else:SPLITS.pop(key,None)


def save_partial(checkpoints,key,now,start,fingerprints,receipt,state,keep,run,prefix,fingerprint):
    """Checkpoint the settled prefix of the open run, after its complete runs."""
    value=dict(now=now,start=start,runs=list(fingerprints),receipt={k:receipt[k] for k in RECEIPT},state=thaw(keep(state)),
        partial=dict(run=[run['run_id'],run['configuration_json'],run['summary_json']],events=[r['event_id'] for r in prefix],
            counts=[fingerprint[3],fingerprint[5]]))
    with LOCK:
        if key not in checkpoints and len(checkpoints)>=MAX_CHECKPOINTS:checkpoints.pop(next(iter(checkpoints)))
        checkpoints[key]=value


def partial_holds(diagnostic,partial,runs,covered,now):
    """No saved prefix, or one that still begins runs[covered] with the same attempts (as run_rows reads them)."""
    if not partial:return True
    if covered>=len(runs):return False
    run=runs[covered];run_id,configuration,summary=partial['run']
    if run['run_id']!=run_id or run['configuration_json']!=configuration:return False
    # A summary written since may mark the run interrupted, which every row of it carries: then replay.
    if run['summary_json']!=summary and (summary is not None or json.loads(run['summary_json']).get('interrupted')):return False
    events=[f"{run_id}:{index}" for index,when in diagnostic.db.execute(
        'SELECT attempt_index,COALESCE(received_at,attempted_at) FROM diagnostic_attempts WHERE run_id=? ORDER BY id',(run_id,))
        if datetime.fromisoformat(when)<=now]
    return events[:len(partial['events'])]==list(partial['events'])


MAX_CHECKPOINTS=256  # Two per channel, three without current pace (historical ETA): room for 80+ channels plus on-demand views.
MAX_ETA_CACHE=256
LOCK=threading.Lock()  # Directory and character threads share one checkpoint store.


def thaw(state):
    """Independent mutable copy; immutable interval/row records are shared, not copied."""
    memo={id(v):v for name in ('gains','rows','decisions') for v in state.get(name,())}
    return deepcopy(state,memo)


def stamp(row):
    return datetime.fromisoformat(row.get('received_at') or row['attempted_at'])


def judge(state,run,rows,*,now,clock):
    """Both replays' judging of one run batch: barriers, a fresh context unless the run continues the
    previous one, capture order, level projection and percentage review. Returns the rows and reviews.

    clock: the state's latest-capture key; tracked checkpoints (also saved by retention) keep a datetime there,
    recent ones ISO text."""
    from .diagnostics import rotation_link
    barriers(rows,state['barrier_state'])
    if (state['previous_run'] or {}).get('run_id')!=run['run_id'] and not rotation_link(state['previous_run'],run):
        state['level_state']={};state['percentage_state']={}
    for row in rows:
        if row.get('reading_invalidated'):continue
        when=row.get('received_at') or row['attempted_at'];last=state[clock]
        if clock=='last_time':when=datetime.fromisoformat(when)
        row['timestamp_ordered']=last is None or when>last
        state[clock]=max(last,when) if last else when
    rows=project(rows,state=state['level_state'])
    return rows,review(rows,[percentage_point(r) for r in rows],now=now,state=state['percentage_state'])


def window_rows(rows,start):
    """Checkpointed rows: from the last usable endpoint before start, which a later
    window's boundary-crossing pair begins at, exactly as in a full replay."""
    before=[datetime.fromisoformat(r['timestamp']) for r in rows if usable_endpoint(r) and datetime.fromisoformat(r['timestamp'])<start]
    cutoff=max(before,default=start)
    return [r for r in rows if datetime.fromisoformat(r['timestamp'])>=cutoff]


def tracked_checkpoint(state,start):
    rows=window_rows(state['rows'],start)
    counts=dict(state['exclusion_counts'])
    points=[r for r in state['rows'] if usable_endpoint(r)]
    cutoff=datetime.fromisoformat(rows[0]['timestamp']) if rows else start
    # Preserve cumulative diagnostics for pairs that the checkpoint drops.
    for before,after in zip(points,points[1:]):
        if datetime.fromisoformat(before['timestamp'])>=cutoff:break
        if before['timestamp']==after['timestamp']:continue
        _,reason=endpoint_interval(before,after)
        if reason:counts[reason]=counts.get(reason,0)+1
    return dict(state,rows=rows,exclusion_counts=counts)


def reset_cut(store,character):
    """When a recreated character's new run began (its last opted-in reset), or None: readings before it belong
    to the old run, so the cards, the bars and Pace start there. Applied after replay; caches never hold it."""
    resets=store.character_resets(character) if character else []
    return datetime.fromisoformat(resets[-1]['received_at']) if resets else None


def recent_snapshot(diagnostic,channel,*,now,_historical=False,eta_cache=None,checkpoints=None,character=None):
    """Two hours plus causal warmup for boundary-crossing 60m intervals.

    While the session captured within the two hours, the same replay judges the card's window (card_rows:
    the session's latest card_rows() captures, however old), so it may begin earlier; observations still
    cover only the two hours.
    character: an unselected character, read from its latest (historical) session."""
    base=diagnostic._snapshot(channel,now=now,limit=1,character=character)
    receipt=dict(context_attempts=0,source_bytes=0,run_count=0)
    start=shown=now-timedelta(minutes=125);session=(base['session'] or {}).get('id')
    owner='session_id=?'
    card=int(card_rows(base['interval_seconds'])) if session and not _historical else None
    if card:
        first,last=diagnostic.db.execute('SELECT MIN(MIN(attempted_at,COALESCE(received_at,attempted_at))),MAX(COALESCE(received_at,attempted_at)) '
            'FROM (SELECT attempted_at,received_at FROM diagnostic_attempts WHERE session_id=? ORDER BY id DESC LIMIT ?)',(session,card)).fetchone()
        # Idle for the whole two hours: its card is rebuilt rarely, so it judges its own window instead of
        # keeping that window's rows in a checkpoint.
        if last and datetime.fromisoformat(last)>=shown:start=min(start,datetime.fromisoformat(first))
        else:card=None
    if _historical:
        earliest=diagnostic.db.execute('''SELECT MIN(a.attempted_at) FROM diagnostic_attempts a
            JOIN diagnostic_runs r ON r.run_id=a.run_id WHERE r.character_id=?''',
            ((base['selected_character'] or {}).get('id'),)).fetchone()[0]
        if earliest:start=datetime.fromisoformat(earliest)
        if getattr(diagnostic,'_retention_prefix',None) is not None:
            start=datetime.min.replace(tzinfo=timezone.utc)
        shown=start
    cut=None if _historical else reset_cut(diagnostic.store,(base['selected_character'] or {}).get('id'))
    if cut:shown=max(shown,cut)
    def step(state,run,batch):
        # select_runs already limits every independently bounded session to the selected character.
        batch,reviewed=judge(state,run,batch,now=now,clock='previous_time')
        if _historical:
            from .product import observed_display
            for row,decision in zip(batch,reviewed):row['percentage_review']=decision
            display=observed_display(dict(observations=batch),now=now)
            saved=state.setdefault('historical_display',{})
            for key,value in display.items():
                if value and (not saved.get(key) or value['timestamp']>saved[key]['timestamp']):saved[key]=value
        # Retained rows passed an earlier, never later, cutoff; reapply this request's.
        kept=[(r,d) for r,d in zip(state['rows'],state['decisions']) if stamp(r)>=start]
        rows=state['rows']=[r for r,_ in kept];decisions=state['decisions']=[d for _,d in kept]
        for row,decision in zip(batch,reviewed):
            if stamp(row)<start:continue
            row['percentage_review']=decision;rows.append(row);decisions.append(decision)
        if getattr(diagnostic,'_retention_prefix',None) is not None and batch:
            from .product import recent_windows, level_evidence, DISPLAY_LEVEL_STATUSES
            evidence=dict(observations=rows,percentage_progress=dict(percentage_reviews=decisions,reason='retained_history'))
            saved=state.setdefault('retained_etas',{})
            for m,w in recent_windows(evidence,None,now=now).items():
                if w['eta']:saved[m]=w['eta']
                pace=w.get('pace') or w.get('last_observed_pace')
                if pace:state.setdefault('retained_paces',{})[m]=pace
            display=getattr(diagnostic,'_retention_display_rows',[])+batch
            keep=[]
            for eligible in (
                    lambda r:reading(r) is not None,
                    lambda r:reading(r) is not None and reading(r)['exp'] is not None,
                    lambda r:level_evidence(r)['status'] in DISPLAY_LEVEL_STATUSES and r.get('fresh_at_capture')):
                found=next((r for r in reversed(display) if eligible(r)),None)
                if found is not None and found not in keep:keep.append(found)
            if display[-1] not in keep:keep.append(display[-1])
            diagnostic._retention_display_rows=sorted(keep,key=stamp)
            cutoff=stamp(batch[-1])-timedelta(minutes=65)
            kept=[(r,d) for r,d in zip(rows,decisions) if stamp(r)>=cutoff]
            state['rows']=[r for r,_ in kept];state['decisions']=[d for _,d in kept]
        if _historical and len(rows)>4096:
            # A lone new endpoint cannot evict the last supported rate.
            evidence=dict(observations=rows,percentage_progress=dict(percentage_reviews=decisions))
            intervals=collect(evidence,now=now,read=reading,max_interval_seconds=PACE_TREND_SECONDS)['intervals']
            if intervals:
                cutoff=datetime.fromisoformat(intervals[-1]['after']['timestamp'])-timedelta(minutes=65)
                keep=next((i for i,r in enumerate(rows) if stamp(r)>=cutoff),len(rows))
                state['rows']=rows[keep:];state['decisions']=decisions[keep:]
        if _historical and (state.get('history_limited') or len(state['rows'])>4096):
            # Keep validating the stream and its compact display even when ETA/chart rows exceed the limit.
            state.update(rows=[],decisions=[],history_limited=True)
        elif len(state['rows'])>4096:raise HistoryLimit('recent_attempt_limit')
        state['previous_run']=run
        return reviewed
    state=dict(level_state={},percentage_state={},barrier_state={},previous_run=None,previous_time=None,rows=[],decisions=[])
    # Historical restoration resumes too: replaying a whole offline history on every failed capture fell minutes behind.
    try:
        state=replay(diagnostic,channel,start=start,now=now,receipt=receipt,state=state,step=step,
            checkpoints=checkpoints,key=('recent',channel,base['selected_character'] and base['selected_character']['id'],session,
                revision(base['manual_corrections']),base['invalidation_revision'],*(('historical',start.isoformat()) if _historical else ())),character=character)
    except HistoryLimit:
        return dict(base,observations=[],recent_history_status='history_limit',recent_history_receipt=receipt)
    kept=[(r,d) for r,d in zip(state['rows'],state['decisions']) if stamp(r)>=shown]
    rows=[r for r,_ in kept];decisions=[d for _,d in kept]
    data=dict(percentage_reviews=decisions,reason=decisions[-1]['reason'] if decisions else 'no_observations')
    result=dict(base,observations=rows,percentage_progress=data,
        recent_history_status='history_limit' if state.get('history_limited') else 'ready',recent_history_receipt=receipt)
    if card:result['card_rows']=[r for r in state['rows'] if r['session_id']==session][-card:]
    if _historical:result['historical_display']=state.get('historical_display',{})
    from ..storage.retention import checkpoint
    frozen=checkpoint(diagnostic.store,(base['selected_character'] or {}).get('id'))
    result['historical_etas']=dict(frozen.get('etas',{}),**state.get('retained_etas',{}))
    result['historical_paces']=dict(frozen.get('paces',{}),**state.get('retained_paces',{}))
    if not _historical:
        # Module-level collect/PACE_TREND_SECONDS: re-importing them here made step()'s copies unbound.
        from .product import recent_windows
        collected=collect(result,now=now,read=reading,max_interval_seconds=PACE_TREND_SECONDS)
        result['_collected']=(now,collected)  # player() collects exactly this again (same rows and clock) and takes it instead.
        if not collected['intervals']:
            # Cold-server restoration is bounded like other history queries.
            # Cache only compact static estimates, invalidated by any new event.
            attempt_revision=diagnostic.db.execute('SELECT MAX(id) FROM diagnostic_attempts WHERE '+owner+' AND attempted_at<=?',
                ((base['session'] or {}).get('id'),now.isoformat())).fetchone()[0]
            key=(channel,(base['session'] or {}).get('id'),attempt_revision,base['run_id'],base['run_status'],revision(base['manual_corrections']),base['invalidation_revision'])
            name=channel if character is None else (channel,character)
            cached=eta_cache.get(name) if eta_cache is not None else None
            if cached is None or cached[0]!=key:
                historical=recent_snapshot(diagnostic,channel,now=now,_historical=True,checkpoints=checkpoints,character=character)
                old=recent_windows(historical,None,now=now)
                saved={m:w['eta'] for m,w in old.items()}
                cached=(key,saved,historical['recent_history_status'],historical['recent_history_receipt'],historical.get('historical_display',{}))
                if eta_cache is not None:
                    # Bounded ETA acceleration cache, independent of roster membership.
                    if name not in eta_cache and len(eta_cache)>=MAX_ETA_CACHE:eta_cache.pop(next(iter(eta_cache)))
                    eta_cache[name]=cached
            result.update(historical_etas=cached[1],eta_history_status=cached[2],eta_history_receipt=cached[3],historical_display=cached[4])
    return result


def aggregate(diagnostic,channel,*,now,checkpoints=None,character=None):
    """character: an explicit character of this channel (default: the selected one)."""
    if now.utcoffset() is None:raise ValueError('Aware history clock required')
    now=now.astimezone(timezone.utc);start=now-timedelta(hours=24)
    store=diagnostic.store;streamer=store._channel(channel)
    inactive=character is not None and character!=streamer['selected_character_id']
    character=streamer['selected_character_id'] if character is None else character
    manual_events=store.manual_history(channel,character_id=character,as_of=now) if character else []
    manual_revision=(revision(manual_events),invalidation_revision(store,channel))
    bins=[dict(start=(start+timedelta(minutes=30*i)).isoformat(),end=(start+timedelta(minutes=30*(i+1))).isoformat(),
               amount=None,chart_amount=None,coverage=Fraction(0),intervals=0,gap=False) for i in range(48)]
    result=dict(policy=TRACKED_POLICY,channel=channel,character_id=character,as_of=now.isoformat(),
        start=start.isoformat(),end=now.isoformat(),seconds=1800,range_seconds=86400,trusted=False,
        identity_verified=False,status='ready',tracked_exp=None,intervals=0,coverage_seconds=rational(Fraction(0)),
        unknown_seconds=rational(Fraction(86400)),context_attempts=0,source_bytes=0,run_count=0,
        boundary_intervals_excluded=0,basis_counts={},requirement_versions=[],buckets=[],windows={},current_level_windows={},
        chart_intervals=[],scope='selected_character_public_observation_endpoints',exclusion_counts={})
    limited=False
    def step(state,run,rows):
        rows,decisions=judge(state,run,rows,now=now,clock='last_time')
        for row,decision in zip(rows,decisions):
            row['percentage_review']=decision
            level_reading=row.get('experimental_level') or {}
            if (level_reading.get('value') is not None and row.get('timestamp_ordered') is not False
                    and row.get('fresh_at_capture') and row.get('capture_acquired') and row.get('hud_count')==1):
                state['level']=level_reading['value'];state['level_epoch']=row.get('manual_epoch')
                state['level_baseline_id']=row.get('manual_baseline_id',row.get('manual_epoch'))
                state['level_at']=row.get('received_at') or row['attempted_at']
        collected=collect(dict(observations=rows,percentage_progress=dict(percentage_reviews=decisions)),
            now=now,read=reading,max_interval_seconds=PACE_TREND_SECONDS,state=state['interval_state'])
        if getattr(diagnostic,'_retention_prefix',None) is not None:
            from .daily_snapshots import diagnostics as archive_daily
            archive_daily(diagnostic.store,rows,collected['recoveries'])
        counts=state['exclusion_counts']
        for excluded in collected['excluded']:
            reason=excluded['reason'] or 'unavailable'
            counts[reason]=counts.get(reason,0)+1
        state['rows'].extend(collected['points'])
        state['last_row']=rows[-1] if rows else state['last_row']
        state['previous_run']=run
        return decisions
    state=dict(level_state={},percentage_state={},barrier_state={},interval_state={},last_time=None,previous_run=None,level=None,level_epoch=None,
        level_baseline_id=None,level_at=None,
        rows=[],last_row=None,exclusion_counts={})
    try:
        state=replay(diagnostic,channel,start=start-timedelta(hours=24,minutes=5),now=now,receipt=result,state=state,step=step,
            checkpoints=checkpoints,key=('tracked',channel,character,manual_revision),
            keep=lambda s:tracked_checkpoint(s,start),character=character)
    except HistoryLimit:
        limited=True
    if cut:=reset_cut(store,character):  # A copy: the replayed state may be a cached checkpoint.
        state=dict(state,rows=[r for r in state['rows'] if datetime.fromisoformat(r['timestamp'])>=cut])
    result['exclusion_counts']=dict(state['exclusion_counts']);level=state['level']
    transition=(((state['last_row'] or {}).get('experimental_level') or {}).get('level_context') or {}).get('transition') or {}
    session=diagnostic.character_session(channel,character) if inactive else store._open_session(streamer['id'])
    manual=next((e for e in reversed(active(manual_events)) if e['kind']=='baseline' and e['session_id']==(session['id'] if session else None)),None)
    if manual and manual['action']=='set' and manual['level'] is not None:
        if state['level_baseline_id']!=manual['id']:level=manual['level']
        if (state['last_row'] or {}).get('manual_baseline_id')!=manual['id']:transition={}
    point=next((e for e in reversed(active(manual_events)) if e['kind']=='point' and e['session_id']==(session['id'] if session else None)),None)
    if point and (not state['level_at'] or datetime.fromisoformat(point['effective_at'])>=datetime.fromisoformat(state['level_at'])) and (
            manual is None or point['effective_at']>=manual['effective_at']):
        level=point['level'];transition={}
    if transition.get('phase')=='possible' and not transition.get('evidence_exhausted'):level=transition['to_level']
    gains=[];coverage_us=0;versions=set();amounts=[None]*48;charted=[None]*48;covered=[0]*48
    from .pace_intervals import window_memo, remembered_interval
    memo=window_memo(('pairs',channel,character),now,sequence='tracked')  # Intervals shared with this rebuild's card.
    points=sorted((r for r in state['rows'] if usable_endpoint(r)),key=lambda r:datetime.fromisoformat(r['timestamp']))
    for before,after in zip(points,points[1:]):
        if before['timestamp']==after['timestamp']:continue
        gain,reason=remembered_interval(memo,before,after)
        if gain is None:
            result['exclusion_counts'][reason]=result['exclusion_counts'].get(reason,0)+1
            continue
        a,b=datetime.fromisoformat(gain['start']),datetime.fromisoformat(gain['end'])
        if gain['value']['numerator']<0:continue
        if start<=b<=now and timedelta(0)<b-a<=timedelta(hours=24):
            gains.append(gain)
            # Whole EXP and whole microseconds, exact; converted to Fractions once below.
            value=gain['value'];amount=value['numerator'] if value['denominator']==1 else fraction(value)
            delta=b-a;duration=(delta.days*86400+delta.seconds)*1000000+delta.microseconds
            coverage_us+=duration;result['intervals']+=1
            basis=gain['basis'];result['basis_counts'][basis]=result['basis_counts'].get(basis,0)+1
            versions.add(gain['requirement']['version'])
            # Recognized at the later endpoint; no invented distribution through gaps.
            i=min(47,(b-start)//timedelta(minutes=30));bucket=bins[i]
            amounts[i]=(amounts[i] or 0)+amount
            # Chart bars cannot place gains across long unobserved gaps; totals still retain them.
            if b-a<=timedelta(minutes=60):charted[i]=(charted[i] or 0)+amount
            covered[i]=min(1800000000,covered[i]+duration)
            bucket['intervals']+=1;bucket['gap']=True
    coverage=Fraction(coverage_us,1000000)
    for bucket,amount,chart,cover in zip(bins,amounts,charted,covered):
        if amount is not None:bucket['amount']=Fraction(amount)
        if chart is not None:bucket['chart_amount']=Fraction(chart)
        bucket['coverage']=Fraction(cover,1000000)
    if limited:
        # Incomplete causal replay must not masquerade as a complete query or zero.
        result.update(status='history_limit',tracked_exp=None,basis_counts={});versions.clear()
        bins=[dict(b,amount=None,chart_amount=None,coverage=Fraction(0),intervals=0) for b in bins]
        coverage=Fraction(0);result['intervals']=0
    if not limited:
        result['current_level']=level
        from .product import recent_windows
        last=state['last_row'];head=dict(observations=[last] if last else [],
            run_id=last['run_id'] if last else None,percentage_progress=dict(reason='public_endpoint_window'))
        collected=dict(points=state['rows'],latest=state['rows'][-1] if state['rows'] else None,
            excluded=[],recoveries=[])
        result['windows']=recent_windows(head,dict(value=level),now=now,collected=collected,memo=memo)
        daily=result['windows']['1440']['gain']
        result['tracked_exp']=dict(daily) if daily is not None else None
        result['current_level_windows']=recent_windows(head,dict(value=level),now=now,current_level_only=True,collected=collected,memo=memo)
        for metrics in (result['windows'],result['current_level_windows']):
            for key,metric in list(metrics.items()):
                pace=metric.get('pace')
                metrics[key]={k:metric[k] for k in ('available','gain','observed','reason') if k in metric}
                metrics[key].update(window_start=metric['start'],window_end=metric['end'],policy=TRACKED_POLICY,
                    rate=pace['estimates']['exp_per_hour']['value'] if pace else None,
                    level=pace['level'] if pace else None,levels=pace['levels'] if pace else [],trusted=False)
        # Copied: retained interval records must never be reachable from a response.
        result['chart_intervals']=deepcopy([{k:g[k] for k in ('start','end','level','value','basis','kind','policy','evidence_types')}
            for g in gains if now-timedelta(minutes=60)<=datetime.fromisoformat(g['end'])<=now
            and datetime.fromisoformat(g['end'])-datetime.fromisoformat(g['start'])<=timedelta(minutes=60)])
        _,current,_=window_endpoints(state['rows'],start=now-timedelta(minutes=60),end=now,level=level,memo=memo)
        # Copied: remembered intervals are shared with later rebuilds and must never be reachable from a response.
        result['current_level_chart_intervals']=deepcopy([{k:g[k] for k in ('start','end','level','value','basis','kind','policy','evidence_types')}
            for g in current['intervals']]) if current else []
        result['chart_status']='ready' if max(len(result['chart_intervals']),len(result['current_level_chart_intervals']))<=4096 else 'history_limit'
        if result['chart_status']=='history_limit':result['chart_intervals']=[];result['current_level_chart_intervals']=[]
    result.update(coverage_seconds=rational(coverage),unknown_seconds=rational(max(Fraction(0),Fraction(86400)-coverage)),requirement_versions=sorted(versions),
        buckets=[dict(start=b['start'],end=b['end'],value=rational(b['amount']) if b['amount'] is not None else None,
            chart_value=rational(b['chart_amount']) if b['chart_amount'] is not None else None,
            covered=rational(b['coverage']),intervals=b['intervals'],
            state='missing' if b['amount'] is None else 'covered' if b['coverage']==1800 and not b['gap'] else 'partial') for b in bins])
    return result
