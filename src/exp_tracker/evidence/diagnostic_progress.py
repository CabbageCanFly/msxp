"""Displayed-percentage diagnostics only. No Store writes or trusted gains."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
import re
import threading

from .exp_requirements import requirement
from ..ocr.exp_grammar import interpret_exp, GROUPED
from .diagnostic_evidence import project, consistency, full_reading
from .diagnostic_percentage import review, boundary, CONFIRM_SECONDS

LABEL = 'EXPERIMENTAL / UNVERIFIED'


def rational(value):
    return dict(numerator=value.numerator, denominator=value.denominator, approximate=float(value))


def difference_bounds(first, last):
    """Outer bounds in basis points; formatting hypotheses, not OCR confidence."""
    result = {}
    for rule, offset, width in [('nearest_half_up', Fraction(1,2), Fraction(1,2)), ('truncation', 0, 1)]:
        low = max(0, last-offset)-min(10000, first+width)
        high = min(10000, last+width)-max(0, first-offset)
        result[rule] = (Fraction(low), Fraction(high), '[-0.5,+0.5)' if offset else '[0,1)')
    return result


def quantization_pace(first, last, elapsed):
    return {rule: dict(lower=rational(low*36/elapsed), upper=rational(high*36/elapsed), endpoint_error_bp=error)
            for rule,(low,high,error) in difference_bounds(first,last).items()}


def elapsed_seconds(a, b):
    delta = b-a
    return Fraction((delta.days*86400+delta.seconds)*1000000+delta.microseconds, 1000000)


REMEMBERED = threading.local()  # remembered_points(): (id(row), include_recovered) -> (row, point, reason)


@contextmanager
def remembered_points():
    """Within one publication build, each row's percentage point is computed once.

    Rows are not changed after judging except percentage_review, which only leading-bracket points read;
    those are never remembered. Callers mutate points, so every call returns its own copy.
    """
    outer=getattr(REMEMBERED,'points',None);REMEMBERED.points={} if outer is None else outer
    try:yield
    finally:REMEMBERED.points=outer


def percentage_point(row, *, include_recovered=True):
    """One percentage per immutable attempt; don't trust supplied proposal objects."""
    memo=getattr(REMEMBERED,'points',None)
    if memo is None:return _percentage_point(row,include_recovered=include_recovered)
    key=(id(row),include_recovered);hit=memo.get(key)
    if hit is not None and hit[0] is row:return (dict(hit[1]) if hit[1] is not None else None),hit[2]
    point,reason=_percentage_point(row,include_recovered=include_recovered)
    if point is None or 'requires_current_capture' not in point:
        memo[key]=(row,dict(point) if point is not None else None,reason)  # Holds row: its id cannot be reused meanwhile.
    return point,reason


def _percentage_point(row, *, include_recovered=True):
    if row.get('reading_invalidated'):return None,'reading_invalidated'
    if row.get('manual_point'):return None,'manual_historical_correction'
    if row.get('exp_ocr_eligible') is False:return None,'exp_ocr_score_below_threshold'
    if row.get('exp_validity',{}).get('whole_pair_rejected'):
        return None, 'arithmetic_pair_veto'
    if row.get('candidate_invalid') or row.get('percentage_only_invalid'):
        return None, 'candidate_contradiction'
    if row.get('exp_opener_unverified'):  # Set by project() when no independent level confirms the pair.
        return None, 'invalid_or_ambiguous_percentage'
    interpreted = interpret_exp(row.get('raw_text'))
    kind, reading = None, None
    leading_brackets=interpreted['percentage']['reason']=='leading_one_bracket_recovery'
    current_capture_required=(leading_brackets or (row.get('raw_text') or '').endswith('】')
        or interpreted['percentage']['reason']=='complete_percentage_missing_closer')
    if row.get('candidate'):
        if interpreted['strict_full'] and all(row['candidate'].get(k)==interpreted['strict_full'][k] for k in ('exp','percentage')):
            kind, reading = 'strict_full', interpreted['strict_full']
        else:
            return None, 'candidate_contradiction'
    elif row.get('percentage_only_candidate'):
        if interpreted['strict_percentage_only'] == row['percentage_only_candidate']:
            kind, reading = 'strict_percentage_only', interpreted['strict_percentage_only']
        else:
            return None, 'candidate_contradiction'
    elif include_recovered and interpreted['percentage']['classification']=='unique_proposal':
        proposal = interpreted['percentage']['proposals'][0]
        prefix = (row.get('raw_text') or '')[:proposal['field_span'][0]]
        # A damaged numerical prefix cannot supply arithmetic evidence for its percentage either.
        if (re.fullmatch(r'[0-9.,]+',prefix) and not prefix.isdigit() and not re.fullmatch(GROUPED,prefix)
                and full_reading(row) is None):
            return None,'malformed_exp_prefix'
        kind, reading = 'grammar_recovered', proposal['reading']
    if reading is None:
        return None, 'invalid_or_ambiguous_percentage'
    if current_capture_required and (
            row.get('crop_suspect') or (row.get('neural_level') or {}).get('source_complete') is False
            or row.get('local_age_seconds') is not None and row['local_age_seconds']>15):
        return None,'unsafe_percentage_capture'
    if leading_brackets:
        raw=row['raw_text']
        alternative=dict(exp=str(int(raw[:2])),percentage=raw[2:raw.index('%')])
        if consistency(alternative,(row.get('experimental_level') or {}).get('value'))['status']=='consistent':
            return None,'ambiguous_exp_percentage_prefix'
    point = dict(event_id=row.get('event_id'), index=row.get('index'), run_id=row.get('run_id'),
        channel=row.get('assigned_channel') or row.get('channel'), source_channel=row.get('channel'),
        source_kind=row.get('source_kind'), character_id=row.get('character_id'), session_id=row.get('session_id'),
        timestamp=row.get('received_at'), percentage=reading['percentage'], bp=int(Decimal(reading['percentage'])*100),
        fresh_at_capture=row.get('fresh_at_capture') is True,capture_acquired=row.get('capture_acquired') is True,
        evidence=kind, grammar_policy=interpreted['policy'] if kind=='grammar_recovered' else None,
        raw_text=row.get('raw_text'), visual_level=row.get('visual_level'), neural_level=(row.get('neural_level') or {}).get('level'),
        level=(row.get('experimental_level') or {}).get('value'),level_evidence=row.get('experimental_level'),
        source_identity=row.get('source_identity'),coordinator_instance=row.get('coordinator_instance'),
        trusted=False, identity_verified=False, numerical_identity_verified=False,manual_epoch=row.get('manual_epoch'))
    reason = None
    if row.get('timing_mode')=='simulated':
        reason='simulated_timing_not_real_progress'
    elif not row.get('fresh_at_capture') or row.get('capture_acquired') is not True or row.get('status') not in ('diagnostic_pair','diagnostic_percentage_only','malformed_or_unavailable'):
        reason = 'failed_or_stale_capture'
    elif row.get('hud_count') != 1:
        reason = 'hud_not_unique'
    elif not point['channel'] or point['character_id'] is None or point['session_id'] is None or not point['event_id'] or not point['run_id']:
        reason = 'explicit_assignment_missing'
    elif point['level'] is None:
        reason = 'level_evidence_conflict' if (row.get('experimental_level') or {}).get('status')=='conflict' else 'visual_level_unavailable'
    elif type(point['index']) is not int or point['index']<1:
        reason = 'attempt_index_unavailable'
    try:
        when = datetime.fromisoformat(point['timestamp'])
        if when.utcoffset() is None or row.get('timestamp_ordered') is False:
            raise ValueError
    except (TypeError,ValueError):
        if reason in (None,'visual_level_unavailable','level_evidence_conflict'):
            reason = 'timestamp_unavailable_or_out_of_order'
    if current_capture_required:point['requires_current_capture']=True
    point['comparison_eligible'] = reason is None and (not current_capture_required or
        row.get('percentage_review',{}).get('current_capture',{}).get('supported') is True)
    return point, reason


def progress(rows, *, now=None, stale_after_seconds=45, include_recovered=True, min_readings=3, min_span_seconds=30, current_run_id=None,confirmation_seconds=CONFIRM_SECONDS,percentage_state=None,reviews=None):
    """reviews: these rows' percentage reviews, already decided by the rolling replay (not reviewed again)."""
    if type(min_readings) is not int or min_readings<3 or not 30<=min_span_seconds<=86400:
        raise ValueError('Pace requires >=3 readings spanning >=30 seconds')
    now = now or datetime.now(timezone.utc)
    segments, comparisons = [], []
    previous, current, latest, latest_time = None, None, None, None
    seen = set()
    from .diagnostic_evidence import Projected
    projected=rows if type(rows) is Projected else project(rows)
    evidence=[percentage_point(row,include_recovered=include_recovered) for row in projected]
    if reviews is None:reviews=review(projected,evidence,now=now,confirmation_seconds=confirmation_seconds,state=percentage_state)
    for row,(point,reason),decision in zip(projected,evidence,reviews):
        when = None
        if point and point['timestamp']:
            try:
                when = datetime.fromisoformat(point['timestamp'])
                if when.utcoffset() is None: when=None
                elif when>now: reason=reason or 'future_timestamp';when=None
            except (TypeError,ValueError): pass
        if point and decision['public_eligible'] and (latest_time is None or when is not None and when>latest_time):
            latest,latest_time = point,when
        if reason is None and not decision['progress_eligible']:reason=decision['reason']
        edge = dict(event_id=row.get('event_id'), change='missing_comparison', reason=reason)
        if row.get('event_id') in seen:
            reason = 'duplicate_event'
        seen.add(row.get('event_id'))
        if not point or reason:
            if point: point['comparison_eligible']=False
            edge['reason'] = reason
            comparisons.append(edge)
            if current: current['end_reason'] = reason
            previous = current = None
            continue
        when = datetime.fromisoformat(point['timestamp'])
        if previous:
            elapsed = elapsed_seconds(datetime.fromisoformat(previous['timestamp']),when)
            reason = boundary(previous,point,row) or decision['break_before']
            if reason is None:
                diff = point['bp']-previous['bp']
                edge.update(change='positive' if diff>0 else 'negative' if diff<0 else 'zero',
                    difference_bp=diff,difference_percentage_points=f'{Decimal(diff)/100:.2f}',elapsed_seconds=rational(elapsed))
                if diff<0: reason='unresolved_numerical_continuity'
        elif decision['break_before']:reason=decision['break_before']
        if reason == 'nonincreasing_timestamp':
            if current: current['end_reason']=reason
            comparisons.append({**edge,'reason':reason})
            previous=current=None
            continue
        if reason or current is None:
            if current: current['end_reason'] = reason
            current = dict(channel=point['channel'],character_id=point['character_id'],session_id=point['session_id'],
                run_id=point['run_id'],run_ids=[],level=point['level'],level_provenance=point['level_evidence']['policy']+'; raw readers retained separately',
                start_reason=reason or 'baseline',end_reason=None,points=[])
            segments.append(current)
        point['interval_seconds'] = row.get('interval_seconds',15)
        current['run_id']=point['run_id']
        if not current['run_ids'] or current['run_ids'][-1]!=point['run_id']: current['run_ids'].append(point['run_id'])
        current['points'].append(point)
        previous = point
        edge['reason'] = reason or ('baseline' if len(current['points'])==1 else 'contiguous_diagnostic_endpoints')
        comparisons.append(edge)
    for segment in segments:
        points = segment.pop('points')
        if not points:
            segment.update(readings=0,pace=None)
            continue
        first,last = points[0],points[-1]
        elapsed = elapsed_seconds(datetime.fromisoformat(first['timestamp']),datetime.fromisoformat(last['timestamp']))
        diff = last['bp']-first['bp']
        counts = {kind:sum(p['evidence']==kind for p in points) for kind in ('strict_full','strict_percentage_only','grammar_recovered')}
        segment.update(first_event_id=first['event_id'],last_event_id=last['event_id'],readings=len(points),
            start=first['timestamp'],end=last['timestamp'],start_percentage=first['percentage'],end_percentage=last['percentage'],
            difference_bp=diff,difference_percentage_points=f'{Decimal(diff)/100:.2f}',span_seconds=rational(elapsed),
            evidence_counts=counts,missing_intermediate_attempts=0,rejected_intermediate_attempts=0,
            pace=None,estimated_exp=None,pace_reason='insufficient_readings' if len(points)<min_readings else 'insufficient_span',
            quantization_bounds={rule:dict(lower_percentage_points=rational(low/100),upper_percentage_points=rational(high/100))
                                 for rule,(low,high,_) in difference_bounds(first['bp'],last['bp']).items()},
            requirement=requirement(segment['level']))
        if len(points)>=2 and segment['requirement']['to_next'] is not None:
            total=segment['requirement']['to_next']
            segment['estimated_exp'] = dict(label=LABEL,requirement_status='community_provisional',
                bounds_kind='outer_display_quantization_bounds_not_actual_earned_EXP',
                hypotheses={rule:dict(lower=rational(low*total/10000),upper=rational(high*total/10000))
                            for rule,(low,high,_) in difference_bounds(first['bp'],last['bp']).items()})
        if len(points)>=min_readings and elapsed>=Fraction(str(min_span_seconds)):
            segment.update(pace_reason='eligible_experimental_endpoints',pace=dict(label=LABEL,units='percentage_points_per_hour',
                value=rational(Fraction(diff*36)/elapsed),**quantization_pace(first['bp'],last['bp'],elapsed),
                bounds_kind='outer_quantization_bounds_not_statistical_intervals'))
    reason = comparisons[-1]['reason'] if comparisons else 'no_observations'
    if current and current_run_id is not None and current['run_id'] != current_run_id:
        current['end_reason']='new_run_waiting_for_capture'
        current=None;reason='new_run_waiting_for_capture'
    if rows and rows[-1].get('run_interrupted'):
        if current: current['end_reason']='explicit_run_interruption'
        current=None;reason='explicit_run_interruption'
    age = None
    if latest and latest['timestamp']:
        try: age = (now-datetime.fromisoformat(latest['timestamp'])).total_seconds()
        except (TypeError,ValueError): pass
    stale = age is None or age<0 or age>stale_after_seconds or not latest['fresh_at_capture'] or not latest['capture_acquired']
    if stale: reason='stale_or_missing_timestamp'
    return dict(label=LABEL+' — based on displayed percentage observations and local capture timestamps',
        trusted=False,identity_verified=False,include_recovered=include_recovered,
        latest_percentage=latest,latest_movement=comparisons[-1] if comparisons else None,
        current_segment=current,current_pace=current.get('pace') if current and not stale else None,
        reason=reason,age_seconds=max(0,age) if age is not None else None,stale=stale,
        segments=segments,comparisons=comparisons,percentage_reviews=reviews,
        percentage_state=reviews[-1] if reviews else None,history_scope='bounded_selected_session_history',
        config=dict(min_readings=min_readings,min_span_seconds=min_span_seconds,max_gap_factor='1.5',max_gap_seconds=120,confirmation_seconds=confirmation_seconds))
