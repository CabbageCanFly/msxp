"""The superseded strict same-level interval formula, kept only as an independent test reference.

Production gains use pace_intervals.endpoint_interval; tests compare its totals against this stricter rule.
"""
from datetime import datetime
from fractions import Fraction

from exp_tracker.evidence.diagnostic_evidence import supported_exp
from exp_tracker.evidence.diagnostic_progress import rational, elapsed_seconds
from exp_tracker.evidence.exp_requirements import requirement

TRACKED_POLICY='tracked_endpoint_exp_v5'


def exp_interval(edge):
    """One nonnegative same-level EXP interval, independent of lookback length."""
    a,b=edge['before'],edge['after'];req=requirement(b['level']['value'])
    if req['to_next'] is None or a['level']['value']!=b['level']['value']:return None
    direct=all(supported_exp(p) for p in (a,b))
    gain=Fraction(int(b['exp'])-int(a['exp'])) if direct else Fraction((b['bp']-a['bp'])*req['to_next'],10000)
    if gain<0:return None
    return dict(start=a['timestamp'],end=b['timestamp'],first_event_id=a['event_id'],last_event_id=b['event_id'],
        level=b['level']['value'],value=rational(gain),requirement=req,identity=edge['identity'],
        basis='observed_exp_endpoints' if direct else 'displayed_percentage_endpoints',kind=edge['kind'],
        evidence_types=sorted({a['evidence'],b['evidence']}),
        missing_event_ids=edge['missing_event_ids'],unrecorded_attempts=edge['unrecorded_attempts'],
        policy=TRACKED_POLICY,trusted=False,**({'restart':edge['restart']} if edge.get('restart') else {}))


def tracked_window(intervals,*,start,end,level=None):
    """Whole eligible intervals only; never prorate a gain at a lookback boundary."""
    selected=[g for g in intervals if (level is None or g['level']==level)
        and start<=datetime.fromisoformat(g['start'])<datetime.fromisoformat(g['end'])<=end]
    amount=sum((Fraction(g['value']['numerator'],g['value']['denominator']) for g in selected),Fraction(0))
    coverage=sum((elapsed_seconds(datetime.fromisoformat(g['start']),datetime.fromisoformat(g['end'])) for g in selected),Fraction(0))
    result=dict(available=bool(selected),gain=rational(amount) if selected else None,policy=TRACKED_POLICY,
        window_start=start.isoformat(),window_end=end.isoformat(),trusted=False,
        scope='selected_character_independent_sessions_and_sources',intervals=len(selected))
    if not selected:return dict(result,observed=dict(available=False))
    ids={g[k] for g in selected for k in ('first_event_id','last_event_id')}
    interruptions=sum(a['last_event_id']!=b['first_event_id'] for a,b in zip(selected,selected[1:]))
    first,last=selected[0],selected[-1]
    return dict(result,observed=dict(available=True,start=first['start'],end=last['end'],readings=len(ids),
        coverage_seconds=rational(coverage),span_seconds=rational(elapsed_seconds(datetime.fromisoformat(first['start']),datetime.fromisoformat(last['end']))),
        interruptions=interruptions,unavailable_attempts=len({i for g in selected for i in g['missing_event_ids']}),
        missing_attempts=sum(g['unrecorded_attempts'] for g in selected),
        estimated_exp=dict(value=rational(amount),basis=TRACKED_POLICY,requirement=last['requirement']),
        difference_percentage_points=None,age_seconds=max(0,(end-datetime.fromisoformat(last['end'])).total_seconds()),
        historical=False,paused=False,policy=TRACKED_POLICY,trusted=False))
