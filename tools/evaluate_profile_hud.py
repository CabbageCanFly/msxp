"""Evaluate calibrated glyph profiles with the production HUD locator."""
import argparse
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import time
from PIL import Image
from exp_tracker.ocr.glyphs import GlyphProfile, match_exp
from exp_tracker.ocr.models import Reading, Recognition, reading_errors
from exp_tracker.ocr.parsing import parse_exp
from exp_tracker.ocr.glyphs import guard_unverified_exp
from exp_tracker.ocr.hud_locator import locate, level_reading


def recognize_fields(image, candidate, bank):
    regions=candidate['regions']
    level,attempts=(level_reading(image.crop(regions['level'].pixels(*image.size)))
                    if regions['level'] is not None else (None,[]))
    crop=image.crop(regions['exp'].pixels(*image.size))
    matches=[]
    probes=[]
    for entry in bank:
        scale=candidate['anchor_step']/entry['anchor_step']
        if abs(scale-1)<.025:
            scale=1.0
        if not .5<=scale<=4:
            continue
        attempt=match_exp(crop,entry['profile'],scales=(scale,))
        attempt={**attempt,'profile_id':entry['id'],'scale':scale}
        probes.append(attempt)
        if attempt.get('veto'):
            return Recognition('ambiguous',reasons=['conflicting_pixel_readings'],
                               raw=dict(level=attempts,exp=probes),regions=regions)
        if (value:=parse_exp(attempt.get('text') or '')) is not None:
            matches.append((value,attempt,entry['profile']))
    raw=dict(level=attempts,exp=probes)
    values={value for value,attempt,profile in matches}
    if len(values)>1:
        return Recognition('ambiguous',reasons=['conflicting_profiles'],raw=raw,regions=regions)
    if level is None or not values:
        return Recognition('unreadable',reasons=['unverified_level' if level is None else 'no_complete_pixel_match'],
                           raw=raw,regions=regions)
    (exp,percentage),attempt,profile=matches[0]
    reading=Reading(level,exp,percentage)
    errors=reading_errors(reading)
    result=Recognition('invalid' if errors else 'accepted',reading,attempt['confidence'],errors,raw,regions)
    return guard_unverified_exp(result,profile)


def load_bank(path):
    entries=json.loads(path.read_text(encoding='utf-8'))['profiles']
    if not 1<=len(entries)<=4:
        raise ValueError('bank must contain 1..4 profiles')
    bank=[]
    for index,entry in enumerate(entries):
        step=entry['anchor_step']
        if type(step) not in (float,int) or not math.isfinite(step) or step<=0:
            raise ValueError('invalid reference anchor spacing')
        bank.append(dict(id=str(index),profile=GlyphProfile.load(path.parent/entry['path']),anchor_step=step))
    return bank


def inspect(image, bank):
    started=time.perf_counter()
    candidates=locate(image)
    location_seconds=time.perf_counter()-started
    started=time.perf_counter()
    if len(candidates)!=1:
        result=Recognition('ambiguous' if candidates else 'missing_hud',
                           reasons=['multiple_huds' if candidates else 'no_complete_anchor_layout'])
    else:
        result=recognize_fields(image,candidates[0],bank)
    return dict(location_seconds=location_seconds,field_seconds=time.perf_counter()-started,
                candidates=len(candidates),anchor_step=candidates[0]['anchor_step'] if len(candidates)==1 else None,
                result=asdict(result))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image',type=Path)
    parser.add_argument('--bank',type=Path,required=True)
    args=parser.parse_args(argv)
    os.environ.setdefault('OMP_THREAD_LIMIT','1')
    bank=load_bank(args.bank)
    with Image.open(args.image) as image:
        print(json.dumps(inspect(image.convert('RGB'),bank),indent=2))


if __name__=='__main__': main()
