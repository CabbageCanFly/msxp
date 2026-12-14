"""Reviewed I/l collisions: disposable roster, original OCR and independent job evidence."""
from copy import deepcopy
from datetime import timedelta
import json

import pytest

from exp_tracker.identity import reviewed_names as names
from exp_tracker.identity.character_automation import AutonomousCharacters, original
from exp_tracker.history.diagnostics import Diagnostics
from exp_tracker.storage import streamer_roster as roster
from exp_tracker.storage.store import Store
from tests.test_autonomous_characters import AT, config, record
from tests.test_db_streamer_roster import change

RULES = [dict(name='CharAl', family='Rogue'), dict(name='CharAI', family='Magician')]


@pytest.fixture
def reviewed(tmp_path):
    path = roster.create(tmp_path / 'reviewed.sqlite3')
    change(path, 'streamer_a', reviewed_names=deepcopy(RULES), discover_characters=False)
    with Store(path) as store:
        ids = {row['label']: row['id'] for row in store.state('streamer_a')['characters']}
        store.select_character('streamer_a', ids['CharAl'], at=AT)
        store.start_session('streamer_a', at=AT)
        Diagnostics(store).begin('first', 'streamer_a', config())
    return path, ids


def append(store, step, job, *, run='first', name='CharAl', score=.99, level=None):
    selected = next(row['label'] for row in store.state('streamer_a')['characters'] if row['id']==store._channel('streamer_a')['selected_character_id'])
    index = store.db.execute('SELECT COUNT(*) FROM diagnostic_attempts WHERE run_id=?', (run,)).fetchone()[0] + 1
    value = record(index, name, selected=selected, level=level or (14 if names.family(job)=='Magician' else 40),
                   at=AT + timedelta(seconds=step*20))
    if job:
        value['character_name']['evidence']['job'] = dict(status='candidate', job=job, text=job, score=score)
    result = AutonomousCharacters(store).append(run, value, f'following{step}', config())
    return result


def test_review_registers_exact_names_only_on_commit_and_keeps_old_identity(tmp_path):
    path=roster.create(tmp_path/'registration.sqlite3')
    change(path,'streamer_a')
    with Store(path) as store:
        cid=store.add_character('streamer_a','CharAl')
        store.set_character_job(cid,'Bandit',source='manual_admin')
        plan=roster.preview(store,dict(action='roster_update',channel='streamer_a',reason='Reviewed two distinct characters',reviewed_names=RULES))
        assert [row['label'] for row in store.state('streamer_a')['characters']]==['CharAl']
        roster.commit(store,plan)
        assert roster.commit(store,plan)['duplicate']
        assert store.character_job(cid)['job']=='Bandit'
        rows=store.state('streamer_a')['characters']
        assert {row['label'] for row in rows}=={'CharAl','CharAI'}
        assert next(row['id'] for row in rows if row['label']=='CharAl')==cid
        assert roster.entry(store,'streamer_a')['reviewed_names']==RULES


@pytest.mark.parametrize('rules', [None, {}, [RULES[0]], [RULES[0],dict(name='CharAI',family='Rogue')],
    [RULES[0],dict(name='OtherName',family='Magician')], [RULES[0],dict(name='CharAI',family='Cleric')],
    [RULES[0],dict(name='CharAI',family='Beginner')], [RULES[0],dict(name='CHARAL',family='Magician')]])
def test_invalid_or_non_distinguishing_rules_are_rejected(rules):
    with pytest.raises(ValueError):names.validate(rules)


def test_two_job_votes_switch_existing_ids_both_ways_without_rewriting_ocr(reviewed):
    path, ids=reviewed
    with Store(path) as store:
        run='first'; results=[]
        for step,job in enumerate(['Bandit','Bandit','Magician','Magician','Magician',None,'Bandit','Bandit'],1):
            result=append(store,step,job,run=run)
            results.append(result);run=result['run_id']
        assert [result['switched'] for result in results]==[False,False,False,True,False,False,False,True]
        assert 'identity_hold' in results[2]['record'] and 'identity_hold' in results[5]['record']
        assert results[3]['character_id']==ids['CharAI']
        assert results[7]['character_id']==ids['CharAl']
        assert results[3]['session_id']!=results[0]['session_id']!=results[7]['session_id']
        assert results[3]['record']['character_name']['evidence']['name']=='CharAl'
        assert results[3]['record']['reviewed_identity']['name']=='CharAI'
        assert len(store.state('streamer_a')['characters'])==2


@pytest.mark.parametrize('job,score',[(None,.99),('Magician',.89),('Archer',.99)])
def test_exact_spelling_cannot_bypass_missing_or_conflicting_job(reviewed,job,score):
    with Store(reviewed[0]) as store:
        for step in (1,2):
            result=append(store,step,job,score=score,level=14)
            assert not result['switched'] and 'identity_hold' in result['record']
        assert store._channel('streamer_a')['selected_character_id']==reviewed[1]['CharAl']


def test_edit_needs_two_new_votes_and_restart_keeps_independent_proofs(reviewed):
    path,ids=reviewed
    with Store(path) as store:
        assert not append(store,1,'Magician')['switched']
    change(path,'streamer_a',interval=21)
    with Store(path) as store:
        assert not append(store,2,'Magician')['switched']
    with Store(path) as store:
        result=append(store,3,'Magician')
        assert result['switched'] and result['character_id']==ids['CharAI']


def test_invalidation_after_review_does_not_recreate_or_select_character(reviewed):
    path,ids=reviewed
    with Store(path) as store:
        store.invalidate_character('streamer_a',ids['CharAI'],reason='Reviewed wrong character')
        for step in (1,2,3):
            result=append(store,step,'Magician')
            assert not result['switched'] and 'identity_hold' in result['record']
        assert len(store.state('streamer_a')['characters'])==2


def test_advancements_and_search_aliases_keep_canonical_spelling():
    names.validate(RULES)
    evidence=dict(status='candidate',name='CharAl',score=.99,job=dict(status='candidate',job='Cleric',text='Cleric',score=.99))
    assert names.resolve(evidence,RULES)['name']=='CharAI'
    assert names.aliases(RULES,'charai')==['CharAl']
    assert names.aliases(RULES,'CHARAL')==['CharAI']
    assert names.aliases(RULES,'Unrelated')==[]
    assert names.resolve(evidence,[]) is None


def test_capture_reads_job_each_time_and_keeps_raw_spelling():
    from exp_tracker.identity.capture_identity import IdentityCapture
    from tests.test_capture_identity import inspect
    state=IdentityCapture('streamer_a',confirmed='CharAl',known=['CharAl','CharAI'],reviewed_names=RULES,interval=999)
    state.job=state.job_seen='Bandit';state.level=40
    calls=[]
    def job(*args):
        calls.append(True)
        return dict(status='candidate',job='Magician',text='Magician',score=.99)
    state.read_job=job
    for index in (1,2):
        value=inspect(state,index,'CharAl')
        assert value['evidence']['name']=='CharAl' and value['reading_hold_recommended']
    assert len(calls)==2 and value['suggestion']['pending_switch']['name']=='CharAI'
    state.read_job=lambda *args:dict(status='failed')
    value=inspect(state,3,'CharAl')
    assert 'reviewed_name_unresolved' in value['hold_reasons']


def test_aliases_reach_all_public_search_lists_and_clear_without_restart(reviewed):
    from exp_tracker.api.server import create_server
    from tests.test_server import request
    path,ids=reviewed
    with Store(path) as store:
        append(store,1,'Bandit');append(store,2,'Bandit')
    with create_server(path,port=0,public_only=True) as server:
        def get(route):
            code,_,body=request((server,None),route)
            assert code==200
            return json.loads(body)
        home=get('/api/players')['players'][0]
        assert home['character']['search_aliases']==['CharAI']
        assert next(row for row in home['alts'] if row['label']=='CharAI')['search_aliases']==['CharAl']
        characters=get('/api/players?mode=characters')['characters']
        assert {row['label']:row['search_aliases'] for row in characters}=={'CharAl':['CharAI'],'CharAI':['CharAl']}
        profile=get('/api/players/streamer_a')
        assert all(row['search_aliases'] for row in profile['roster'])
        assert 'search_aliases' not in server.publisher.alias_character('unreviewed_streamer',dict(label='CharAI'))
        with Store(path) as store:
            store.invalidate_character('streamer_a',ids['CharAI'],reason='Reviewed excluded character')
        server.publisher.settle()
        assert all('search_aliases' not in row for row in get('/api/players?mode=characters')['characters'])
        change(path,'streamer_a',reviewed_names=[])
        server.publisher.settle()
        assert all('search_aliases' not in row for row in get('/api/players?mode=characters')['characters'])


def test_low_levels_and_forged_capture_annotations_do_not_enable_rule(reviewed):
    path,ids=reviewed
    change(path,'streamer_a',reviewed_names=[])
    with Store(path) as store:
        result=append(store,1,'Magician',level=14)
        assert not result['switched']
        value=record(2,'CharAl',selected='CharAl',level=14)
        value['reviewed_identity']=dict(name='CharAI',rules=RULES,revision=100,status='resolved')
        result=AutonomousCharacters(store).append('first',value,'forged',config())
        assert not result['switched'] and 'reviewed_identity' not in original(result['record'])
        assert store._channel('streamer_a')['selected_character_id']==ids['CharAl']


@pytest.mark.parametrize('fault',['duplicate','multiple_huds','cached','stale_name','raw_disagrees'])
def test_bad_or_cached_evidence_cannot_supply_switch_votes(reviewed,fault):
    with Store(reviewed[0]) as store:
        for step in (1,2):
            value=record(step,'CharAl',level=14)
            evidence=value['character_name']['evidence']
            evidence['job']=dict(status='candidate',job='Magician',text='Magician',score=.99)
            if fault=='duplicate':value['character_name']['suggestion']=dict(latest_status='duplicate_frame')
            if fault=='multiple_huds':value['localization']['count']=2
            if fault=='cached':evidence['provenance']['search']='cached_region'
            if fault=='stale_name':evidence['received_at']=AT.isoformat()
            if fault=='raw_disagrees':evidence['raw']['raw']['txts']=['Unrelated']
            result=AutonomousCharacters(store).append('first',value,f'bad{step}',config())
            assert not result['switched'] and 'identity_hold' in result['record']


def test_inflight_old_roster_revision_cannot_cast_votes_for_edited_rule(reviewed):
    path,ids=reviewed
    with Store(path) as store:
        header=config();header['roster_revision']=roster.entry(store,'streamer_a')['revision']-1
        store.db.execute('UPDATE diagnostic_runs SET configuration_json=? WHERE run_id=?',(json.dumps(header),'first'))
        store.db.commit()
        for step in (1,2):
            result=append(store,step,'Magician')
            assert not result['switched'] and 'identity_hold' in result['record']
