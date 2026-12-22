"""Opt-in autonomous attribution. All mutations run on the serialized Store writer."""

from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import json
import math
import re
import sys

from ..evidence.diagnostic_evidence import project, consistency, full_reading, CONFIRM_GAP_SECONDS, NEURAL_SEED_SCORE, WRAP_TO_BP
from ..history.diagnostics import Diagnostics, HELD_ENVELOPE, encoded, identity_held
from .jobs import match, min_level, tier
from ..evidence.manual import active
from ..ocr.models import PLACEHOLDER_CHARACTER, nearly_spells, same_character_name, split_w
from ..ocr.name_glyphs import validated as glyph_name, MIN_SCORE as GLYPH_MIN_SCORE
from ..ocr.parsing import parse_level
from ..evidence.diagnostic_log import observation
from ..storage.store import utc
from . import reviewed_names

MAX_AUTOMATIC_CHARACTERS = 16
NAMED_LEVEL_UP_SECONDS = 600  # Fresh identity on both votes allows a longer wait for an idle, newly leveled character.
NEURAL_PERCENTAGE_SAMPLES = 5
NEURAL_PERCENTAGE_SECONDS = 300
NEURAL_PERCENTAGE_MIN_SECONDS = 30
NEURAL_PERCENTAGE_SCORE = .99
# Opt-in resets (store.resets_allowed): RESET_SAMPLES frames at least RESET_MIN_SECONDS apart in total, with levels that
# never fall, each at most half the old level or proven by its EXP pair (leveled off stream; a one-digit misread is not).
RESET_SAMPLES, RESET_MIN_SECONDS, RESET_GAP_SECONDS = 3, 40, 300
JOB_GAP_SECONDS = 300  # Job reads are a minute or more apart, so two agreeing ones may span several captures.


def job_vote(record):
    """This capture's job read, if it is current and its text still matches the job list."""
    # A level hold doubts only the level, and the live reader already counted this read; identity holds stay excluded.
    record = record['level_hold']['evidence'] if 'level_hold' in record else record
    evidence =(record.get('character_name') or {}).get('evidence') or {}
    job = evidence.get('job') or {}
    if (not record.get('current') or job.get('status') != 'candidate' or type(job.get('score')) not in (int, float)
            or not .9 <= job['score'] <= 1 or match(job.get('text')) != job.get('job') or job.get('job') is None):
        return None
    return dict(job=job['job'], received_at=evidence.get('received_at'), pixel_sha256=evidence.get('pixel_sha256'))


def confirm_job(store, character, record):
    """Two agreeing job reads of different frames within JOB_GAP_SECONDS record the job. It only moves
    up a tier and never above what the character's validated level allows."""
    vote = job_vote(record)
    if vote is None or not vote['received_at'] or not vote['pixel_sha256']:
        return None
    prior = None
    for (payload,) in store.db.execute('''SELECT a.payload_json FROM diagnostic_attempts a JOIN diagnostic_runs r ON r.run_id=a.run_id
            WHERE r.character_id=? ORDER BY a.id DESC LIMIT 30''', (character,)):
        found = job_vote(json.loads(payload))
        if found and found['pixel_sha256'] != vote['pixel_sha256']:
            prior = found
            break
    if prior is None or prior['job'] != vote['job'] or not prior['received_at']:
        return None
    gap = (datetime.fromisoformat(vote['received_at']) - datetime.fromisoformat(prior['received_at'])).total_seconds()
    known = store.character_job(character)
    floor = store.db.execute('SELECT level FROM character_level_guard WHERE character_id=?', (character,)).fetchone()
    if (not 0 < gap <= JOB_GAP_SECONDS or known and tier(known['job']) >= tier(vote['job'])
            or floor and floor[0] is not None and floor[0] < min_level(vote['job'])):
        return None
    store.set_character_job(character, vote['job'], source='ocr', evidence=[prior, vote])
    return vote['job']


def original(record):
    for key in ('level_hold', 'identity_hold'):
        if key in record:
            record = {**{k: record[k] for k in HELD_ENVELOPE if k in record}, **record[key]['evidence']}
    return record


def fingerprint(record):
    return hashlib.sha256(encoded(record).encode()).hexdigest()


def name_evidence(record, *, cached=False, rules=()):
    value = record.get('character_name', {}).get('evidence', {})
    name, score = value.get('name'), value.get('score')
    raw = value.get('raw') or {}
    raw = raw.get('raw') or {}
    texts = raw.get('txts')
    raw_name = texts[0].strip() if isinstance(texts,list) and len(texts)==1 and isinstance(texts[0],str) else None
    refined = glyph_name(raw_name,value.get('glyph_refinement'))
    # Corroborated in capture, where it may only spell the current name; the full score bar still applies.
    repaired = split_w(raw_name) if value.get('repair') == 'split_w' and raw_name and not refined else None
    # Capture found no tail under the read's "y" (name_ocr.untailed_y): the raw text with each y spelled v.
    if value.get('repair') == 'untailed_y' and raw_name and not refined:repaired = raw_name.replace('y', 'v')
    # Capture matched this tiny-HUD read to the only saved name it could be (models.saved_spelling).
    saved = bool(value.get('repair') == 'saved_spelling' and raw_name and not refined and nearly_spells(raw_name, name))
    if saved:repaired = name
    provenance = value.get('provenance') or {}
    if (not record.get('current') or record.get('localization', {}).get('count') != 1 or value.get('status') != 'candidate'
            or value.get('received_at') != record.get('received_at')
            or record.get('character_name', {}).get('suggestion', {}).get('latest_status') in ('duplicate_frame','out_of_order')
            or not isinstance(name, str) or same_character_name(name, PLACEHOLDER_CHARACTER) or not name.isascii() or not name.isalnum()
            or not 4 <= len(name) <= 12
            or type(score) not in (int, float) or not math.isfinite(score)
            or not (GLYPH_MIN_SCORE if refined or saved else NEURAL_SEED_SCORE) <= score <= 1
            or provenance.get('layout_count') != 1 or provenance.get('search') not in (('full_frame', 'cached_region') if cached else ('full_frame',))
            or not isinstance(texts, list) or len(texts) != 1 or not isinstance(texts[0], str)
            or len(texts[0]) > 160 or (refined or repaired or raw_name) != name
            or raw.get('scores') != [score]):
        return None
    digest = value.get('pixel_sha256')
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        return None
    resolved = reviewed_names.resolve(value, rules)
    if resolved:
        if resolved['status'] != 'resolved':return None
        name = resolved['name']
    return dict(name=name, score=score, pixel_sha256=digest, received_at=value['received_at'], box=value.get('box'))


def independent(before, after, *, max_seconds=CONFIRM_GAP_SECONDS):
    return bool(before and after and before['pixel_sha256'] != after['pixel_sha256']
                and 0 < (datetime.fromisoformat(after['received_at']) -
                         datetime.fromisoformat(before['received_at'])).total_seconds() <= max_seconds)


def level_evidence(record, *, floor=None, character_name=None, rules=()):
    if not record.get('current') or record.get('localization', {}).get('count') != 1:
        return None
    row = observation(record)
    row.update(hud_count=1, capture_acquired=True, event_id='level_evidence')
    projected = project([row])[0]
    evidence = projected['experimental_level']
    level, basis = evidence.get('value'), evidence['status']
    # guard_level supplies the two-frame confirmation; a one-frame projection cannot do it itself.
    if (level is None and evidence['status'] == 'pending' and evidence.get('neural_score', 0) >= NEURAL_SEED_SCORE
            and (row.get('neural_level') or {}).get('preprocessing') == 'neutral4'):
        level, basis = evidence['neural'], 'single_neural_arithmetic'
    full = full_reading(projected)  # A pair the projection could not verify is no level evidence.
    check=consistency(full,level)
    agreed=(projected['experimental_level']['status']=='agreement' and
            (row.get('neural_level') or {}).get('score',0)>=NEURAL_SEED_SCORE)
    informative=bool(full and int(full['exp'])>0 and float(full['percentage'])>0)
    name=name_evidence(record, rules=rules)
    named_levelup=bool(floor is not None and level==floor+1 and full
        and float(full['percentage'])*100 < WRAP_TO_BP
        and name and same_character_name(name['name'],character_name)
        and (evidence.get('neural_score') or 0)>=NEURAL_SEED_SCORE
        and (row.get('neural_level') or {}).get('preprocessing')=='neutral4'
        and row['local_age_seconds'] is not None and row['local_age_seconds']<=15
        and evidence.get('neural')==level and row['visual_level'] in (None,level))
    if (level is None or row['crop_suspect'] or not row['frame_sha256']
            or not (check['status']=='consistent' and (informative or agreed or named_levelup) or check['status']=='indeterminate' and agreed)):
        return None
    return dict(level=level, name=name['name'] if name else None,
                pixel_sha256=record.get('character_name', {}).get('evidence', {}).get('pixel_sha256')
                or row['frame_sha256'], received_at=row['received_at'], basis='named_normal_level_up' if named_levelup else basis)


def level_held(record, reason, floor):
    return {**{k: record[k] for k in HELD_ENVELOPE if k in record},
            'status': 'unavailable', 'current': False, 'reasons': [],
            'level_hold': dict(reason=reason, validated_level=floor,
                               evidence={k: v for k, v in record.items() if k not in HELD_ENVELOPE})}


def skip_corroborated(record, level, floor):
    """Offline play can skip levels. A neural skip counts only if this frame's own Tesseract level reads
    (already computed, too unconfident to accept alone) name that level and no other above the floor.
    One read suffices: Tesseract often drops a repeated digit ('77' -> '7'), and five such votes are needed."""
    if not isinstance(level, int) or level <= floor + 1:
        return False
    above = reads_above(record, floor)
    return bool(above) and all(v == level for v in above)


def reads_above(record, floor):
    reads = [parse_level(a.get('text') or '') for a in record.get('visual_attempts') or [] if isinstance(a, dict)]
    return [v for v in reads if v is not None and floor < v]  # parse_level already caps at MAX_LEVEL.


RELEASE_REASONS = ('level_confirmation_pending', 'unresolved_level_change', 'reset_confirmation_pending')
RELEASE_SECONDS = 600


def release_held(store, character, low, high, at, proof):
    """A level change was just confirmed: restore the frames held while it waited, in place, as the records they held.
    Only the trailing ones (after the character's last accepted frame, within RELEASE_SECONDS) whose level reads
    all name one level in low..high; a misread among accepted frames stays held. Returns the attempt IDs."""
    since = (datetime.fromisoformat(at) - timedelta(seconds=RELEASE_SECONDS)).isoformat()
    released = []
    for row in store.db.execute('''SELECT id,payload_json FROM diagnostic_attempts WHERE attempted_at>=?
            AND session_id IN (SELECT id FROM sessions WHERE character_id=?) ORDER BY id DESC''', (since, character)).fetchall():
        payload = json.loads(row['payload_json'])
        hold = payload.get('level_hold') if payload.get('type') == 'attempt' else None
        if hold is None:
            if payload.get('current'):break  # Accepted: older frames were judged beside it.
            continue
        evidence = hold['evidence']
        claims = {v for v in (evidence.get('visual_level'), (evidence.get('neural_level') or {}).get('level')) if v is not None}
        if hold.get('reason') not in RELEASE_REASONS or len(claims) != 1 or not low <= min(claims) <= high:continue
        restored = original(payload)
        # Read as an accepted frame at its own level, under the proof that confirmed it (never the floor it was held below).
        restored['level_policy'] = dict(validated_level=min(claims), proof=proof, reason='released_after_confirmation',
                                        input_sha256=(restored.get('level_policy') or {}).get('input_sha256'))
        store.db.execute('UPDATE diagnostic_attempts SET payload_json=? WHERE id=?', (encoded(restored), row['id']))
        store.db.execute('INSERT INTO level_releases(character_id,attempt_id,level,recorded_at) VALUES(?,?,?,?)',
                         (character, row['id'], min(claims), utc()))
        released.append(row['id'])
    return released


def reset_vote(record, normalized, claims, label, floor, *, rules=()):
    """This frame's vote for a recreated character, or None: the right name, every level reader on one lower level, and
    an EXP pair that fits it and rules out the old level. Without that proof: at most half the old level, no pair
    that contradicts it, and a full-frame name read (minutes apart; a proven frame may use a cached one)."""
    if (not claims or len(set(claims)) != 1 or claims[0] >= floor
            or not normalized['received_at'] or not normalized['frame_sha256'] or record.get('automatic_identity_risk')):
        return None
    strict = full_reading(normalized) if normalized.get('candidate') else None
    fits = consistency(strict, claims[0])['status']
    proven = fits == 'consistent' and consistency(strict, floor)['status'] == 'invalid'
    name = name_evidence(record, cached=proven, rules=rules)
    if fits == 'invalid' or not proven and claims[0] * 2 > floor or not name or not same_character_name(name['name'], label):
        return None
    return dict(level=claims[0], name=name['name'], received_at=normalized['received_at'], frame_sha256=normalized['frame_sha256'])


def reset_chain(chain, vote):
    """Adds vote to chain's votes; a falling level, a repeated frame or 5 quiet minutes start over. Returns the votes."""
    votes = chain['votes'] if chain and chain.get('basis') == 'character_reset' else []
    if votes:
        last = votes[-1]
        gap = (datetime.fromisoformat(vote['received_at']) - datetime.fromisoformat(last['received_at'])).total_seconds()
        if vote['level'] < last['level'] or vote['frame_sha256'] == last['frame_sha256'] or not 0 < gap <= RESET_GAP_SECONDS:
            votes = []
    return votes + [vote]


def guard_level(store, character, record, *, support=None, rules=()):
    """Persistent monotone floor with bounded independent level confirmation."""
    if 'level_hold' in record and record.get('current') is False:
        return record
    row = store.db.execute('SELECT * FROM character_level_guard WHERE character_id=?', (character,)).fetchone()
    floor = stored = row['level'] if row else None
    pending = json.loads(row['pending_json']) if row and row['pending_json'] else None
    owner = store.db.execute('SELECT s.login,c.label FROM streamers s JOIN characters c ON c.streamer_id=s.id WHERE c.id=?', (character,)).fetchone()
    session=store.db.execute('SELECT id FROM sessions WHERE character_id=? AND ended_at IS NULL ORDER BY id DESC LIMIT 1', (character,)).fetchone()
    session_id=session['id'] if session else None
    named_pending=bool(session_id is not None and pending and pending.get('basis')=='named_normal_level_up' and pending.get('session_id')==session_id)
    agreement_pending=bool(session_id is not None and pending and pending.get('basis')=='agreement'
        and pending.get('session_id')==session_id and same_character_name(pending.get('name'),owner['label']))
    if pending and (pending.get('basis')=='named_normal_level_up' and not named_pending
            or pending.get('basis') in ('agreement','named_neural_percentage') and 'session_id' in pending and pending['session_id']!=session_id):
        pending=None
        store.db.execute('UPDATE character_level_guard SET pending_json=NULL WHERE character_id=?',(character,))
    confirmation_seconds=NAMED_LEVEL_UP_SECONDS if named_pending else CONFIRM_GAP_SECONDS
    if not record.get('current'):
        gap = observation(record)
        when = gap['received_at']
        elapsed = ((datetime.fromisoformat(when)-datetime.fromisoformat(pending['received_at'])).total_seconds()
                   if pending and when else None)
        # A fresh unreadable HUD is no vote and must not erase a normal level-up's first vote.
        unreadable = (record.get('current') is False and floor is not None and pending
            and pending.get('basis')!='named_neural_percentage'
            and pending['level']==floor+1 and elapsed is not None and 0<elapsed<=confirmation_seconds
            and record.get('status')=='unavailable' and record.get('reasons')==['missing_hud']
            and (record.get('localization') or {}).get('count')==0
            and gap['frame_sha256'] is not None
            and gap['local_age_seconds'] is not None and gap['local_age_seconds']<=15
            and record.get('candidate') is None and record.get('neural') is None
            and record.get('visual_level') is None and (record.get('neural_level') or {}).get('level') is None
            and not record.get('automatic_identity_risk'))
        if not unreadable and (pending or {}).get('basis') != 'character_reset':  # Unreadable frames pause a reset.
            store.db.execute('UPDATE character_level_guard SET pending_json=NULL WHERE character_id=? AND pending_json IS NOT NULL', (character,))
        return record
    # A saved policy receipt can predate today's floor; only exact stored retries bypass validation.
    record = {k:v for k,v in record.items() if k!='level_policy'}
    proof = json.loads(row['proof_json']) if row and row['proof_json'] else None
    login = owner['login']
    # Explicit operator baselines are validated assertions; OCR-only legacy maxima are not imported.
    resets = store.character_resets(character)
    manual = [e for e in active(store.manual_history(login, character_id=character)) if e.get('level')
              and (not resets or e['effective_at'] >= resets[-1]['received_at'])]
    if manual:
        highest = max(manual, key=lambda e: e['level'])
        if floor is None or highest['level'] > floor:
            floor, proof = highest['level'], dict(level=highest['level'], received_at=highest['effective_at'],
                                                basis='manual_admin', event_id=highest['event_id'])
    normalized = observation(record)
    neural=normalized.get('neural_level') or {}
    name=name_evidence(record, rules=rules)
    # '138.54%1' / '[38.54%1' are the same percentage-only HUD with a bracket read as '1'; votes never use its digits.
    bracketed=(normalized['status']=='malformed_or_unavailable'
        and re.fullmatch(r'[\[(1][0-9]{1,2}\.[0-9]{2}%[\]1I)]',normalized['raw_text'] or '') is not None)
    safe_frame=bool(floor is not None and session_id is not None
        and neural.get('preprocessing')=='neutral4' and (neural.get('score') or 0)>=NEURAL_SEED_SCORE
        and neural.get('source_complete') is not False and normalized['visual_level'] in (None,neural.get('level'))
        and (normalized['status']=='diagnostic_percentage_only' and normalized['percentage_only_candidate'] or bracketed)
        and not normalized['percentage_only_invalid'] and not normalized['candidate'] and not normalized['candidate_invalid']
        and normalized['frame_sha256'] and not normalized['crop_suspect']
        and normalized['local_age_seconds'] is not None and normalized['local_age_seconds']<=15
        and not record.get('automatic_identity_risk'))
    percentage_frame=safe_frame and neural['score']>=NEURAL_PERCENTAGE_SCORE
    neural_percentage=bool(percentage_frame
        and (neural.get('level')==floor+1 or skip_corroborated(record,neural.get('level'),floor))
        and name and same_character_name(name['name'],owner['label']))
    # A safe frame that agrees with the vote chain but cannot vote (cached name read, '77' read as '7',
    # neural score .90-.99) keeps it.
    seen=record.get('character_name',{}).get('evidence',{})
    keeps_votes=bool(safe_frame and pending and pending.get('basis')=='named_neural_percentage'
        and neural.get('level')==pending['level'] and record.get('localization',{}).get('count')==1
        and seen.get('status')=='candidate' and same_character_name((name_evidence(record, cached=True, rules=rules) or {}).get('name'),owner['label'])
        and all(v==pending['level'] for v in reads_above(record,floor)))
    # A reader below the floor that this frame's own strict EXP pair contradicts misread the digits
    # (Tesseract read Lv. 19 as 13 twice); it is no regression, and the frame is judged without it.
    strict = full_reading(normalized) if normalized.get('candidate') else None
    misread = [k for k, v in (('visual_level', normalized['visual_level']), ('neural_level', (normalized.get('neural_level') or {}).get('level')))
               if floor and v is not None and v < floor and (strict and consistency(strict, v)['status'] == 'invalid'
                   # So did a lone Tesseract read while the neural reader confidently sees the validated level.
                   or k == 'visual_level' and neural.get('level') == floor and (neural.get('score') or 0) >= NEURAL_SEED_SCORE
                       and neural.get('preprocessing') == 'neutral4')]
    judged = {**record, **dict.fromkeys(misread)}  # Evaluation only; the stored record keeps both readings.
    if misread:normalized = observation(judged)
    qualified = level_evidence(judged,floor=floor,character_name=owner['label'],rules=rules)
    if qualified and qualified['basis'] in ('named_normal_level_up','agreement'):qualified['session_id']=session_id
    def cast(prev):
        """Add this frame's vote to prev's chain; returns (floor, proof, pending, reason)."""
        vote=dict(level=neural['level'],**name,basis='named_neural_percentage',session_id=session_id,neural_score=neural['score'])
        votes=prev.get('votes',[]) if prev and prev.get('basis')=='named_neural_percentage' else []
        when=datetime.fromisoformat(vote['received_at'])
        # Sliding window: slow captures (35-40 s apart under load) drop only votes older than the window.
        votes=[v for v in votes if 0<=(when-datetime.fromisoformat(v['received_at'])).total_seconds()<=NEURAL_PERCENTAGE_SECONDS]
        # Continuity is the gap since the last agreeing frame (vote or not); a capture outage still resets.
        seen=datetime.fromisoformat(prev.get('seen_at') or votes[-1]['received_at']) if votes else None
        if votes and (not independent(votes[-1],vote,max_seconds=NEURAL_PERCENTAGE_SECONDS)
                or not 0<(when-seen).total_seconds()<=CONFIRM_GAP_SECONDS
                or any(v['pixel_sha256']==vote['pixel_sha256'] for v in votes)
                or any(not same_character_name(v['name'],vote['name']) for v in votes)
                or any(v['level']!=vote['level'] for v in votes)):
            votes=[]
        # Keep the first vote when fast captures have not yet spanned the minimum time.
        votes=votes[:1]+votes[2:]+[vote] if len(votes)==NEURAL_PERCENTAGE_SAMPLES else votes+[vote]
        if len(votes)==NEURAL_PERCENTAGE_SAMPLES and (when-datetime.fromisoformat(votes[0]['received_at'])).total_seconds()>=NEURAL_PERCENTAGE_MIN_SECONDS:
            return vote['level'],dict(**vote,support=votes[-2],votes=votes),None,None
        carried={'agreement':prev['agreement']} if prev and prev.get('agreement') else {}
        return floor,proof,dict(**vote,votes=votes,**carried),'level_confirmation_pending'

    reason = None
    claims = [v for v in (normalized['visual_level'], (normalized.get('neural_level') or {}).get('level'),
                         (qualified or {}).get('level')) if v is not None]
    reset = None
    if floor and any(v < floor for v in claims) and store.resets_allowed(character):
        vote = reset_vote(record, normalized, claims, owner['label'], floor, rules=rules)
        if vote is None:  # Not a clean vote: held, and any chain waits for the next one.
            reason = 'level_regression'
        else:
            votes = reset_chain(pending, vote)
            span = (datetime.fromisoformat(vote['received_at']) - datetime.fromisoformat(votes[0]['received_at'])).total_seconds()
            if len(votes) >= RESET_SAMPLES and span >= RESET_MIN_SECONDS:
                # The trigger blocks lowering a floor in place; the row is replaced, as floor repair does.
                reset = dict(from_level=floor, to_level=vote['level'], received_at=votes[0]['received_at'], votes=votes)
                store.db.execute('DELETE FROM character_level_guard WHERE character_id=?', (character,))
                store.record_reset(character, floor, vote['level'], reset)
                store.set_character_job(character, None, source='ocr', evidence=[dict(reset=reset['received_at'])])
                # From the first vote at this level: the votes are restored below, and earlier ones read lower levels.
                since = next(v['received_at'] for v in votes if v['level'] == vote['level'])
                floor, proof, pending = vote['level'], dict(vote, received_at=since, basis='character_reset', votes=votes), None
            else:
                reason, pending = 'reset_confirmation_pending', dict(vote, basis='character_reset', votes=votes)
    elif floor and any(v < floor for v in claims):
        reason, pending = 'level_regression', None
    elif qualified and (floor is None or qualified['level'] > floor):
        # A confident agreement frame rides along with a same-level vote chain instead of erasing it.
        chain = pending if pending and pending.get('basis')=='named_neural_percentage' and pending['level']==qualified['level'] else None
        prior = support or (chain.get('agreement') if chain else
                            pending if pending and pending.get('basis')!='named_neural_percentage' else None)
        identity_supported=(floor is None or qualified['level']<=floor+1 or
                            same_character_name(qualified['name'], (prior or {}).get('name')) and same_character_name(qualified['name'], owner['label']))
        named_pair=bool(named_pending and prior is pending and qualified['basis']=='named_normal_level_up'
            and same_character_name(prior['name'],qualified['name']) and same_character_name(qualified['name'],owner['label']))
        if prior and prior['level'] == qualified['level'] and independent(prior, qualified,
                max_seconds=NAMED_LEVEL_UP_SECONDS if named_pair else CONFIRM_GAP_SECONDS) and identity_supported:
            floor, proof, pending = qualified['level'], {**qualified, 'support': prior}, None
        elif chain and neural_percentage:  # A confident agreement is also a chain vote.
            floor, proof, pending, reason = cast(dict(chain, agreement=qualified))
        else:
            pending, reason = (dict(chain, agreement=qualified, seen_at=qualified['received_at']) if chain else qualified), 'level_confirmation_pending'
    elif qualified:
        pending = None
    elif ((named_pending or agreement_pending) and floor is not None and pending['level']==floor+1
            and normalized['received_at'] and pending['received_at']<normalized['received_at']
            and (datetime.fromisoformat(normalized['received_at'])-datetime.fromisoformat(pending['received_at'])).total_seconds()<=confirmation_seconds
            and normalized['frame_sha256'] and not normalized['crop_suspect']
            and record.get('localization',{}).get('count')==1
            and normalized['status'] in ('diagnostic_pair','diagnostic_percentage_only','malformed_or_unavailable')
            and not normalized['candidate_invalid'] and not normalized['percentage_only_invalid']
            and (normalized.get('neural_level') or {}).get('source_complete') is not False
            and normalized['local_age_seconds'] is not None and normalized['local_age_seconds']<=15
            and not record.get('automatic_identity_risk')
            and all(v==pending['level'] for v in claims)
            and normalized['visual_level'] is None
            and (named_pending or (same_character_name((name_evidence(record, rules=rules) or {}).get('name'),owner['label'])
                and (normalized.get('neural_level') or {}).get('score',0)>=NEURAL_SEED_SCORE
                and (normalized.get('neural_level') or {}).get('preprocessing')=='neutral4'))
            and (not name_evidence(record, rules=rules) or same_character_name(name_evidence(record, rules=rules)['name'],owner['label']))
            and consistency(full_reading(normalized),pending['level'])['status']!='invalid'):
        reason='level_confirmation_pending'  # An unreadable vote neither confirms nor refreshes the original evidence.
    elif neural_percentage:
        floor,proof,pending,reason=cast(pending)
    elif keeps_votes and all(v==pending['level'] for v in claims) and normalized['received_at']:
        pending,reason=dict(pending,seen_at=normalized['received_at']),'level_confirmation_pending'
    elif floor is None and claims:
        reason, pending = 'level_unvalidated', None
    elif floor and (any(v > floor for v in claims) or
                    consistency(full_reading(normalized), floor)['status'] == 'invalid'):
        reason, pending = 'unresolved_level_change', None
    elif pending and not (pending.get('basis') == 'character_reset' and not claims):  # No level read pauses a reset.
        pending = None
    store.db.execute('''INSERT INTO character_level_guard VALUES(?,?,?,?,?)
        ON CONFLICT(character_id) DO UPDATE SET level=excluded.level,proof_json=excluded.proof_json,
        pending_json=excluded.pending_json,updated_at=excluded.updated_at''',
        (character, floor, json.dumps(proof) if proof else None, json.dumps(pending) if pending else None, utc()))
    # Only for characters with resets allowed: each release rebuilds the channel's cached history, a cost others don't need.
    if (normalized['received_at'] and floor is not None and (proof or {}).get('basis') != 'manual_admin'
            and (reset or stored is None or floor > stored) and store.resets_allowed(character)):
        release_held(store, character, 1 if reset else floor if stored is None else stored + 1, floor, normalized['received_at'], proof)
    result = deepcopy(record)
    result['level_policy'] = dict(validated_level=floor, input_sha256=fingerprint(record),
                                  reason=reason or 'within_validated_level', proof=proof)
    if reset:result['level_policy']['character_reset'] = {k: reset[k] for k in ('from_level', 'to_level', 'received_at')}
    return level_held(result, reason, floor) if reason else result


class AutonomousCharacters:
    def __init__(self, store):
        self.store, self.db = store, store.db
        self.diagnostics = Diagnostics(store)

    def append(self, run_id, record, following, configuration, *, write=None):
        """Atomic selection + session + immutable run + current baseline + durable receipt.

        write() may flush private logs before COMMIT; failures roll SQLite back. Callers
        change lane/worker state only after this method returns successfully.
        """
        event = f'{run_id}:{record["index"]}'
        digest = fingerprint(record)
        with self.store._transaction():
            receipt = self.db.execute('SELECT * FROM automatic_character_events WHERE event_id=?', (event,)).fetchone()
            if receipt:
                if receipt['fingerprint'] != digest: raise ValueError('Automatic decision ID reused with different input')
                saved = json.loads(receipt['receipt_json'])
                payload = self.db.execute('SELECT payload_json FROM diagnostic_attempts WHERE run_id=? AND attempt_index=1', (saved['run_id'],)).fetchone()
                if not payload: raise ValueError('Automatic baseline evidence expired')
                return dict(**saved, record=json.loads(payload[0]), duplicate=True)
            run = self.db.execute('SELECT * FROM diagnostic_runs WHERE run_id=?', (run_id,)).fetchone()
            if not run or not json.loads(run['configuration_json']).get('automatic_characters'):
                raise ValueError('Automatic attribution requires an opted-in run')
            duplicate = self.db.execute('SELECT payload_json FROM diagnostic_attempts WHERE run_id=? AND attempt_index=?',
                                        (run_id, record['index'])).fetchone()
            if duplicate:
                saved = json.loads(duplicate[0])
                if original(saved).get('automation_input_sha256') != digest:
                    raise ValueError('Automatic attempt ID reused with different input')
                return dict(run_id=run_id, character_id=run['character_id'], session_id=run['session_id'],
                            switched=False, record=saved, duplicate=True)
            streamer = self.db.execute('SELECT * FROM streamers WHERE id=?', (run['streamer_id'],)).fetchone()
            session = self.store._open_session(streamer['id'])
            if streamer['selected_character_id']!=run['character_id'] and run['character_id'] in self.store.invalidated_characters(streamer['id']):
                # Drain the old capture as held evidence; never let it switch the new selection back.
                self.diagnostics._append(run_id,dict(record,automation_input_sha256=digest))
                saved=json.loads(self.db.execute('SELECT payload_json FROM diagnostic_attempts WHERE run_id=? AND attempt_index=?',
                    (run_id,record['index'])).fetchone()[0])
                receipt=dict(run_id=run_id,character_id=run['character_id'],session_id=run['session_id'],switched=False)
                if write:write(receipt,saved)
                return dict(receipt,record=saved,duplicate=False)
            if not session or session['id'] != run['session_id'] or streamer['selected_character_id'] != run['character_id']:
                raise ValueError('Automatic attribution assignment changed')
            selected = self.db.execute('SELECT label FROM characters WHERE id=?', (run['character_id'],)).fetchone()[0]
            reference=record.get('character_name',{}).get('suggestion',{}).get('reference_name')
            if reference is not None and not same_character_name(reference, selected):
                raise ValueError('Character identity reference changed; restart after a rename or selection')
            login = streamer['login']
            from .automatic_adoption import state, save_state
            adopted = state(self.store, streamer['id'])
            from ..storage.streamer_roster import discovery_state, save_identity, entry
            roster = entry(self.store, login)
            rules = roster['reviewed_names'] if roster else []
            record = deepcopy(record)
            record.pop('reviewed_identity', None)  # Only the writer's current reviewed policy may supply this proof.
            resolution = reviewed_names.resolve(record.get('character_name', {}).get('evidence', {}), rules, selected=selected)
            if resolution and resolution['status']=='resolved' and not name_evidence(record, cached=True, rules=rules):
                resolution.update(status='unresolved', name=None)  # Never release holds using stale, duplicate or competing-HUD proof.
            run_revision = json.loads(run['configuration_json']).get('roster_revision')
            if resolution and run_revision is not None and run_revision != roster['revision']:
                resolution.update(status='unresolved', name=None)  # Drain an old capture without using a newly edited policy.
            if resolution:
                record['reviewed_identity'] = dict(resolution, rules=rules, revision=roster['revision'])
                name = record.setdefault('character_name', {})
                reasons = name.get('hold_reasons', [])
                if resolution['status'] != 'resolved':
                    reasons = [*reasons, 'reviewed_name_unresolved']
                elif not same_character_name(resolution['name'], selected):
                    reasons = [*reasons, 'name_mismatch']
                else:
                    reasons = [reason for reason in reasons if reason != 'name_mismatch']
                name.update(hold_reasons=list(dict.fromkeys(reasons)), reading_hold_recommended=bool(reasons))
            discovery = None if adopted else discovery_state(self.store,streamer['id'])
            adopted = adopted or discovery
            identity_scope = 'roster_identity_scope' if discovery else 'existing_adoption_id'
            identity_tag = (adopted.get('scope_id') or adopted.get('adoption_id')) if adopted else None
            previous = self.db.execute('''SELECT a.payload_json FROM diagnostic_attempts a JOIN diagnostic_runs r ON r.run_id=a.run_id
                WHERE r.streamer_id=? AND r.session_id=? ORDER BY a.id DESC LIMIT 1''',
                (streamer['id'],run['session_id'])).fetchone()
            previous = original(json.loads(previous[0])) if previous else None
            # Initial adoption cannot use pre-adoption/manual frames as identity votes.
            if adopted and not adopted['verified'] and (previous or {}).get(identity_scope) != identity_tag:
                previous = None
            current_name, prior_name = name_evidence(record, rules=rules), name_evidence(previous or {}, rules=rules)
            if resolution:
                proof = (previous or {}).get('reviewed_identity') or {}
                if proof.get('revision') != roster['revision'] or proof.get('rules') != rules or proof.get('status') != 'resolved':
                    prior_name = None  # A newly enabled/edited rule needs two new frames.
                if resolution['status'] != 'resolved':current_name = None
            switch = bool(current_name and not same_character_name(current_name['name'], selected) and prior_name
                          and same_character_name(prior_name['name'], current_name['name']) and independent(prior_name, current_name))
            summary = None
            target, target_session, target_run = run['character_id'], run['session_id'], run_id
            result = deepcopy(record)
            result['automation_input_sha256'] = digest
            if adopted:
                result[identity_scope] = identity_tag
            if switch:
                target_label = current_name['name']
                found = self.db.execute('SELECT id,label FROM characters WHERE streamer_id=? AND label=? COLLATE NOCASE ORDER BY id LIMIT 1', (streamer['id'], target_label)).fetchone()
                if found:target_label = found['label']
                count = self.db.execute('SELECT COUNT(*) FROM characters WHERE streamer_id=?', (streamer['id'],)).fetchone()[0]
                if not found and (resolution or roster and not roster['discover_characters']):
                    switch = False  # Unknown names stay held; saved characters still switch normally.
                elif not found and count >= MAX_AUTOMATIC_CHARACTERS:
                    switch = False  # Keep the existing mismatch hold; this exceptional case needs an operator.
                elif found and found[0] in self.store.invalidated_characters(streamer['id']):
                    switch = False  # An operator ruled this name out (e.g. another player's video): its frames stay held.
                else:
                    count = self.db.execute('SELECT COUNT(*) FROM diagnostic_attempts WHERE run_id=?', (run_id,)).fetchone()[0]
                    if record['index'] != count + 1: raise ValueError('Automatic switch attempt order changed')
                    when = datetime.fromisoformat(record['received_at'])
                    summary = dict(type='summary', trusted=False, attempts=count, interrupted=False,
                                   completion_reason='automatic_character_switch', next_run_id=following)
                    self.diagnostics._append(run_id, summary)
                    target = found['id'] if found else self.store.add_character(login, target_label)
                    self.store.select_character(login, target, at=when)
                    target_session = self.store.start_session(login, at=when, expected_character_id=target)
                    configuration = dict(configuration, start_reason='automatic_character_switch',
                                         previous_run_id=run_id, automatic_decision_id=event)
                    binding = self.diagnostics._begin(following, login, configuration)
                    target_run = binding['run_id']
                    result['index'] = 1
                    result['automatic_selection'] = dict(event_id=event, previous_run=run_id,
                        previous_character_id=run['character_id'], character_id=target, name=target_label,
                        previous_attempt_index=record['index'], evidence=[prior_name, current_name], visible_feed_association=True)
                    name = result['character_name']
                    name['previous_attribution_decision'] = {k: deepcopy(name.get(k)) for k in ('hold_reasons', 'identity_conflict')}
                    name.update(reading_hold_recommended=False, hold_reasons=[], identity_conflict=None,
                                tracking_action='automatic_character_switch')
            # A known mismatch remains a risk through unreadable frames and process restarts.
            observed = (resolution['name'] if resolution else result.get('character_name', {}).get('evidence', {}).get('name'))
            risk = adopted['risk'] if adopted else (previous or {}).get('automatic_identity_risk')
            if switch or current_name and same_character_name(current_name['name'], selected):
                risk = None
            elif observed and not same_character_name(observed, selected):
                risk = observed
            if resolution and resolution['status'] != 'resolved':risk = 'reviewed_name_unresolved'
            result['automatic_identity_risk'] = risk
            if risk and result.get('current'):
                name = result['character_name']
                name['reading_hold_recommended'] = True
                name['hold_reasons'] = list(dict.fromkeys(name.get('hold_reasons', []) + ['unresolved_name_mismatch']))
            confirmed_adoption = bool(adopted and not adopted['verified'] and (switch or
                current_name and prior_name and same_character_name(current_name['name'], prior_name['name']) and same_character_name(current_name['name'], selected)
                and independent(prior_name, current_name)))
            if adopted and not adopted['verified'] and not confirmed_adoption and result.get('current'):
                name = result.setdefault('character_name', {})
                name['reading_hold_recommended'] = True
                name['hold_reasons'] = list(dict.fromkeys(name.get('hold_reasons', []) +
                    ['character_discovery_pending' if discovery else 'adoption_name_confirmation_pending']))
            if selected==PLACEHOLDER_CHARACTER and not switch and result.get('current'):
                name=result.setdefault('character_name',{})
                name['reading_hold_recommended']=True
                name['hold_reasons']=list(dict.fromkeys(name.get('hold_reasons',[])+['character_discovery_pending']))
            result = identity_held(result)
            # Level proof may use the first B frame, but its EXP is never moved out of A's held run.
            support = level_evidence(previous, rules=rules) if (switch or confirmed_adoption) and previous else None
            result = guard_level(self.store, target, result, support=support, rules=rules)
            # A recreated character (opted-in reset) starts a new session, as a switch would, so cards and Pace start over.
            reset = None if switch else (result.get('level_policy') or {}).get('character_reset')
            rotated = bool(reset)
            if rotated:
                count = self.db.execute('SELECT COUNT(*) FROM diagnostic_attempts WHERE run_id=?', (run_id,)).fetchone()[0]
                if record['index'] != count + 1: raise ValueError('Character reset attempt order changed')
                when = datetime.fromisoformat(record['received_at'])
                summary = dict(type='summary', trusted=False, attempts=count, interrupted=False,
                               completion_reason='character_reset', next_run_id=following)
                self.diagnostics._append(run_id, summary)
                self.store._end(self.store._open_session(streamer['id']), utc(when), 'character_reset')
                target_session = self.store.start_session(login, at=when, expected_character_id=target)
                configuration = dict(configuration, start_reason='character_reset', previous_run_id=run_id, automatic_decision_id=event)
                target_run = self.diagnostics._begin(following, login, configuration)['run_id']
                result['index'] = 1
            self.diagnostics._append(target_run, result)
            result = json.loads(self.db.execute('SELECT payload_json FROM diagnostic_attempts WHERE run_id=? AND attempt_index=?',
                                               (target_run, result['index'])).fetchone()[0])
            # A job read counts only for the named character. The job line sits right above the name on the same panel,
            # so a cached HUD's name read qualifies here; votes for a different character still need a full frame.
            named = current_name or name_evidence(record, cached=True, rules=rules)
            if not switch and named and same_character_name(named['name'], selected):
                try:
                    confirm_job(self.store, target, result)
                except Exception as error:  # The job is a bonus: it must never stop this capture from being saved.
                    print(f'job not recorded for character {target}: {type(error).__name__}: {error}', file=sys.stderr, flush=True)
            receipt = dict(run_id=target_run, character_id=target, session_id=target_session,
                           name=target_label if switch else selected, switched=switch or rotated,
                           summary=summary, configuration=configuration if switch or rotated else None)
            if switch or rotated:  # Saved so a replayed frame returns this receipt instead of deciding again.
                receipt.update(decision=(result.get('automatic_selection') or original(result)['automatic_selection']) if switch
                               else dict(character_reset=reset), selected_at=record['received_at'])
                self.db.execute('INSERT INTO automatic_character_events VALUES(?,?,?,?,?,?,?)',
                    (event, digest, streamer['id'], target, target_run, encoded(dict(type='receipt',trusted=False,**receipt)), utc()))
            if adopted:
                adopted['started'] = True
                if confirmed_adoption:
                    adopted.update(verified=True, verification=dict(run_id=target_run, index=result['index'],
                        evidence=[prior_name, current_name]))
                adopted['risk'] = risk
                (save_identity if discovery else save_state)(self.store, streamer['id'], adopted)
            if write: write(receipt, result)
            return dict(**receipt, record=result, duplicate=False)
