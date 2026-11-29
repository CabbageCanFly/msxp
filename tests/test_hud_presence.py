import random

from PIL import Image, ImageDraw

from exp_tracker import hud_presence
from tests.test_identity_coordinator import coordinator  # noqa: F401
from tests.test_live_character_trial import live  # noqa: F401
from tests.test_multi_alpha import multi  # noqa: F401

LABELS = {'lv': (100, 500, 'LV.'), 'hp': (300, 492, 'HP'), 'mp': (420, 492, 'MP'), 'exp': (540, 492, 'EXP')}


def frame(seed=0, covered=(), value='1234'):
    rng = random.Random(seed)
    image = Image.new('RGB', (800, 540), (40, 90, 60))
    draw = ImageDraw.Draw(image)
    for _ in range(300):  # Busy game scene that changes every frame.
        x, y = rng.randrange(800), rng.randrange(470)
        draw.rectangle((x, y, x + 12, y + 12), fill=tuple(rng.randrange(256) for _ in range(3)))
    draw.rectangle((0, 480, 800, 540), fill=(20, 20, 30))
    for key, (x, y, text) in LABELS.items():
        draw.text((x, y), text, fill=(255, 255, 255))
        draw.text((x + 30, y), value, fill=(230, 230, 120))  # Changing numbers beside the labels.
        if key in covered:
            draw.rectangle((x - 6, y - 6, x + 26, y + 16), fill=(200, 200, 210))
            draw.text((x - 4, y), 'ok', fill=(0, 0, 0))
    return image


def candidate():
    return dict(anchors={key: dict(x=x, y=y, width=20 if key != 'exp' else 22, height=11)
                         for key, (x, y, _) in LABELS.items()})


def test_same_hud_with_new_scene_and_numbers_is_present():
    saved = hud_presence.snapshot(frame(0), candidate())
    result = hud_presence.check(frame(7, value='9876'), saved)
    assert result['verdict'] == 'present' and min(result['scores'].values()) >= hud_presence.MATCH


def test_one_covered_label_is_still_present_and_two_are_unsure():
    saved = hud_presence.snapshot(frame(0), candidate())
    assert hud_presence.check(frame(1, covered=('hp',)), saved)['verdict'] == 'present'
    assert hud_presence.check(frame(1, covered=('hp', 'mp')), saved)['verdict'] == 'unsure'


def test_covered_or_black_frames_are_absent():
    saved = hud_presence.snapshot(frame(0), candidate())
    assert hud_presence.check(frame(2, covered=tuple(LABELS)), saved)['verdict'] == 'absent'
    assert hud_presence.check(Image.new('RGB', (800, 540), 'black'), saved)['verdict'] == 'absent'


def test_other_size_or_missing_snapshot_gives_no_verdict():
    saved = hud_presence.snapshot(frame(0), candidate())
    assert hud_presence.check(frame(0).resize((400, 270)), saved)['verdict'] == 'no_snapshot'
    assert hud_presence.check(frame(0), None)['verdict'] == 'no_snapshot'


def test_snapshot_needs_three_labels_inside_the_frame():
    anchors = candidate()['anchors']
    assert hud_presence.snapshot(frame(0), dict(anchors={k: anchors[k] for k in ('hp', 'mp')})) is None
    edge = dict(anchors={**anchors, 'hp': dict(x=0, y=0, width=20, height=11), 'mp': dict(x=795, y=0, width=20, height=11)})
    assert hud_presence.snapshot(frame(0), edge) is None


def gate_run(gate, frames, found):
    calls = []

    def locate(image):
        calls.append(image)
        return found(image)
    verdicts = []
    for image in frames:
        gate(image, locate)
        verdicts.append((gate.last['verdict'], gate.last['skipped']))
    return calls, verdicts


def test_gate_watch_only_always_searches_and_logs():
    hud, covered = frame(0), frame(3, covered=tuple(LABELS))
    calls, verdicts = gate_run(hud_presence.Gate(), [hud] + [covered] * 6,
                               lambda image: [candidate()] if image is hud else [])
    assert len(calls) == 7
    assert verdicts[0] == ('no_snapshot', False) and verdicts[1:] == [('absent', False)] * 6


def test_gate_skip_searches_first_and_every_fifth_absent_then_recovers():
    hud, covered = frame(0), frame(3, covered=tuple(LABELS))
    gate = hud_presence.Gate(skip=True)
    calls, verdicts = gate_run(gate, [hud] + [covered] * 11 + [frame(4)],
                               lambda image: [] if image is covered else [candidate()])
    skipped = [s for _, s in verdicts]
    # Absent run 1 and 6 and 11 search; the returning HUD is searched and resets the run.
    assert skipped == [False, False, True, True, True, True, False, True, True, True, True, False, False]
    assert len(calls) == 5 and verdicts[-1] == ('present', False) and gate.absent_run == 0


def test_gate_finds_moved_hud_on_first_absent():
    moved = dict(anchors={k: {**v, 'y': v['y'] - 300} for k, v in candidate()['anchors'].items()})
    hud = frame(0)
    gate = hud_presence.Gate(skip=True)
    gate(hud, lambda image: [candidate()])
    elsewhere = frame(5, covered=tuple(LABELS))
    assert gate(elsewhere, lambda image: [moved]) == [moved]
    assert gate.last['verdict'] == 'absent' and not gate.last['skipped'] and gate.absent_run == 0


def test_live_twitch_attempts_record_the_check_and_accept_the_skip_flag(live):
    from tests.test_identity_coordinator import payloads
    from tests.test_live_character_trial import run
    assert run(live, '--skip-hidden-hud', automatic=False) == 0
    from exp_tracker.character_automation import original
    rows = [original(row) for row in payloads(live.db, 'alpha')]
    assert rows and all(row['hud_presence']['found'] == 1 and not row['hud_presence']['skipped'] for row in rows)
