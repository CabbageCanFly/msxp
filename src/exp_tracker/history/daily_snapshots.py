"""Compact observed daily status, written only inside retention's transaction."""
from datetime import datetime

from ..storage.store import utc
from ..evidence.exp_requirements import requirement


def complete_progress(level, exp, bp):
    """Fill display progress from a supported requirement; never infer a missing level."""
    exp = int(exp) if exp is not None else None
    total = requirement(level)['to_next']
    if total is not None:
        if exp is None and bp is not None:
            exp = bp * total // 10000
        elif bp is None and exp is not None and 0 <= exp < total:
            bp = exp * 10000 // total
    return exp, bp


def save(store, character_id, observed_at, level, exp, bp, source, level_basis, exp_basis, percentage_basis):
    if level is None or exp is None and bp is None:return
    original_exp, original_bp = exp, bp
    exp, bp = complete_progress(level, exp, bp)
    if original_exp is None and exp is not None:exp_basis='derived_from_percentage'
    if original_bp is None and bp is not None:percentage_basis='derived_from_exp'
    # Retention replays from a read snapshot; it saves these later, in the transaction that deletes the source.
    if (deferred:=getattr(store,'deferred_daily',None)) is not None:
        deferred.append((character_id,observed_at,level,exp,bp,source,level_basis,exp_basis,percentage_basis));return
    if store._pending_character(character_id):return
    stamp=utc(datetime.fromisoformat(observed_at))
    store.db.execute('''INSERT INTO daily_character_exp VALUES(?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(character_id,utc_date) DO UPDATE SET
            observed_at=excluded.observed_at,level=excluded.level,current_exp=excluded.current_exp,
            percentage_bp=excluded.percentage_bp,source=excluded.source,level_basis=excluded.level_basis,
            exp_basis=excluded.exp_basis,percentage_basis=excluded.percentage_basis
        WHERE excluded.observed_at>daily_character_exp.observed_at OR
            (excluded.observed_at=daily_character_exp.observed_at AND
                excluded.source='manual_correction' AND daily_character_exp.source!='manual_correction')''',
        (character_id,stamp[:10],stamp,level,exp,bp,
         source,level_basis,exp_basis,percentage_basis))


def _reading(store, character_id, value, *, manual=False):
    exp=value['exp'] if value['exp_validity']['status']!='invalid' else None
    source='manual_correction' if manual else 'diagnostic'
    basis='manual_supplied' if manual else value['evidence']
    percentage_basis='derived_from_manual_exp' if value.get('estimated_percentage') else basis
    save(store,character_id,value['timestamp'],value['level']['value'],exp,value['bp'],source,
        value['level']['status'],basis if exp is not None else None,percentage_basis if value['bp'] is not None else None)


def diagnostics(store, rows, recoveries):
    from .product import reading
    recovered={r['event_id']:r['value'] for r in recoveries if r['status']=='eligible_experimental'}
    for row in rows:
        value=recovered.get(row['event_id']) or reading(row)
        if (value is None or row.get('timestamp_ordered') is False or row.get('crop_suspect')
                or row.get('timing_mode')=='simulated'):continue
        manual=bool(row.get('manual_point'))
        if not manual and not value['fresh_at_capture']:continue
        _reading(store,row['character_id'],value,manual=manual)

