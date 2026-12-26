"""Compact saved-stream regressions through the real tracker; no network or database."""
from datetime import datetime,timezone
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

from PIL import Image
import pytest

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/'samples/twitch/fixed-misreads/manifest.json'
OCR=ROOT/'private/rapidocr/.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
pytestmark=[pytest.mark.samples,pytest.mark.ocr]


def cases():
    # Extension manifests in subfolders add cases without changing the backed-up base manifest.
    manifests=[p for p in [MANIFEST,*sorted(MANIFEST.parent.glob('*/manifest.json'))] if p.is_file()]
    if not manifests:
        return [pytest.param(None,id='private-live-captures',marks=pytest.mark.skip(reason='Run msxp test-data to restore private live regressions'))]
    frames=[]
    for path in manifests:
        data=json.loads(path.read_text(encoding='utf-8'))
        assert data['version']==1 and data['frames']
        frames.extend(data['frames'])
    assert len({f['id'] for f in frames})==len(frames),'Duplicate live regression ids'
    return [pytest.param(frame,id=frame['id']) for frame in frames]


@pytest.fixture(scope='module')
def readers():
    if not OCR.is_file():pytest.skip('Private OCR environment absent (msxp install)')
    sys.path.insert(0,str(ROOT/'tools'))
    from exp_tracker.ocr.tesseract_worker import TesseractPool,worker_command
    from exp_tracker.runtime.capture import ResidentNeural
    pool=TesseractPool(worker_command(),1);resident=ResidentNeural()
    try:
        pool.check(layout=True)
        requirements=json.loads((ROOT/'src/exp_tracker/data/community-exp-v2.json').read_text())['to_next']
        yield pool,resident,{int(k):v for k,v in requirements.items()}
    finally:
        resident.close();pool.close()


def saved_frame(png):
    from exp_tracker.runtime.video import Frame
    return Frame(png,1,time.monotonic(),datetime.now(timezone.utc).isoformat())


def server_read(readers,png,identity=None):
    """One saved frame through the server's own capture path: resident OCR workers and layout-first HUD search."""
    from exp_tracker.runtime.capture import capture_attempt
    from exp_tracker.runtime.video import Source
    class Session:
        source_bytes=0
        def __init__(self,*a,**kw):pass
        def frame(self,**kw):return saved_frame(png)
        def close(self):pass
    pool,resident,requirements=readers
    args=SimpleNamespace(timeout=10,max_age=600,ocr_timeout=30,ocr_python=OCR,save_crops=False,
        output=ROOT/'private/not-written.jsonl',experimental_neural_level=True,layout_first_hud=True)
    return capture_attempt(args,Source('file','saved-frame'),requirements,1,session_factory=Session,
        resident=resident,tesseract=pool,identity=identity)


@pytest.mark.parametrize('case',cases())
def test_saved_stream_recognition_and_rejection(readers,case):
    from exp_tracker.identity.capture_identity import IdentityCapture
    from exp_tracker.identity.character_automation import name_evidence
    from exp_tracker.ocr.exp_grammar import interpret_exp
    from restore_test_data import inside,installed_path
    path=inside(ROOT,installed_path(case['path']))
    if not path.is_file():pytest.skip('Private frame absent (msxp test-data)')
    with Image.open(path) as image:
        encoded=BytesIO();image.convert('RGB').save(encoded,'PNG',compress_level=1)
    expected=case['expected'];_,resident,requirements=readers
    identity=IdentityCapture('streamer_a',confirmed=expected.get('confirmed_name'),known=expected.get('known_names',()),
                             reviewed_names=expected.get('reviewed_names', ())) if 'name' in expected else None
    result=server_read(readers,encoded.getvalue(),identity)
    if 'reject' in expected:
        assert result['reasons']==[expected['reject']]
        assert result['candidate'] is None and result['percentage_only_candidate'] is None
        count=result['localization']['count']
        assert count==0 if expected['reject']=='missing_hud' else count>=2
        return
    assert result['localization']['count']==1 and result['current']
    if 'percentage' in expected:
        neural=result.get('neural') or {}
        parsed=interpret_exp(neural.get('text'),source_complete=neural.get('source_complete'))
        kind='full_exp' if expected.get('exp') is not None else 'percentage'
        if expected.get('public_eligible'):
            from exp_tracker.evidence.diagnostic_log import observation
            from exp_tracker.evidence.diagnostic_evidence import project
            from exp_tracker.evidence.diagnostic_progress import percentage_point
            from exp_tracker.evidence.diagnostic_percentage import review
            row=observation(result)
            row.update(assigned_channel='streamer_a',channel='streamer_a',character_id=1,session_id=1,
                run_id='fixture',event_id='fixture:1',hud_count=1,capture_acquired=True,timestamp_ordered=True)
            projected=project([row])
            decisions=review(projected,[percentage_point(r) for r in projected],
                now=datetime.fromisoformat(result['received_at']))
            assert decisions[0]['public_eligible'], decisions[0]
        field=parsed['strict_full' if kind=='full_exp' else 'strict_percentage_only']
        if field is None:
            proposal=parsed[kind]
            assert proposal['classification']=='unique_proposal' and len(proposal['proposals'])==1
            assert not proposal['proposals'][0].get('required_context')
            field=proposal['proposals'][0]['reading']
        assert float(field['percentage'])==expected['percentage']
        if kind=='full_exp':assert int(field['exp'])==expected['exp']
    if 'level' in expected:
        assert (result.get('neural_level') or {}).get('level')==expected['level']
    if 'visual_level' in expected:
        assert result['visual_level']==expected['visual_level']
    if 'vote_name' in expected:assert name_evidence(result)['name']==expected['vote_name']
    if 'name' in expected:
        evidence=result['character_name']['evidence']
        assert evidence['name']==expected['name']
        if expected.get('discovery_name'):assert name_evidence(result)['name']==expected['name']
        if 'job' in expected:
            assert evidence['job']['job']==expected['job'] and evidence['job']['score']>=.9
        if 'resolved_name' in expected:
            assert name_evidence(result,rules=expected['reviewed_names'])['name']==expected['resolved_name']
        if 'name_offsets' in expected:
            # HUD anchor rounding moves the name crop a pixel or two, which alone can change the OCR spelling.
            import exp_tracker.identity.capture_identity as capture_identity
            from exp_tracker.runtime.capture import neural_line
            left,top,right,bottom=evidence['box'];image=Image.open(path).convert('RGB');found=set()
            for dx,dy in expected['name_offsets']:
                state=IdentityCapture('streamer_a');state.job=state.job_seen=expected.get('job')
                box=[left+dx,top+dy,right,min(image.height,bottom+dy)]
                with pytest.MonkeyPatch.context() as patch:
                    patch.setattr(capture_identity,'name_region',lambda *_:dict(box=box))
                    shifted=state.inspect(dict(current=True,candidate=None,visual_level=None),saved_frame(encoded.getvalue()),image,[{}],
                        lambda crop:neural_line(crop,OCR,30,resident=resident,metrics={}),requirements,max_age=600)['evidence']
                assert shifted['name']==expected['name'],(dx,dy,shifted.get('first_read'))
                found.add(shifted.get('repair'))
            if 'offset_repair' in expected:assert expected['offset_repair'] in found
