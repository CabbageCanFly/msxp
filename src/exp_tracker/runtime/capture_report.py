"""Human-readable capture results, including committed reading freshness."""
from datetime import datetime, timezone
from ..history.diagnostics import Diagnostics
from ..identity.character_automation import original
from ..history.product import observed_display, reading as displayed_reading
from ..evidence.diagnostic_log import observation
from ..storage.store import Store


def latest_status(snapshot):
    now=datetime.now(timezone.utc)
    latest=observed_display(snapshot,now=now)['reading'] or snapshot.get('retention_display',{}).get('reading')
    if latest is None:return 'no eligible reading yet'
    age=(now-datetime.fromisoformat(latest['timestamp'])).total_seconds()
    stale=age<0 or age>snapshot['stale_after_seconds'] or not latest.get('fresh_at_capture',True)
    return f"{max(0,age):.1f}s old / {'STALE' if stale else 'local age only'}"


def report_attempt(record, committed, *, database, channel, neural_enabled):
    seen=original(record)
    row = observation(seen)
    reasons = list(row['reasons'])
    held=record.get('level_hold') or record.get('identity_hold')
    if held:reasons.append('held: '+str(held.get('reason') or ', '.join(held.get('hold_reasons') or ['identity_unverified'])))
    explanations = {
        'offline_or_unavailable': 'stream offline or not playable (not confirmed offline)',
        'access_denied': 'Twitch denied access; no bypass attempted',
        'network_unavailable': 'network/DNS/firewall connection failed',
        'frame_timeout': 'no frame within capture timeout',
        'decoder_failed': 'FFmpeg could not decode a frame',
        'source_ended': 'source ended before a usable frame',
        'capture_process_failed': 'capture process could not start',
        'missing_hud': 'HUD not found', 'multiple_huds': 'competing HUDs; no region selected',
        'strict_pair_unavailable': 'no strict full EXP pair (percentage-only may still exist)',
        'neural_worker_failed': 'RapidOCR worker failed; check its existing environment/models',
        'neural_timeout': 'RapidOCR exceeded its timeout',
        'local_receipt_age_exceeded': 'local frame expired during processing',
    }
    captured = row['received_at'] is not None
    localization = seen.get('localization') or {}
    count = localization.get('count')
    hud = 'unique' if count == 1 else 'missing' if count == 0 else 'ambiguous' if count else 'not run'
    pair = row['candidate']
    only = row['percentage_only_candidate']
    value = f"{int(pair['exp']):,} [{pair['percentage']}%]" if pair else (
        f"[{only['percentage']}%] (percentage-only; EXP unavailable)" if only else 'unavailable/rejected')
    neural = row['neural_level']
    level = str(neural['level']) if neural and neural['level'] is not None else 'unavailable' if neural_enabled else 'off'
    freshness = 'unknown'
    if committed:
        with Store(database, read_only=True) as store:
            snapshot = Diagnostics(store).snapshot(channel)
        freshness = latest_status(snapshot)
        current=next((saved for saved in reversed(snapshot['observations'])
            if saved['index']==row['index'] and saved['received_at']==row['received_at']),None)
        accepted=displayed_reading(current) if current is not None else None
        if accepted and (current.get('timestamp_ordered') is False or
                datetime.fromisoformat(accepted['timestamp'])>datetime.now(timezone.utc)):accepted=None
        if accepted:
            value=(f"{int(accepted['exp']):,} [{accepted['percentage']}%]" if accepted['exp'] is not None else
                   f"[{accepted['percentage']}%] (percentage-only; EXP unavailable)")
            if accepted['evidence'] in ('grammar_recovered','conditional_symbol'):value+=' (recovered)'
            reasons=[reason for reason in reasons if reason!='strict_pair_unavailable']
        elif (pair or only) and not held:value+=' (not eligible)'
    if held:value='HELD ('+value+')'
    return (f"#{row['index']:02d} frame={'acquired' if captured else 'FAILED'}; HUD={hud}; EXP={value}; "
        f"badge level={row['visual_level'] if row['visual_level'] is not None else 'unavailable'}; "
        f"neural level={level}; SQLite={'committed' if committed else 'NOT COMMITTED'}; latest={freshness}. "
        + '; '.join(explanations.get(reason, reason.replace('_', ' ')) for reason in reasons))
