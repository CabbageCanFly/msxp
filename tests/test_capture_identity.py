"""Suggestion state never selects a character; all frames here are generated."""

from datetime import datetime, timedelta, timezone
import importlib
from io import BytesIO
from pathlib import Path
import sys

from PIL import Image, PngImagePlugin
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / 'tools'))
from exp_tracker.identity.capture_identity import IdentityCapture, IdentitySuggestions
from exp_tracker.runtime.video import Frame
from tests.test_capture_performance import candidate

NOW = datetime(2026, 10, 20, tzinfo=timezone.utc)


def evidence(index, name='Alpha', status='candidate', digest=None):
    return dict(status=status, name=name, score=.99, pixel_sha256=digest or str(index),
                received_at=(NOW + timedelta(seconds=index)).isoformat(), box=[1, 2, 50, 15])


def test_stable_identity_and_repeated_switch_never_replace_initial_proposal():
    state = IdentitySuggestions('channel')
    assert state.observe(evidence(0))['proposed_name'] is None
    assert state.observe(evidence(1))['proposed_name'] == 'Alpha'
    assert state.observe(evidence(2, 'Beta'))['pending_switch'] is None
    result = state.observe(evidence(3, 'Beta'))
    assert result['proposed_name'] == 'Alpha'
    assert result['pending_switch']['name'] == 'Beta'
    assert len(result['pending_switch']['evidence']) == 2
    assert result['trusted'] is False


def test_capitalization_changes_are_one_identity_without_mismatch_holds():
    state = IdentityCapture('channel', confirmed='Alpha')
    for index, name in enumerate(['alpha', 'ALPHA', 'aLpHa']):
        result = inspect(state, index, name)
        assert result['identity_conflict'] is None
        assert not result['reading_hold_recommended']
        assert result['suggestion']['pending_switch'] is None
        assert result['suggestion']['confirmed_name'] == 'Alpha'


def test_discovery_and_real_switch_confirm_across_capitalization_changes():
    state = IdentitySuggestions('channel')
    state.observe(evidence(0, 'Alpha'))
    assert state.observe(evidence(1, 'alpha'))['proposed_name'] == 'alpha'
    state.observe(evidence(2, 'Beta'))
    pending = state.observe(evidence(3, 'BETA'))['pending_switch']
    assert pending['name'] == 'BETA' and len(pending['evidence']) == 2


def test_missing_conflicting_and_old_frames_cannot_complete_a_switch():
    state = IdentitySuggestions('channel')
    for i in range(2): state.observe(evidence(i))
    state.observe(evidence(2, 'Beta'))
    state.observe(evidence(3, None, 'unreadable_or_conflicting'))
    assert state.observe(evidence(4, 'Beta'))['pending_switch'] is None
    state.observe(evidence(5, None, 'multiple_huds'))
    assert state.observe(evidence(6, 'Beta'))['pending_switch'] is None
    assert state.observe(evidence(7, 'Beta', digest='6'))['latest_status'] == 'duplicate_frame'
    assert state.observe(evidence(4, 'Beta'))['latest_status'] == 'out_of_order'
    assert state.observe(evidence(200, 'Beta'))['pending_switch'] is None
    assert state.observe(evidence(201, 'Beta'))['pending_switch']['name'] == 'Beta'
    state.observe(evidence(202, None, 'capture_failed'))
    assert state.observe(evidence(203))['pending_switch']['name'] == 'Beta'  # One reference frame cannot clear it.


def make_frame(index, color=None, metadata=False):
    image = Image.new('RGB', (1920, 1080), color or (index, 10, 20))
    data = BytesIO()
    info = PngImagePlugin.PngInfo()
    if metadata: info.add_text('private-test', str(index))
    image.save(data, format='PNG', pnginfo=info)
    return Frame(data.getvalue(), index, 100 + index, (NOW + timedelta(seconds=index)).isoformat())


def response(name='Alpha'):
    return dict(text=name, raw=dict(txts=[name], scores=[.99]), inference_seconds=.02)


def inspect(state, index, name='Alpha', *, numbers=None, layouts=None, image_frame=None, **kwargs):
    f = image_frame or make_frame(index)
    return state.inspect(numbers or dict(current=True, candidate=None, visual_level=None), f, f.image(),
        candidate() if layouts is None else layouts, lambda crop: response(name), {1: 10000, 2: 20000},
        max_age=15, clock=lambda: 101 + index, **kwargs)


def test_canonical_pixels_not_png_encoding_establish_distinctness():
    state = IdentityCapture('channel')
    inspect(state, 0, image_frame=make_frame(0, color='black'))
    value = inspect(state, 1, image_frame=make_frame(1, color='black', metadata=True))
    assert value['suggestion']['proposed_name'] is None
    assert value['suggestion']['latest_status'] == 'duplicate_frame'


def test_bottom_edge_name_crop_still_requires_two_distinct_frames():
    state = IdentityCapture('channel')
    layouts = candidate(x=780, y=1054.5, step=100)
    first = inspect(state, 0, layouts=layouts)
    assert first['evidence']['status'] == 'candidate'
    assert first['evidence']['box'] == [652, 1064, 774, 1080]
    assert first['suggestion']['proposed_name'] is None
    duplicate = inspect(state, 1, layouts=layouts, image_frame=make_frame(1, color=(0, 10, 20)))
    assert duplicate['suggestion']['latest_status'] == 'duplicate_frame'
    assert duplicate['suggestion']['proposed_name'] is None
    second = inspect(state, 2, layouts=layouts)
    assert second['suggestion']['proposed_name'] == 'Alpha'
    assert second['suggestion']['confirming_frames'] == 2
    assert second['tracking_action'] == 'none'


def test_periodic_cadence_is_bypassed_by_existing_validator_events():
    state = IdentityCapture('channel', interval=300)
    normal = dict(current=True, candidate=[5000, 50.0], visual_level=1)
    inspect(state, 0, numbers=normal)
    inspect(state, 1, numbers=normal)  # Baseline confirmation bypasses cadence.
    assert inspect(state, 2, numbers=normal)['evidence']['status'] == 'not_due'
    drop = dict(current=True, candidate=[4000, 40.0], visual_level=1)
    value = inspect(state, 3, numbers=drop)
    assert value['evidence']['verification_reason'] == 'numeric_event'
    assert value['numeric_check']['reason'] == 'reset_loss_or_character_switch'
    assert value['suggestion']['pending_switch'] is None
    # Verification ran on the same frame and read the reference name: no ownership hold.
    assert value['verification_requested'] and not value['reading_hold_recommended']
    assert value['tracking_action'] == 'none'


@pytest.mark.parametrize('pair', [[5000, 50.0], [5100, 51.0]])
def test_switch_at_similar_exp_still_recommends_holding_before_confirmation(pair):
    state = IdentityCapture('channel')
    normal = dict(current=True, candidate=[5000, 50.0], visual_level=1)
    inspect(state, 0, numbers=normal)
    inspect(state, 1, numbers=normal)
    first = inspect(state, 2, 'Beta', numbers=dict(normal, candidate=pair))
    assert not first['numeric_check']['check_now']
    assert first['suggestion']['pending_switch'] is None
    assert first['reading_hold_recommended'] and first['hold_reasons'] == ['name_mismatch']
    second = inspect(state, 3, 'Beta', numbers=dict(normal, candidate=pair))
    assert second['suggestion']['proposed_name'] == 'Alpha'
    assert second['suggestion']['pending_switch']['name'] == 'Beta'


@pytest.mark.parametrize('pair,level,seconds,classification', [
    ([4000, 40.0], 1, 10, 'reset_loss_or_character_switch'),
    ([100, .5], 2, 10, 'possible_normal_level_up'),
    ([100, .5], 2, 300, 'possible_offstream_progression'),
    ([500, 40.0], 1, 10, 'possible_bad_ocr'),
])
def test_numeric_events_do_not_establish_identity(pair, level, seconds, classification):
    state = IdentityCapture('channel')
    state.numeric_check(dict(current=True, candidate=[9900, 99.0], visual_level=1), NOW.isoformat(),
                        {1: 10000, 2: 20000})
    result = state.numeric_check(dict(current=True, candidate=pair, visual_level=level),
                                (NOW + timedelta(seconds=seconds)).isoformat(), {1: 10000, 2: 20000})
    assert result['check_now'] and result['classification'] == classification
    assert state.suggestions.proposed is None and state.suggestions.pending_switch is None


def test_capture_failure_resets_confirmation_but_not_prior_suggestion():
    state = IdentityCapture('channel')
    inspect(state, 0)
    inspect(state, 1)
    inspect(state, 2, 'Beta')
    assert state.missing((NOW + timedelta(seconds=3)).isoformat())['proposed_name'] == 'Alpha'
    assert inspect(state, 4, 'Beta')['suggestion']['pending_switch'] is None
    # Incomplete numeric fields cannot suppress verification once identity is proposed.
    assert state.numeric_check(dict(current=True), NOW.isoformat(), {})['check_now']


def test_level_decrease_and_large_jump_use_shared_transition_reason():
    state = IdentityCapture('channel')
    state.numeric_check(dict(current=True, candidate=[10000, 50.0], visual_level=2), NOW.isoformat(),
                        {1: 10000, 2: 20000, 10: 30000})
    for level, exp, classification in [(1, 5000, 'level_decrease'), (10, 15000, 'level_change_requires_confirmation')]:
        value = state.numeric_check(dict(current=True, candidate=[exp, 50.0], visual_level=level),
                                    (NOW + timedelta(seconds=10)).isoformat(), {1: 10000, 2: 20000, 10: 30000})
        assert value['reason'] == 'level_change_requires_confirmation'
        assert value['classification'] == classification


def test_channel_state_is_isolated_and_conflicting_raw_lines_do_not_vote():
    a, b = IdentityCapture('a'), IdentityCapture('b')
    for i in range(2):
        inspect(a, i, 'Alpha')
        inspect(b, i, 'Beta')
    assert a.suggestions.proposed == 'Alpha' and b.suggestions.proposed == 'Beta'
    f = make_frame(3)
    value = a.inspect(dict(current=True), f, f.image(), candidate(),
                      lambda crop: dict(raw=dict(txts=['Alpha', 'Beta'], scores=[.99, .99])), {},
                      max_age=15, clock=lambda: 104)
    assert value['evidence']['status'] == 'unreadable_or_conflicting'
    assert value['suggestion']['confirming_frames'] == 0


def test_analyze_reuses_layout_preserves_exp_and_never_localizes_again():
    shadow = importlib.import_module('exp_tracker.runtime.capture')
    f = make_frame(0)
    calls = []
    def locator(image):
        calls.append('locate')
        return candidate()
    kwargs = dict(locator=locator, read_level=lambda crop: (1, []), clock=lambda: 101)
    ordinary = shadow.analyze(f, {1: 10000}, lambda crop: response('5000[50.00%]'), **kwargs)
    state = IdentityCapture('channel')
    named = shadow.analyze(f, {1: 10000}, lambda crop: response('5000[50.00%]'),
                           identity=state, read_name=lambda crop: response(), **kwargs)
    assert calls == ['locate', 'locate']
    assert named['character_name']['evidence']['box'] == [640, 1011, 773, 1029]
    named.pop('character_name'); named['timings'].pop('character_name_seconds')
    assert named == ordinary
    for count in (0, 2):
        value = shadow.analyze(f, {1: 10000}, lambda crop: pytest.fail('EXP on ambiguous HUD'),
            locator=lambda image: candidate() * count, clock=lambda: 101,
            identity=state, read_name=lambda crop: pytest.fail('Name on ambiguous HUD'))
        assert value['character_name']['evidence']['status'] in ('multiple_huds', 'ineligible_frame')


def test_stale_or_failed_name_preserves_exp_result():
    shadow = importlib.import_module('exp_tracker.runtime.capture')
    f = make_frame(0)
    now = [101]
    def slow(crop):
        now[0] = 130
        return response()
    result = shadow.analyze(f, {1: 10000}, lambda crop: response('5000[50.00%]'),
        locator=lambda image: candidate(), read_level=lambda crop: (1, []), clock=lambda: now[0],
        identity=IdentityCapture('channel'), read_name=slow)
    assert result['current'] and result['candidate'] == [5000, 50.0]
    assert result['character_name']['evidence']['status'] == 'stale_local_frame'
    assert result['character_name']['suggestion']['proposed_name'] is None
    def failed(crop):
        raise RuntimeError('OCR unavailable')
    result = shadow.analyze(f, {1: 10000}, lambda crop: response('5000[50.00%]'),
        locator=lambda image: candidate(), read_level=lambda crop: (1, []), clock=lambda: 101,
        identity=IdentityCapture('channel'), read_name=failed)
    assert result['current'] and result['candidate'] == [5000, 50.0]
    assert result['character_name']['evidence']['status'] == 'failed'


def test_standalone_name_mode_has_no_db_and_defaults_remain_opt_in(tmp_path):
    shadow = importlib.import_module('exp_tracker.runtime.capture')
    ordinary = shadow.parser().parse_args(['--file', 'missing.mp4', '--output', str(tmp_path / 'x')])
    assert not ordinary.character_names and ordinary.name_interval == 0 and not ordinary.resident_neural
    for source in (['--channel', 'example', '--authorized','--db','unused.db'], ['--file', 'missing.mp4', '--db', 'unused.db']):
        args = shadow.parser().parse_args(source + ['--character-names', '--output', str(tmp_path / 'x')])
        with pytest.raises(ValueError, match='requires no --db'):
            shadow.prepare(args)


@pytest.mark.parametrize('value', ['nan', '-1', '3601'])
def test_name_interval_is_bounded_before_capture(tmp_path, value):
    shadow = importlib.import_module('exp_tracker.runtime.capture')
    args = shadow.parser().parse_args(['--file', 'missing.mp4', '--character-names',
        '--name-interval', value, '--output', str(tmp_path / 'unused.jsonl')])
    with pytest.raises(ValueError, match='name_interval must be finite'):
        shadow.prepare(args)


def run(state, sequence, start=0, numbers=None):
    return [inspect(state, start + i, name, numbers=numbers) for i, name in enumerate(sequence)]


def holds(values):
    return [v['reading_hold_recommended'] for v in values]


def numbers(exp, percentage, level):
    return dict(current=True, candidate=[exp, percentage], visual_level=level)


def test_aabb_creates_pending_switch_without_selecting_it():
    values = run(IdentityCapture('channel'), ['Alpha', 'Alpha', 'Beta', 'Beta'])
    last = values[-1]
    assert holds(values) == [False, False, True, True]
    assert last['suggestion']['pending_switch']['state'] == 'pending'
    assert last['suggestion']['proposed_name'] == 'Alpha' and last['suggestion']['confirmed_name'] is None
    assert last['identity_conflict'] == dict(reference_name='Alpha', reference_source='ocr_proposed',
                                             observed_name='Beta', pending_name='Beta')
    assert last['hold_reasons'] == ['name_mismatch', 'pending_switch']


def test_aaba_false_alarm_recovers_without_suggestion():
    values = run(IdentityCapture('channel'), ['Alpha', 'Alpha', 'Beta', 'Alpha'])
    assert holds(values) == [False, False, True, False]
    assert values[2]['identity_conflict']['observed_name'] == 'Beta'
    last = values[-1]
    assert last['identity_conflict'] is None and last['suggestion']['pending_switch'] is None
    assert last['suggestion']['history'] == []


def test_abbaa_return_to_operator_confirmed_original_supersedes_pending():
    values = run(IdentityCapture('channel', confirmed='Alpha'), ['Alpha', 'Beta', 'Beta', 'Alpha', 'Alpha'])
    assert holds(values) == [False, True, True, True, False]  # One returning frame is not enough.
    last = values[-1]['suggestion']
    assert last['pending_switch'] is None and last['reference_source'] == 'operator_confirmed'
    assert [(h['name'], h['state'], h['resolved_by']) for h in last['history']] == [('Beta', 'superseded', 'Alpha')]
    assert len(last['history'][0]['evidence']) == 2  # Diagnostic evidence is preserved.


def test_abbaa_without_operator_identity_cannot_know_the_original():
    last = run(IdentityCapture('channel'), ['Alpha', 'Beta', 'Beta', 'Alpha', 'Alpha'])[-1]
    assert last['suggestion']['proposed_name'] == 'Beta'  # One Alpha frame was never evidence.
    assert last['suggestion']['pending_switch']['name'] == 'Alpha'


def test_third_name_supersedes_pending_switch():
    last = run(IdentityCapture('channel'), ['Alpha', 'Alpha', 'Beta', 'Beta', 'Gamma', 'Gamma'])[-1]['suggestion']
    assert last['pending_switch']['name'] == 'Gamma'
    assert [(h['name'], h['state'], h['resolved_by']) for h in last['history']] == [('Beta', 'superseded', 'Gamma')]


@pytest.mark.parametrize('name', ['Alpha', None])
def test_normal_level_up_requests_verification_but_never_an_identity_hold(name):
    state = IdentityCapture('channel')
    run(state, ['Alpha', 'Alpha'], numbers=numbers(9900, 99.0, 1))
    up = inspect(state, 2, name, numbers=numbers(100, .5, 2))
    assert up['numeric_check']['classification'] == 'possible_normal_level_up'
    assert up['verification_requested'] and not up['reading_hold_recommended']
    after = inspect(state, 3, name, numbers=numbers(300, 1.5, 2))
    assert after['numeric_check']['reason'] == 'same_level_gain'  # New level became the anchor.
    assert not after['verification_requested'] and not after['reading_hold_recommended']


def test_level_decrease_holds_until_the_reference_name_is_read():
    state = IdentityCapture('channel')
    run(state, ['Alpha', 'Alpha'], numbers=numbers(10000, 50.0, 2))
    for index in (2, 3):  # Unverified anomaly keeps requesting checks and holding.
        value = inspect(state, index, None, numbers=numbers(5000, 50.0, 1))
        assert value['numeric_check']['classification'] == 'level_decrease'
        assert value['verification_requested'] and value['hold_reasons'] == ['unverified_numeric_anomaly']
    value = inspect(state, 4, 'Beta', numbers=numbers(5000, 50.0, 1))
    assert value['hold_reasons'] == ['name_mismatch', 'unverified_numeric_anomaly']
    value = inspect(state, 5, 'Alpha', numbers=numbers(5000, 50.0, 1))
    assert value['verification_requested'] and not value['reading_hold_recommended']
    assert value['identity_conflict'] is None


@pytest.mark.parametrize('pair,level,seconds,hold', [
    ([4000, 40.0], 1, 2, True),      # Same-level loss could be another character.
    ([500, 40.0], 1, 2, False),      # Arithmetic contradiction is EXP validity, not ownership.
    ([100, .5], 2, 300, True),       # Progression across a gap could be another character.
])
def test_other_numeric_anomalies_separate_ownership_from_exp_validity(pair, level, seconds, hold):
    state = IdentityCapture('channel')
    run(state, ['Alpha', 'Alpha'], numbers=numbers(5000, 50.0, 1))
    value = inspect(state, 1 + seconds, None, numbers=numbers(pair[0], pair[1], level))
    assert value['verification_requested'] and value['reading_hold_recommended'] is hold


def test_missing_stale_and_duplicate_evidence_never_clear_a_pending_hold():
    state = IdentityCapture('channel')
    run(state, ['Alpha', 'Alpha', 'Beta', 'Beta'])
    for index in (10, 700, 2000):
        assert inspect(state, index, None)['hold_reasons'] == ['pending_switch']
    assert state.missing((NOW + timedelta(seconds=2001)).isoformat())['pending_switch']['state'] == 'pending'
    assert inspect(state, 2002, layouts=candidate() * 2)['hold_reasons'] == ['pending_switch']
    f = make_frame(2003)
    stale = state.inspect(dict(current=True), f, f.image(), candidate(), lambda crop: response(), {},
                          max_age=15, clock=lambda: 2200)
    assert stale['evidence']['status'] == 'stale_local_frame' and stale['reading_hold_recommended']
    inspect(state, 2004, 'Beta', image_frame=make_frame(2004, color='black'))
    duplicate = inspect(state, 2005, 'Beta', image_frame=make_frame(2005, color='black'))
    assert duplicate['suggestion']['latest_status'] == 'duplicate_frame'
    assert duplicate['suggestion']['pending_switch']['evidence'][0]['received_at'] == make_frame(2).received_at
    assert duplicate['hold_reasons'] == ['name_mismatch', 'pending_switch']


def test_pending_switch_expires_only_after_time_and_a_reference_sighting():
    state = IdentitySuggestions('channel')
    for i, name in enumerate(['Alpha', 'Alpha', 'Beta', 'Beta']):
        state.observe(evidence(i, name))
    state.observe(evidence(100))  # Single Alpha sighting, not a two-frame return.
    assert state.observe(evidence(602, None, 'unreadable_or_conflicting'))['pending_switch']['state'] == 'pending'
    value = state.observe(evidence(603, None, 'unreadable_or_conflicting'))
    assert value['pending_switch'] is None
    assert [(h['state'], h['resolved_by']) for h in value['history']] == [('expired', 'reference_seen_without_pending_name')]
    # A later Beta switch stays pending however long names are unavailable, until Alpha is seen again.
    for i in (700, 701, 1400):
        state.observe(evidence(i, 'Beta'))
    assert state.observe(evidence(5000, None, 'unreadable_or_conflicting'))['pending_switch']['state'] == 'pending'


def test_operator_dismissal_requires_new_evidence_and_keeps_mismatch_holds():
    state = IdentityCapture('channel')
    run(state, ['Alpha', 'Alpha', 'Beta', 'Beta'])
    state.suggestions.dismiss((NOW + timedelta(seconds=4)).isoformat())
    value = inspect(state, 5, 'Beta')
    assert value['suggestion']['pending_switch'] is None
    assert value['suggestion']['history'][0]['state'] == 'dismissed'
    assert value['hold_reasons'] == ['name_mismatch']  # Dismissal never authorizes Beta readings for Alpha.
    assert inspect(state, 6, 'Beta')['suggestion']['pending_switch']['created_at'] == make_frame(6).received_at


def test_ocr_agreement_never_confirms_and_operator_selection_starts_new_baseline():
    state = IdentityCapture('channel', confirmed='Alpha')
    run(state, ['Alpha', 'Beta', 'Beta', 'Beta'], numbers=numbers(5000, 50.0, 1))
    assert state.suggestions.confirmed == 'Alpha'
    state.select('Beta', (NOW + timedelta(seconds=4)).isoformat())
    value = inspect(state, 5, 'Beta', numbers=numbers(9000, 90.0, 1))
    assert value['suggestion']['history'][0]['state'] == 'confirmed'
    assert value['suggestion']['confirmed_name'] == 'Beta' and value['suggestion']['proposed_name'] is None
    assert value['numeric_check']['reason'] == 'first_observation'  # Never compared with Alpha's EXP.
    assert not value['reading_hold_recommended']


def test_multiple_channels_keep_independent_lifecycles():
    a, b = IdentityCapture('a'), IdentityCapture('b', confirmed='Beta')
    for i, (x, y) in enumerate([('Alpha', 'Beta'), ('Alpha', 'Beta'), ('Beta', 'Beta'), ('Beta', 'Alpha')]):
        va, vb = inspect(a, i, x), inspect(b, i, y)
    assert va['suggestion']['pending_switch']['name'] == 'Beta' and vb['suggestion']['pending_switch'] is None
    assert va['hold_reasons'] == ['name_mismatch', 'pending_switch'] and vb['hold_reasons'] == ['name_mismatch']
    a.suggestions.dismiss(NOW.isoformat())
    assert not b.suggestions.history and a.suggestions.history[0]['state'] == 'dismissed'


def test_live_identity_cleans_job_remnants_but_keeps_name_pixels_and_source_box(monkeypatch):
    identity=importlib.import_module('exp_tracker.identity.capture_identity')
    monkeypatch.setattr(identity,'name_region',lambda *_:dict(box=[0,0,80,25]))
    state=IdentityCapture('channel',confirmed='Alpha');state.job=state.job_seen='Cleric'
    image=Image.new('RGB',(1920,1080),(40,50,60));image.putpixel((50,0),(230,230,230));image.putpixel((20,5),(210,210,210))
    data=BytesIO();image.save(data,'PNG');frame=Frame(data.getvalue(),0,100,NOW.isoformat());calls=[]
    def read(crop):
        calls.append(crop.size)
        assert crop.getpixel((50,0))==(40,50,60) and crop.getpixel((20,5))==(210,210,210)
        return response('Alpha')
    value=state.inspect(dict(current=True,candidate=None,visual_level=None),frame,image,candidate(),read,{},max_age=15,clock=lambda:101)
    assert calls==[(80,25)] and value['evidence']['box']==[0,0,80,25]
    assert value['evidence']['name']=='Alpha' and not value['reading_hold_recommended']
    assert image.getpixel((50,0))==(230,230,230)


def test_known_name_second_look_keeps_original_pixels_after_cleaned_first_read(monkeypatch):
    identity=importlib.import_module('exp_tracker.identity.capture_identity')
    monkeypatch.setattr(identity,'name_region',lambda *_:dict(box=[0,0,80,25]))
    state=IdentityCapture('channel',confirmed='Alpha');state.job=state.job_seen='Cleric'
    image=Image.new('RGB',(1920,1080),(40,50,60));image.putpixel((50,0),(230,230,230))
    data=BytesIO();image.save(data,'PNG');frame=Frame(data.getvalue(),0,100,NOW.isoformat());calls=[]
    def read(crop):
        calls.append(crop.size)
        if len(calls)==1:
            assert crop.getpixel((50,0))==(40,50,60)
            return response('Alpna')
        assert crop.getpixel((56,6))==(230,230,230)
        return response('Alpha')
    value=state.inspect(dict(current=True,candidate=None,visual_level=None),frame,image,candidate(),read,{},max_age=15,clock=lambda:101)
    assert len(calls)==2 and value['evidence']['first_read']['text']=='Alpna'
    assert value['evidence']['name']=='Alpha' and not value['reading_hold_recommended']


@pytest.mark.parametrize('second,used', [('Kayvenmoor', True), ('Kaymenmoor', False)])
def test_second_look_may_only_confirm_the_current_character(second, used):
    """Live Streamer_J: touching "yv" read as "w"; a padded second look reads the confirmed name."""
    state = IdentityCapture('channel', confirmed='Kayvenmoor'); sizes = []
    state.job = state.job_seen = 'Cleric'  # Known job, level unknown: no job read on this frame.
    def read(crop):
        sizes.append(crop.size)
        return response('Kaywenmoor' if len(sizes) == 1 else second)
    f = make_frame(0)
    value = state.inspect(dict(current=True, candidate=None, visual_level=None), f, f.image(), candidate(), read,
                          {1: 10000, 2: 20000}, max_age=15, clock=lambda: 101)
    assert len(sizes) == (2 if used else 3) and sizes[1] == (sizes[0][0] + 9, sizes[0][1] + 12)
    assert value['evidence']['name'] == ('Kayvenmoor' if used else 'Kaywenmoor')
    assert value['evidence']['raw']['raw']['txts'] == [value['evidence']['name']]
    assert ('first_read' in value['evidence']) is used and value['hold_reasons'] == ([] if used else ['name_mismatch'])


@pytest.mark.parametrize('retry,score,used', [('Alpha', .99, True), ('Alpha', .89, False), ('Beta', .99, False), ('failed', .99, False)])
def test_known_name_anchor_rounding_retry_only_confirms_strong_exact_reference(monkeypatch,retry,score,used):
    identity=importlib.import_module('exp_tracker.identity.capture_identity')
    monkeypatch.setattr(identity,'name_region',lambda *_:dict(box=[10,10,90,35]))
    state=IdentityCapture('channel',confirmed='Alpha');state.job=state.job_seen='Cleric'
    image=Image.new('RGB',(1920,1080),(40,50,60));image.putpixel((20,9),(200,210,220))
    f=make_frame(0);calls=[]
    def read(crop):
        calls.append(crop)
        if len(calls)<3:return response('Alpna')
        assert crop.size==(89,38) and crop.getpixel((16,6))==(200,210,220)
        if retry=='failed':raise RuntimeError('optional OCR failed')
        result=response(retry)
        result['raw']['scores']=[score]
        return result
    value=state.inspect(dict(current=True,candidate=None,visual_level=None),f,image,candidate(),read,{},max_age=15,clock=lambda:101)
    assert len(calls)==3 and value['evidence']['box']==[10,10,90,35]
    assert value['evidence']['name']==('Alpha' if used else 'Alpna')
    assert value['hold_reasons']==([] if used else ['name_mismatch'])


@pytest.mark.parametrize('height,binary,plain,expected,calls', [
    (17, ('Charlax', .94), ('Chartax', .999), 'Chartax', 2),  # Live: thresholding erased the "t" bar.
    (17, ('Charrx3', .97), ('Charnx3', .96), 'Charrx3', 2),  # Less confident antialiased read loses.
    (17, ('CharF', .995), ('CharE', .999), 'CharF', 1),  # A strong thresholded read is not rechecked.
    (17, ('CharF', .984), ('CharF', .999), 'CharF', 2),
    (17, ('Charlax', .94), ('Char$tax', .999), 'Charlax', 2),  # An invalid name never replaces it.
    (25, ('Charlax', .94), ('Chartax', .999), 'Charlax', 1),  # Larger crops keep antialiasing already.
])
def test_weak_small_name_read_rechecks_antialiased_crop(monkeypatch,height,binary,plain,expected,calls):
    identity=importlib.import_module('exp_tracker.identity.capture_identity')
    monkeypatch.setattr(identity,'name_region',lambda *_:dict(box=[0,0,80,height]))
    state=IdentityCapture('channel');state.job=state.job_seen='Cleric'
    image=Image.new('RGB',(1920,1080),(40,50,60));image.putpixel((20,5),(120,120,120))
    frame=make_frame(0);seen=[]
    def read(crop):
        seen.append(crop.getpixel((20,5)))
        name,score=binary if len(seen)==1 else plain
        evidence=response(name);evidence['raw']['scores']=[score];return evidence
    value=state.inspect(dict(current=True,candidate=None,visual_level=None),frame,image,candidate(),read,{},max_age=15,clock=lambda:101)
    evidence=value['evidence']
    assert len(seen)==calls and seen[1:]==[(120,120,120)][:calls-1]  # The recheck keeps the gray stroke.
    assert evidence['name']==expected and evidence['raw']['raw']['txts']==[expected]
    assert (evidence.get('repair')=='antialiased')==(evidence['score']==plain[1])


@pytest.mark.parametrize('padded,binary,score,expected', [
    ('CharYY', 'CharYY', .96, 'CharYY'),
    ('CharYY', 'CharYZ', .99, 'CharY'),
    ('CharYY', 'CharYY', .89, 'CharY'),
    ('CharYZ', 'CharYZ', .99, 'CharY'),
])
def test_final_double_letter_needs_agreement_on_two_crop_variants(monkeypatch,padded,binary,score,expected):
    identity=importlib.import_module('exp_tracker.identity.capture_identity')
    monkeypatch.setattr(identity,'name_region',lambda *_:dict(box=[0,0,80,25]))
    state=IdentityCapture('channel',confirmed='CharW');state.job=state.job_seen='Cleric'
    image=Image.new('RGB',(1920,1080),(40,50,60));image.putpixel((20,5),(210,210,210))
    frame=make_frame(0);calls=[]
    def read(crop):
        calls.append(crop.size)
        if len(calls)<4:return response('CharY' if len(calls)==1 else padded)
        assert crop.getpixel((20,5))==(255,255,255) and crop.getpixel((0,10))==(0,0,0)
        evidence=response(binary);evidence['raw']['scores']=[score];return evidence
    value=state.inspect(dict(current=True,candidate=None,visual_level=None),frame,image,candidate(),read,{},max_age=15,clock=lambda:101)
    evidence=value['evidence']
    assert len(calls)==(4 if padded=='CharYY' else 3)
    assert evidence['name']==expected and evidence['raw']['raw']['txts']==[expected]
    assert ('first_read' in evidence)==(expected=='CharYY')
    assert value['reading_hold_recommended']  # The writer still needs a second frame before switching.


@pytest.mark.parametrize('plain,binary,score,expected', [
    ('CharWve', 'Charwve', .95, 'CharWe'),
    ('CharWve', 'Charvve', .95, 'CharWe'),
    ('CharWve', 'CharWie', .95, None),
    ('CharWve', 'Charwve', .85, None),
    ('Charvve', 'CharXe', .99, None),
    ('CharXve', 'CharWe', .99, 'CharXve'),
])
def test_split_w_confirms_only_the_current_name_with_binary_agreement(monkeypatch,plain,binary,score,expected):
    identity=importlib.import_module('exp_tracker.identity.capture_identity')
    monkeypatch.setattr(identity,'name_region',lambda *_:dict(box=[0,0,80,25]))
    state=IdentityCapture('channel',confirmed='CharWe');state.job=state.job_seen='Cleric'
    frame=make_frame(0);calls=[]
    def read(crop):
        calls.append(crop.size)
        if len(calls)==1:return response(plain)
        if len(calls)<4:return response('Charive')
        evidence=response(binary);evidence['raw']['scores']=[score];return evidence
    value=state.inspect(dict(current=True,candidate=None,visual_level=None),frame,frame.image(),candidate(),read,{},max_age=15,clock=lambda:101)
    evidence=value['evidence']
    assert len(calls)==(3 if plain=='CharXve' else 4)
    assert evidence['name']==expected and (evidence.get('repair')=='split_w')==(expected=='CharWe')
    # Uncorroborated, a split W is neutral: no vote for another name and no mismatch hold.
    assert ('split_w_read' in evidence)==(expected is None)
    assert value['hold_reasons']==(['name_mismatch'] if expected=='CharXve' else [])
    if expected is None:assert evidence['status']=='unreadable_or_conflicting' and not state.suggestions.streak


@pytest.mark.parametrize('known,expected,calls', [
    (('CharWe',), 'CharWe', 4),  # Live Streamer_A: back on a saved W name while another character is selected.
    ((), 'CharWve', 3),  # An unsaved name still never gets the repair.
    (('CharXe',), 'CharWve', 3),
])
def test_split_w_may_spell_another_saved_name(monkeypatch,known,expected,calls):
    identity=importlib.import_module('exp_tracker.identity.capture_identity')
    monkeypatch.setattr(identity,'name_region',lambda *_:dict(box=[0,0,80,25]))
    state=IdentityCapture('channel',confirmed='CharA',known=known);state.job=state.job_seen='Cleric'
    frame=make_frame(0);seen=[]
    def read(crop):
        seen.append(crop.size)
        return response('CharWve' if len(seen)==1 else 'Charive' if len(seen)<4 else 'Charwve')
    value=state.inspect(dict(current=True,candidate=None,visual_level=None),frame,frame.image(),candidate(),read,{},max_age=15,clock=lambda:101)
    evidence=value['evidence']
    assert evidence['name']==expected and len(seen)==calls and (evidence.get('repair')=='split_w')==(expected=='CharWe')
    assert value['hold_reasons']==['name_mismatch'] and state.suggestions.streak[-1]['name']==expected


@pytest.mark.parametrize('reference,known,plain,expected', [
    ('CharA', ('CharA', 'CharWe', 'CharVVe'), 'CharVVe', None),  # Pixel-identical saved names: an operator decides.
    ('CharWe', ('CharWe', 'CharVVe'), 'CharWe', None),
    ('CharWe', ('CharWe',), 'CharWe', 'CharWe'),  # The selected name is also in the saved list: not a look-alike.
    ('CharA', ('CharA', 'CharWe', 'CharB'), 'CharB', 'CharB'),
])
def test_look_alike_saved_names_neither_confirm_nor_vote(reference,known,plain,expected):
    state=IdentityCapture('channel',confirmed=reference,known=known);state.job=state.job_seen='Cleric'
    frame=make_frame(0)
    value=state.inspect(dict(current=True,candidate=None,visual_level=None),frame,frame.image(),candidate(),
                        lambda crop:response(plain),{},max_age=15,clock=lambda:101)
    evidence=value['evidence']
    assert evidence['name']==expected and ('look_alike_read' in evidence)==(expected is None)
    if expected is None:assert evidence['status']=='unreadable_or_conflicting' and not state.suggestions.streak


@pytest.mark.parametrize('reference,plain,second,name,calls', [
    ('CharAI', 'CharAI', 'CharA', 'CharA', 4),  # Live Streamer_A: the misread itself became the reference.
    (None, 'CharA!', 'CharA', 'CharA', 2),
    (None, 'CharB1I', 'CharB1', 'CharB1', 2),
    ('CharA', 'CharA-I', 'CharA', 'CharA', 2),
    (None, 'CharAI', 'CharAI', 'CharAI', 2),  # A real final I survives the trimmed edge.
    (None, 'CharAI', 'CharB', 'CharAI', 2),  # Only exactly the remaining spelling may replace it.
    (None, 'Daniel', 'Danie', 'Daniel', 1),  # A final l or 1 takes no edge check at all.
])
def test_panel_divider_read_as_a_final_letter_is_trimmed(reference, plain, second, name, calls):
    state = IdentityCapture('channel', confirmed=reference); seen = []
    state.job = state.job_seen = 'Cleric'
    def read(crop):
        seen.append(crop.size)
        return response(plain if len(seen) == 1 else second)
    f = make_frame(0)
    evidence = state.inspect(dict(current=True, candidate=None, visual_level=None), f, f.image(), candidate(), read,
                             {1: 10000, 2: 20000}, max_age=15, clock=lambda: 101)['evidence']
    assert evidence['name'] == name and len(seen) == calls
    assert (evidence.get('repair') == 'panel_edge') is (name != plain)
    assert evidence['raw']['raw']['txts'] == [name] or name == plain


def test_matching_reads_and_unconfirmed_channels_take_no_second_look():
    for state, name in ((IdentityCapture('channel', confirmed='Alpha'), 'Alpha'), (IdentityCapture('channel'), 'Beta'),
                        (IdentityCapture('channel', confirmed='Alpha', known=('Alpha', 'Beta')), 'Beta')):  # A strong saved read stays.
        calls = []; state.job = state.job_seen = 'Cleric'  # No job read either.
        f = make_frame(0)
        state.inspect(dict(current=True, candidate=None, visual_level=None), f, f.image(), candidate(),
                      lambda crop: calls.append(crop) or response(name), {1: 10000, 2: 20000}, max_age=15, clock=lambda: 101)
        assert len(calls) == 1


def test_job_line_sits_directly_above_the_name_line():
    from exp_tracker.ocr.name_ocr import job_region
    layout = candidate(x=780, y=1054.5, step=100)[0]
    assert job_region(layout, (1920, 1080)) == [652, 1048, 774, 1064]  # Name: [652, 1064, 774, 1080].


def test_job_reads_agree_twice_and_only_move_up_a_tier():
    state, image, layout = IdentityCapture('channel'), make_frame(0).image(), candidate()[0]
    def read(text):
        return state.read_job(image, layout, lambda crop: response(text), now)
    now = 0
    assert state.job_due(now) and read('Magiclan')['job'] == 'Magician' and state.job is None  # One read is not enough.
    now = 20; assert state.job_due(now); read('Magician'); assert state.job == 'Magician'
    state.level = 29; assert not state.job_due(40)  # Below the second-job level: not read.
    state.level = 31
    now = 60; assert state.job_due(now); assert read('Cleric')['tier'] == 2 and state.job == 'Magician'
    now = 80; assert state.job_due(now); read('Cleric'); assert state.job == 'Cleric'
    assert not state.job_due(100)  # No further job in Classic yet.
    for now in (20_000, 20_060):read('Beginner')
    assert state.job == 'Cleric'  # A lower tier is a misread, never a demotion.
    assert read('Alpha') == dict(status='unrecognized', job=None, tier=None, text='Alpha', score=.99, box=job_region_box(layout))
    state.select('Other', NOW.isoformat()); assert state.job is None and state.level is None and state.job_due(0)
    state.job = state.job_seen = 'Cleric'; state.level = 5
    assert state.job_due(30_000) and state.job is None  # Below Cleric's levels: recreated (opted-in reset), read again.


def scheduled(state, start, end, step=20):
    """Times at which a capture every `step` seconds reads the job."""
    times = []
    for now in range(start, end, step):
        if state.job_due(now):
            state.job_checked = now; times.append(now)
    return times


@pytest.mark.parametrize('job,level', [('Beginner', 10), ('Magician', 30)])
def test_job_checks_follow_the_window_after_a_stream_start_then_slow_down(job, level):
    state = IdentityCapture('channel'); state.job = state.job_seen = job; state.level = level
    hour = 3600
    assert len(scheduled(state, 0, hour)) == hour // 20  # Every capture for an hour after the stream starts.
    later = scheduled(state, hour, 4 * hour)
    assert {b - a for a, b in zip(later, later[1:])} == {100}  # Every 5 captures (90 s) for three hours.
    after = scheduled(state, 4 * hour, 5 * hour)
    assert {b - a for a, b in zip(after, after[1:])} == {120}  # Then every 2 minutes, for good.


def test_a_level_up_or_a_new_stream_restarts_the_hour_of_job_checks():
    state = IdentityCapture('channel'); state.job = state.job_seen = 'Magician'; state.level = 30
    scheduled(state, 0, 5 * 3600)
    state.level = 31  # The writer saw a level-up.
    assert len(scheduled(state, 5 * 3600, 6 * 3600)) == 180
    assert len(scheduled(state, 6 * 3600, 7 * 3600)) < 40
    # Offline for 30 minutes or more, then a new stream at the same level (Lv 30 last night, live again today).
    assert len(scheduled(state, 7 * 3600 + 1800, 8 * 3600 + 1800)) == 180
    # A short gap (a scene change) is the same stream.
    scheduled(state, 9 * 3600, 10 * 3600)
    assert len(scheduled(state, 10 * 3600 + 600, 11 * 3600 + 600)) < 40


def test_a_permanent_beginner_is_checked_every_ten_minutes_without_windows():
    state = IdentityCapture('channel'); state.job = state.job_seen = 'Beginner'; state.level = 13
    times = scheduled(state, 0, 3600)
    assert {b - a for a, b in zip(times, times[1:])} == {600}
    state.level = 14  # A level-up starts no window for a Beginner who stays one.
    assert len(scheduled(state, 3600, 7200)) == 6
    state.level = 12; state.select('Alpha', NOW.isoformat()); state.level = 12
    state.job = state.job_seen = 'Beginner'
    assert len(scheduled(state, 0, 3600)) == 180  # Lv 12 can still take first job: the full window.


def test_a_misread_frame_level_never_resets_the_job():
    """Live: a Lv 91 character's level read as "1" made it forget its job and re-read it every minute."""
    state = IdentityCapture('channel', confirmed='Alpha'); state.job = state.job_seen = 'Spearman'; state.level = 91
    seen = []
    frame = make_frame(0)
    def read(crop):
        seen.append(crop.size); return response('Alpha')
    state.inspect(dict(current=True, visual_level=1), frame, frame.image(), candidate(), read, {}, max_age=15, clock=lambda: 101)
    assert state.job == 'Spearman' and len(seen) == 1  # Name only: no job line read.


def test_a_cached_hud_reads_the_job_without_asking_for_a_full_frame():
    from exp_tracker.runtime.capture import identity_doubt
    state = IdentityCapture('channel', confirmed='Alpha'); state.job = state.job_seen = 'Beginner'; state.level = 10
    seen = []
    frame = make_frame(0)
    def read(crop):
        seen.append(crop.size); return response('Rogue' if len(seen) == 2 else 'Alpha')
    value = state.inspect(dict(current=True, visual_level=10), frame, frame.image(), [dict(candidate()[0], search='cached_region')],
                          read, {}, max_age=15, clock=lambda: 101)
    assert len(seen) == 2 and value['evidence']['job']['job'] == 'Rogue' and not identity_doubt(value)


def test_a_failed_job_read_keeps_the_name_read():
    state, reads = IdentityCapture('channel'), []
    def read(crop):
        reads.append(crop.size)
        if len(reads) == 2:raise RuntimeError('worker stopped')  # The second crop is the job line.
        return response('Alpha')
    f = make_frame(0)
    value = state.inspect(dict(current=True, candidate=None, visual_level=None), f, f.image(), candidate(), read,
                          {1: 10000, 2: 20000}, max_age=15, clock=lambda: 101)
    assert len(reads) == 2 and value['evidence']['status'] == 'candidate' and value['evidence']['name'] == 'Alpha'
    assert value['evidence']['job'] == dict(status='failed', error='RuntimeError')


def job_region_box(layout):
    from exp_tracker.ocr.name_ocr import job_region
    return job_region(layout, (1920, 1080))


def near_miss_state(known=()):
    state = IdentityCapture('channel', confirmed='CharTee', known=known, interval=0)
    normal = dict(current=True, candidate=[5000, 50.0], visual_level=1)
    inspect(state, 0, 'CharTee', numbers=normal)
    inspect(state, 1, 'CharTee', numbers=dict(normal, candidate=[5010, 50.1]))
    state.job = state.job_seen = 'Cleric'  # After the Lv. 1 frames, which would clear a job above their level.
    return state


@pytest.mark.parametrize('readable', [True, False])  # Real misreads mostly come on frames whose numbers are unreadable too.
def test_a_one_letter_misread_of_the_tracked_name_neither_votes_nor_holds(readable):
    """CharFee read for CharTee: no duplicate character, no switch, the reading still counts."""
    state = near_miss_state()
    for index, exp in ((2, 5020), (3, 5030)):
        numbers = dict(current=True, candidate=[exp, exp / 100] if readable else None, visual_level=1 if readable else None)
        value = inspect(state, index, 'CharFee', numbers=numbers)
        evidence = value['evidence']
        assert evidence['name'] is None and evidence['near_miss_read']['name'] == 'CharFee'
        assert evidence['status'] == 'unreadable_or_conflicting' and not value['reading_hold_recommended']
        assert value['suggestion']['pending_switch'] is None


@pytest.mark.parametrize('known,numbers,job', [
    (('CharFee',), dict(current=True, candidate=[5020, 50.2], visual_level=1), None),  # A saved character: a real choice.
    ((), dict(current=True, candidate=[200, 1.0], visual_level=2), None),               # The level changed: not carrying on.
    ((), dict(current=True, candidate=[5020, 50.2], visual_level=1), 'Rogue'),           # Its job differs from the tracked one.
])
def test_a_near_name_still_counts_when_anything_else_disagrees(known, numbers, job):
    state = near_miss_state(known)
    if job:
        state.job_due = lambda *_: True
        state.read_job = lambda *_: dict(status='candidate', job=job)
    value = inspect(state, 2, 'CharFee', numbers=numbers)
    assert value['evidence']['name'] == 'CharFee' and 'near_miss_read' not in value['evidence']
    assert 'name_mismatch' in value['hold_reasons']


def test_one_letter_off():
    from exp_tracker.ocr.models import one_letter_off
    assert [one_letter_off('CharTee', n) for n in ('CharFee', 'charfee', 'CharTees', 'CharTe', 'CharTee', 'ChorFee', 'CharB')] == [
        True, True, True, True, False, False, False]
    assert one_letter_off('CharA', 'harA') and one_letter_off('CharA1', 'CharA2') and not one_letter_off(None, 'harA')


def test_a_misread_saved_name_gives_way_to_the_spelling_read_more_often():
    """The tracked name is itself the misread (CharFee): the real spelling keeps voting and wins the switch."""
    state = IdentityCapture('channel', confirmed='CharFee', interval=0)
    state.job = state.job_seen = 'Cleric'
    values = [inspect(state, index, 'CharTee') for index in range(3)]
    assert all(v['evidence']['name'] == 'CharTee' and 'near_miss_read' not in v['evidence'] for v in values)
    assert values[-1]['suggestion']['pending_switch']['name'] == 'CharTee'


def status_name(height=26, tail=False, baseline=17, border=False):
    """A dark crop with letter strokes ending at baseline; tail adds 3 rows under one stroke, like a "y"."""
    crop = Image.new('RGB', (186, height), (40, 50, 60))
    if border:crop.paste((230, 230, 230), (0, height - 1, 186, height))
    for x in range(6, 60, 6):
        for y in range(5, baseline + 1):crop.putpixel((x, y), (230, 230, 230)); crop.putpixel((x + 1, y), (230, 230, 230))
    for y in range(baseline + 1, baseline + 4 if tail else baseline + 1):crop.putpixel((30, y), (230, 230, 230))
    return crop


@pytest.mark.parametrize('crop,text,spelled', [
    (status_name(), 'CharyN', 'CharvN'),  # Live: no tail under the "y" in "CharvN".
    (status_name(tail=True), 'CharyN', None),  # A real y keeps its spelling.
    (status_name(height=17, baseline=11), 'CharyN', None),  # Small text: a 1-row tail is not reliable evidence.
    (status_name(baseline=23), 'CharyN', None),  # The crop ends where a tail would be.
    (status_name(border=True), 'CharyN', 'CharvN'),  # Live: a crop a pixel low includes the panel's bottom border.
    (status_name(), 'CharvN', None),
    (status_name(), 'CharYN', None),  # Capital Y has no tail either.
])
def test_a_y_without_its_tail_is_a_v(crop, text, spelled):
    from exp_tracker.ocr.name_ocr import untailed_y
    assert untailed_y(crop, text) == spelled


def test_untailed_y_read_confirms_the_v_spelling_without_a_retry(monkeypatch):
    identity = importlib.import_module('exp_tracker.identity.capture_identity')
    monkeypatch.setattr(identity, 'name_region', lambda *_: dict(box=[10, 10, 196, 36]))
    image = Image.new('RGB', (1920, 1080), (40, 50, 60)); image.paste(status_name(), (10, 10))
    state = IdentityCapture('channel', confirmed='Chav'); state.job = state.job_seen = 'Cleric'; calls = []
    value = state.inspect(dict(current=True, candidate=None, visual_level=None), make_frame(0), image, candidate(),
                          lambda crop: calls.append(crop) or response('Chay'), {}, max_age=15, clock=lambda: 101)
    assert len(calls) == 1 and value['evidence']['name'] == 'Chav' and value['hold_reasons'] == []
    assert value['evidence']['repair'] == 'untailed_y' and value['evidence']['first_read']['text'] == 'Chay'


@pytest.mark.parametrize('step,read,known,expected', [
    (76, 'JharA', ('IharA', 'Other'), 'IharA'),   # The thin first letter read as another one,
    (76, 'harAB', ('IharAB', 'Other'), 'IharAB'),  # or lost.
    (76, 'IharA', ('IharA', 'Other'), 'IharA'),
    (76, 'JharA', ('IharA', 'lharA'), 'JharA'),   # Two saved names fit: no guess.
    (76, 'JhorA', ('IharA', 'Other'), 'JhorA'),   # Two letters off.
    (76, '1h4rO', ('IharO', 'Other'), 'IharO'),   # Letters read as the digits they look like.
    (76, '1h4rO', ('IharO', 'lharO'), '1h4rO'),   # Two saved names fit: no guess.
    (100, '1h4rO', ('IharO', 'Other'), '1h4rO'),
    (100, 'JharA', ('IharA', 'Other'), 'JharA'),  # Ordinary HUD sizes keep the read as it is.
])
def test_only_a_tiny_hud_read_one_letter_off_a_single_saved_name_is_that_name(step, read, known, expected):
    state = IdentityCapture('channel', confirmed='Tracked', known=known, interval=0)
    evidence = inspect(state, 0, read, layouts=candidate(x=780, y=1000, step=step))['evidence']
    assert evidence['name'] == expected
    assert (evidence.get('repair') == 'saved_spelling') is (step < 90 and expected in known)


def test_tiny_hud_misreads_of_a_saved_character_agree_on_one_switch():
    """Live: the first letter changed from frame to frame, so no two reads ever agreed and every reading was held."""
    state = IdentityCapture('channel', confirmed='Tracked', known=('IharA',), interval=0)
    layouts = candidate(x=780, y=1000, step=76)
    values = [inspect(state, index, name, layouts=layouts) for index, name in enumerate(('JharA', 'lharA'))]
    assert values[-1]['suggestion']['pending_switch']['name'] == 'IharA'


@pytest.mark.parametrize('step,expected', [(76, 'IharA'), (100, '1hm8i')])
def test_a_tiny_hud_name_cut_off_at_the_bottom_is_read_one_row_lower(step, expected):
    """Live: the crop's bottom edge rounded a row too high, and the garbled reads held every reading."""
    state = IdentityCapture('channel', confirmed='IharA', interval=0)
    layouts, f = candidate(x=780, y=1000, step=step), make_frame(0)
    image = Image.new('RGB', (1920, 1080), 'black')
    from exp_tracker.ocr.name_ocr import name_region
    left, top, right, bottom = name_region(layouts[0], image.size)['box']
    image.paste((100, 100, 100), (left, bottom, right, bottom + 1))  # The row the first crop misses.
    def read_name(crop):
        whole = crop.getpixel((0, crop.height - 1)) == (100, 100, 100)
        return dict(text='JharA' if whole else '1hm8i', raw=dict(txts=['JharA' if whole else '1hm8i'], scores=[.8 if whole else .7]))
    evidence = state.inspect(dict(current=True, candidate=None, visual_level=None), f, image, layouts, read_name,
                             {1: 10000, 2: 20000}, max_age=15, clock=lambda: 101)['evidence']
    assert evidence['name'] == expected
    if step < 90:assert evidence['first_read']['text'] == '1hm8i' and evidence['score'] == .8
