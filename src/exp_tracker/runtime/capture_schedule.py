"""Capture deadlines and worker dispatch; completion callbacks stay on the writer thread.

No OCR, database ownership or run-file lifecycle belongs here. Lanes retain their
cadence and missing-HUD state across run rotation; roster replacement resets them.
"""
from datetime import datetime, timedelta, timezone
import math
import queue
import sqlite3
import threading
import time

from ..storage.store import utc

MISSING_HUD_GRACE_SECONDS = 120
MISSING_HUD_RECHECK_SECONDS = 60
MISSING_HUD_FULL_CHECK_SECONDS = 120  # Bounds a returning HUD missed by label probes to ~2 minutes.


def widest_gap(now, interval, others):
    # Fold every other lane's slots over the longest interval onto the new lane's period,
    # so each of its future slots, not only the first, avoids them.
    horizon=now+max(interval,*(other['effective_interval'] for other in others))
    points=[]
    for other in others:
        step=other['effective_interval'];due=other['due']
        due+=max(0,math.ceil((now-due)/step))*step  # Next slot on that lane's own grid.
        # That next slot always counts, even exactly on (or rounded past) the horizon.
        points.append((due-now)%interval);due+=step
        while due<horizon:points.append((due-now)%interval);due+=step
    points.sort()
    gaps=[(b-a,(a+b)/2%interval) for a,b in zip(points,points[1:]+[points[0]+interval])]
    return now+max(gaps,key=lambda gap:(gap[0],-gap[1]))[1]  # Widest; the soonest among equals.

def update_hud_backoff(lane, record, attempt_start):
    previous_interval=lane['effective_interval']
    missing=(record.get('status')=='unavailable' and record.get('reasons')==['missing_hud']
             and (record.get('localization') or {}).get('count')==0 and bool(record.get('received_at')))
    if missing:
        if lane['hud_missing_since'] is None:lane['hud_missing_since']=attempt_start
        lane['hud_missing_count']+=1
    else:
        lane.update(hud_missing_since=None,hud_missing_count=0)
    missing_seconds=attempt_start-lane['hud_missing_since'] if missing else 0
    slow=lane['hud_missing_count']>=3 and missing_seconds>=MISSING_HUD_GRACE_SECONDS
    lane['effective_interval']=max(lane['args'].interval,MISSING_HUD_RECHECK_SECONDS) if slow else lane['args'].interval
    # In backoff, skip full-page OCR of label-less frames except once per MISSING_HUD_FULL_CHECK_SECONDS.
    pages=(record.get('hud_layout') or {}).get('pages') or []
    if not slow or not any(page.get('reason')=='no_labels_skipped' for page in pages):
        lane['full_check_at']=attempt_start
    if 'options' in lane:
        lane['options']['selective_only']=(slow and attempt_start+lane['effective_interval']-lane['full_check_at']
            <MISSING_HUD_FULL_CHECK_SECONDS)  # Judged at the next attempt's start.
    if missing or previous_interval!=lane['effective_interval']:
        record['hud_backoff']=dict(active=lane['effective_interval']>lane['args'].interval,
            missing_seconds=missing_seconds,next_interval_seconds=lane['effective_interval'])
    if previous_interval!=lane['effective_interval']:
        reason='Classic HUD still missing; checking' if slow else 'Resuming normal checks'
        print(f"{lane['channel']}: {reason} every {lane['effective_interval']:g}s",flush=True)


def schedule(lanes, perform, emit, *, clock=time.monotonic, sleep=time.sleep,
             continuous=False, max_attempts=None, stop_after_seconds=None, rotate=None,
             activity=None, active_runs=None, simulated=False, maintain=None, workers=1, reconcile=None, stagger=False, gate=None):
    """No queue: one due-time per lane, rotating ties, elapsed slots skipped.

    workers>1 runs that many lanes' attempts at once, never two for one lane. Rotation,
    emit (logs and the single SQLite writer), status and maintain (retention) stay on this thread.
    stagger=True only moves first due times: a batch started with no other active lane puts
    lane i at i/len(batch) of ITS OWN interval; a lane added beside active lanes (roster add,
    resume or change) takes the middle of the widest gap in their upcoming due times, so
    their cadence is untouched and new work does not cluster.
    gate(lane) True holds a lane (e.g. live outside MapleStory); it resumes on time, without counting held slots as skipped.
    """
    started, wall = clock(), datetime.now(timezone.utc)
    totals={}
    total_fields=('attempts','frames','commits','skipped','capture_failures','ocr_failures','last_started',
                  'elapsed_total','elapsed_count','duration_total','max_delay')
    def complete(lane):
        limit=max_attempts if continuous else lane['args'].count
        return lane['stopped'] or limit is not None and lane['attempts']>=limit

    def initialize_lane(lane, due):
        lane.update(due=due, attempts=0, run_attempts=0, frames=0, commits=0, stopped=False,_scheduled=True,
                    interrupted=False, skipped=0, capture_failures=0, ocr_failures=0, last_started=None,
                    elapsed_total=0,elapsed_count=0,duration_total=0,max_delay=0,
                    effective_interval=lane['args'].interval,hud_missing_since=None,hud_missing_count=0)
        if reconcile:lane.update(totals.get(lane['channel'],{}))
        if activity is not None:
            activity[lane['channel']]=dict(state='waiting',run_id=lane['run_id'],updated_at=utc(),
                next_due_at=utc(wall+timedelta(seconds=due-started)),requested_interval_seconds=lane['args'].interval)
    def place(new):
        now=clock()
        others=[lane for lane in lanes if lane.get('_scheduled') and not lane['stopped'] and not lane.get('paused')]
        for index,lane in enumerate(new):
            interval=lane['args'].interval
            if not stagger:due=now
            elif not others:due=now+index*interval/len(new)
            else:due=widest_gap(now,interval,others)
            initialize_lane(lane,due)
            if stagger and others:others.append(lane)
    place(lanes)
    turn = 0
    running = {}
    results = queue.Queue()

    def failure(lane, number, reason):
        return dict(type='attempt', trusted=False, current=False, index=number,
            attempted_at=utc(), status='capture_failed', reasons=[reason],
            source=dict(kind=lane['source'].kind, channel=lane['channel'] if lane['source'].kind=='twitch' else None))

    def begin(lane):
        while lane['due']+lane['effective_interval'] <= clock():
            lane['due'] += lane['effective_interval']
            lane['skipped'] += 1
        requested = utc(wall+timedelta(seconds=lane['due']-started))
        delay = max(0, clock()-lane['due'])
        if lane['run_attempts']==60:
            try:
                if rotate is None: raise ValueError('Continuous scheduling requires a rotation operation')
                rotate(lane)
                lane['run_attempts']=0
            except (OSError,sqlite3.Error,ValueError):
                lane.update(stopped=True,interrupted=True,persistence_failed=True)
                if active_runs is not None: active_runs.discard(lane['run_id'])
                if activity is not None:
                    activity[lane['channel']]=dict(state='stopped',run_id=lane['run_id'],
                        updated_at=utc(),reason='rotation_failed')
                return None
        number = lane['run_attempts']+1
        seek = lane['args'].start+clock()-started if lane['source'].kind=='file' else None
        if activity is not None:
            activity[lane['channel']]=dict(state='running',run_id=lane['run_id'],updated_at=utc(),
                expected_completion_seconds=lane['args'].timeout+lane['args'].ocr_timeout+15)
        return dict(lane=lane, number=number, seek=seek, requested=requested, delay=delay, start=clock())

    def attempt(job):
        lane, number = job['lane'], job['number']
        try:
            record, interrupted = perform(lane, number, job['seek']), False
        except KeyboardInterrupt:
            record, interrupted = failure(lane, number, 'operator_interrupted'), True
        except (OSError, ValueError, RuntimeError):
            record, interrupted = failure(lane, number, 'capture_process_failed'), False
        job['seconds'] = max(0, clock()-job['start'])
        return record, interrupted

    def worker(job):
        try:
            results.put((job, *attempt(job), None))
        except BaseException as error:  # Re-raised on the coordinator thread, as the serial path would.
            results.put((job, None, False, error))

    def finish(job, record, interrupted, error=None):
        lane, number, attempt_start = job['lane'], job['number'], job['start']
        running.pop(lane['channel'], None)
        if error is not None: raise error
        if interrupted: lane['interrupted'] = True
        elapsed=None if lane['last_started'] is None else attempt_start-lane['last_started']
        if continuous and lane['source'].kind=='twitch':
            update_hud_backoff(lane, record, attempt_start)
        record.update(requested_at=None if simulated else job['requested'], scheduler_delay_seconds=job['delay'],
            timing_mode='simulated' if simulated else 'real',
            actual_interval_seconds=elapsed,skipped_deadlines=lane['skipped'],
            coordinator_attempt_seconds=job['seconds'])
        if simulated: record['simulated_scheduler_seconds']=attempt_start-started
        lane['last_started']=attempt_start
        if elapsed is not None:
            lane['elapsed_total']+=elapsed;lane['elapsed_count']+=1
        lane['duration_total']+=record['coordinator_attempt_seconds']
        lane['max_delay']=max(lane['max_delay'],job['delay'])
        lane['run_attempts']=number
        lane['attempts'] += 1
        lane['frames'] += record.get('received_at') is not None
        lane['last_attempt_at']=record.get('received_at') or record.get('attempted_at')
        lane['capture_failures'] += record.get('status')=='capture_failed'
        lane['ocr_failures'] += record.get('status') in ('recognition_failed','malformed_or_unavailable','unavailable')
        try:
            emit(lane, record)
        except (OSError, sqlite3.Error, ValueError):
            lane.update(stopped=True, interrupted=True, persistence_failed=True)
            if active_runs is not None: active_runs.discard(lane['run_id'])
        if lane['interrupted'] and not lane.get('persistence_failed'):
            raise KeyboardInterrupt
        lane['due'] += lane['effective_interval']
        while lane['due'] < clock():
            lane['due'] += lane['effective_interval']
            lane['skipped'] += 1
        if activity is not None:
            done=complete(lane)
            activity[lane['channel']]=dict(state='stopped' if done else 'capture_failing' if record.get('status')=='capture_failed' else 'waiting',
                run_id=lane['run_id'],updated_at=utc(),next_due_at=utc(wall+timedelta(seconds=lane['due']-started)),
                skipped_deadlines=lane['skipped'],requested_interval_seconds=lane['args'].interval,
                actual_interval_seconds=elapsed,effective_interval_seconds=lane['effective_interval'])
        if reconcile:totals[lane['channel']]={key:lane[key] for key in total_fields}

    def collect(timeout):
        # Short waits keep Ctrl+C responsive on Windows, where a blocked Queue.get ignores it.
        deadline = time.monotonic()+timeout
        while True:
            try:
                return finish(*results.get(timeout=max(0, min(.5, deadline-time.monotonic()))))
            except queue.Empty:
                if time.monotonic() >= deadline: return None

    stopping = False
    try:
        while True:
            if stop_after_seconds is not None and clock()-started>=stop_after_seconds:stopping=True
            if reconcile and not stopping:
                reconcile(set(running),clock())
                place([lane for lane in lanes if not lane.get('_scheduled')])
            if maintain:maintain()
            if gate:
                for lane in lanes:
                    held=gate(lane)
                    if lane.get('gated') and not held:lane['due']=max(lane['due'],clock())
                    lane['gated']=held
            pending = [] if stopping or len(running) >= workers else [
                i for i,lane in enumerate(lanes) if not complete(lane) and not lane.get('paused')
                and not lane.get('gated') and lane['channel'] not in running]
            if not pending:
                if not running:
                    if (reconcile or gate and any(l.get('gated') for l in lanes)) and not stopping and max_attempts is None:
                        sleep(1);continue
                    break
                collect(1 if reconcile else math.inf)
                continue
            index = min(pending, key=lambda i: (lanes[i]['due'], (i-turn)%len(lanes)))
            lane = lanes[index]
            if stop_after_seconds is not None and max(clock(),lane['due'])-started >= stop_after_seconds:
                stopping = True
                continue
            if lane['due'] > clock() and (running or reconcile):
                delay=min(1,lane['due']-clock()) if reconcile else lane['due']-clock()
                if running:collect(delay)
                else:sleep(delay)
                continue
            sleep(max(0, lane['due']-clock()))
            job = begin(lane)
            if job is None: continue
            turn = (index+1)%len(lanes)
            running[lane['channel']] = job
            if workers == 1:
                finish(job, *attempt(job))
            else:
                threading.Thread(target=worker, args=(job,), daemon=True).start()
    except KeyboardInterrupt:
        # Discard in-flight results, as a serial interrupt would; their children end with the process.
        for job in list(running.values()):
            job.setdefault('seconds', max(0, clock()-job['start']))
            try:
                finish(job, failure(job['lane'], job['number'], 'operator_interrupted'), True)
            except KeyboardInterrupt:
                pass
        for lane in lanes:
            if continuous or lane['attempts'] < lane['args'].count:
                lane['interrupted'] = True
        return True
    return False

