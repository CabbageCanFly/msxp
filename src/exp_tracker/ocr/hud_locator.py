"""Experimental HUD localization shared by offline evaluation and shadow capture.

No game assets or calibration ship here. Bank paths resolve relative to its JSON:
{"profiles": [{"path": "glyph-profile.json", "anchor_step": 109.0}]}.
anchor_step is the HP-to-MP distance in that profile's development imagery.
"""

from dataclasses import replace
from itertools import combinations
import math
import os
from pathlib import Path
import re
import tempfile
import time

from PIL import Image, ImageChops, ImageOps
import pytesseract
from pytesseract import Output

from exp_tracker.ocr.models import Region, TINY_STEP
from exp_tracker.ocr.parsing import parse_level
from exp_tracker.ocr.recognition import _ocr, _read_field, _tokens, configure_tesseract, ocr_engine
from exp_tracker.ocr.badge_digits import read_badge
from exp_tracker.ocr.diagnostic_geometry import exp_vertical_origin, level_tile_box


def label(token):
    # Sparse OCR sometimes merges a label with its following value (e.g. MP5/5).
    text = token["text"].upper()
    for value in ("HP", "MP", "EXP", "LV"):
        if re.match(rf"^{value}(?:$|[\W\d])", text):
            return value
    # Small HUDs can merge a misread opening bracket (I/R) into the HP/MP value.
    merged = re.fullmatch(r"(HP|MP)[IR]([\w/|.]{0,24})([)\]])?", text)
    if merged and (not merged[2] or merged[3] or re.search(r"[0-9]", merged[2])):
        return merged[1]
    return None


def layouts(tokens, size, *, deduplicate=True):
    """Bind a classic HUD row; level coordinates require a matching LV anchor."""
    width, height = size
    candidates = []
    for hp in (t for t in tokens if label(t) == "HP"):
        for mp in (t for t in tokens if label(t) == "MP"):
            step = mp["x"] - hp["x"]
            if step < 5 * max(hp["height"], mp["height"]):
                continue
            if abs(mp["y"] - hp["y"]) > .08 * step:
                continue
            exps = [t for t in tokens if label(t) == "EXP"
                    and .8 * step <= t["x"] - mp["x"] <= 1.2 * step
                    and abs(t["y"] - hp["y"]) <= .08 * step]
            levels = [t for t in tokens if label(t) == "LV"
                      and 1.6 * step <= hp["x"] - t["x"] <= 2.2 * step
                      and -.04 * step <= t["y"] - hp["y"] <= .15 * step]
            for exp in exps:
                for lv in levels or [None]:
                    if lv is None and not (
                            abs(exp['x']-mp['x']-step)<=.05*step
                            and max(abs(t['y']-hp['y']) for t in (mp,exp))<=.04*step
                            and all(re.fullmatch(name+r'[.:]?',t['text'],re.I)
                                    and t.get('confidence',0)>=.4
                                    and .05*step<=t['height']<=.15*step
                                    and .08*step<=t['width']<=.30*step
                                    for name,t in (('HP',hp),('MP',mp),('EXP',exp)))):
                        continue
                    origin_x,origin_y=hp['x'],hp['y']
                    field_step=step
                    # Correct an HP-token outlier only when MP/EXP and LV/MP independently agree.
                    mp_exp=exp['x']-mp['x'];lv_mp=(mp['x']-lv['x'])/2.9 if lv else 0
                    correction=None
                    if (mp_exp>0 and abs(lv_mp-mp_exp)<=.03*mp_exp
                            and .05*mp_exp<abs(step-mp_exp)<=.15*mp_exp
                            and abs(mp['y']-exp['y'])<=.04*mp_exp):
                        field_step=lv_mp;origin_x=mp['x']-field_step;origin_y=mp['y']
                        correction='hp_outlier_mp_exp_lv_consensus'
                    elif lv is not None and all(re.fullmatch(pattern,t['text'],re.I) for pattern,t in (
                            (r'LV[.:]?',lv),(r'MP[.:]?',mp),(r'EXP[.:]?',exp))):
                        # A tall MP token can move its left edge. Check its residual against stable outer labels.
                        outer_step=(exp['x']-lv['x'])/3.9
                        expected_mp=lv['x']+2.9*outer_step
                        expected_hp=lv['x']+1.9*outer_step
                        if (outer_step>0 and .05*outer_step<abs(hp['x']-expected_hp)<=.15*outer_step
                                and abs(mp['x']-expected_mp)<=min(.03*outer_step,mp['width']/4)
                                and abs(mp['y']-exp['y'])<=.04*outer_step):
                            field_step=outer_step;origin_x=expected_hp;origin_y=mp['y']
                            correction='hp_outlier_lv_exp_span_mp_residual'
                    vertical=exp_vertical_origin(dict(hp=hp,mp=mp,exp=exp,lv=lv),field_step)
                    if vertical is not None and vertical!=origin_y:
                        origin_y=vertical
                        correction=(correction+'+' if correction else '')+'hp_vertical_outlier'
                    # shortcut: one classic HUD layout family; reject other layouts until validated.
                    boxes = dict(exp=(origin_x + 2.26 * field_step, origin_y + .015 * field_step,
                                      origin_x + 3.12 * field_step, origin_y + .105 * field_step))
                    if lv is not None:
                        boxes['level']=(lv['x']+.29*field_step,lv['y']-.04*field_step,
                                        lv['x']+.62*field_step,lv['y']+.17*field_step)
                    trimmed = False
                    if lv is not None and height < boxes['level'][3] <= height + .04*field_step:
                        x0,y0,x1,_=boxes['level']
                        boxes['level']=(x0,y0,x1,height)
                        trimmed = True
                    if any(x0 < 0 or y0 < 0 or x1 > width or y1 > height
                           for x0,y0,x1,y1 in boxes.values()):
                        continue
                    regions = {key: Region(x0/width,y0/height,x1/width,y1/height)
                               for key,(x0,y0,x1,y1) in boxes.items()}
                    regions.setdefault('level',None)
                    candidate = dict(regions=regions, anchor_step=field_step,
                                     anchors={"hp":hp,"mp":mp,"exp":exp,"lv":lv})
                    if trimmed: candidate['level_bottom_trimmed']=True
                    if correction: candidate['anchor_correction']=correction
                    if lv is None: candidate['anchor_mode']='hp_mp_exp'
                    if candidate not in candidates:
                        candidates.append(candidate)
    return merge_layouts(candidates,size) if deduplicate else candidates


def merge_layouts(candidates,size):
    """Deduplicate EXP geometry; disputed level geometry supplies no level crop."""
    def tolerance(a,b):
        return .05*min(a['anchor_step'],b['anchor_step'])

    def box_delta(a,b,field):
        return max(abs(x-y) for x,y in zip(a['regions'][field].pixels(*size),b['regions'][field].pixels(*size)))

    def same_exp(a,b):
        limit=tolerance(a,b)
        left,right=a['anchors']['exp'],b['anchors']['exp']
        # A scale can include extra pixels above EXP; aligned bottoms and unchanged fields identify the same HUD.
        same_exp_y=(abs(left['y']-right['y'])<=limit or
            abs(left['y']+left['height']-right['y']-right['height'])<=limit
            and abs(left['y']-right['y'])<=.08*min(a['anchor_step'],b['anchor_step'])
            and max(left['height'],right['height'])<=.2*min(a['anchor_step'],b['anchor_step']))
        return (abs(a['anchor_step']-b['anchor_step'])<=limit
            and all(abs(a['anchors'][name][axis]-b['anchors'][name][axis])<=limit
                    for name,axis in (('mp','x'),('mp','y'),('exp','x')))
            and same_exp_y
            and box_delta(a,b,'exp')<=limit)

    groups=[]
    for candidate in candidates:
        for group in groups:
            # Compare every member: near-duplicate chains must not bridge conflicting EXP crops.
            if not all(same_exp(candidate,other) for other in group):continue
            group.append(candidate)
            break
        else:
            groups.append([candidate])
    result=[]
    for group in groups:
        levels=[c for c in group if c['regions']['level'] is not None]
        conflict=lambda xs:any(box_delta(a,b,'level')>tolerance(a,b) for a,b in combinations(xs,2))
        # A taller LV token merged the HUD frame or background (about twice the height, shifted):
        # when its level box disagrees, the normal-height tokens' boxes decide.
        clean=[c for c in levels if not c['anchors'].get('lv') or c['anchors']['lv']['height']<=.15*c['anchor_step']]
        if clean and conflict(levels):levels=clean
        candidate=levels[0] if levels else group[0]
        if any(c.get('level_ambiguous') for c in group) or conflict(levels):
            candidate={**candidate,'regions':{**candidate['regions'],'level':None},
                'anchors':{**candidate['anchors'],'lv':None},'anchor_mode':'hp_mp_exp','level_ambiguous':True}
        result.append(candidate)
    return result


def bar_start(pixels,left,right,y,colour):
    """First x of four matching pixels in a row; compression can recolour a single one."""
    run=0
    for x in range(left,right):
        run=run+1 if colour(*pixels[x,y]) else 0
        if run==4:return x-3
    return None


def mp_blue(r,g,b):return b>=110 and b>1.2*g and b>1.8*r


def outline_end(pixels,left,right,y):
    """First x of four darker pixels right after a gauge's white outline, which stays while a low MP bar blinks."""
    for x in range(left,right):
        if min(pixels[x-1,y])>=200 and all(max(pixels[n,y])<200 for n in range(x,x+4)):return x
    return None


def covered_layouts(image,tokens):
    """Something over the MP and EXP labels (a browser's "is sharing a window" bar): the clean LV and HP labels place
    the same geometry when the MP bar starts one step after HP and the whole orange level badge is in its box.
    The bar's edge sets the exact step."""
    pixels=None;width,height=image.size;found=[]
    for hp in (t for t in tokens if re.fullmatch('HP',t['text'],re.I)):
        for lv in (t for t in tokens if re.fullmatch('LV[.:,]?',t['text'],re.I)):
            step=(hp['x']-lv['x'])/1.9
            if step<TINY_STEP or not .05*step<=hp['height']<=.12*step or lv['height']>.15*step:continue
            y,start=round(hp['y']+.21*step),hp['x']+step
            if y>=height or start+.1*step>=width:continue
            pixels=pixels or image.convert('RGB').load()
            left,right=round(start-.04*step),round(start+.04*step)
            bar=bar_start(pixels,left,right+4,y,mp_blue) or outline_end(pixels,left,right,y)
            if bar is None:continue
            step=(bar-lv['x'])/2.9
            if abs(bar-hp['x']-step)>.02*step:continue  # A label OCR shifted would cut the first EXP digit.
            placed=[{**hp,'text':text,'x':bar+n*step,'confidence':0.} for n,text in ((-1,'HP'),(0,'MP'),(1,'EXP'))]
            for candidate in layouts([lv,*placed],image.size,deduplicate=False):
                region=candidate['regions']['level']
                if region is None:continue
                crop=image.crop(region.pixels(width,height));tile=level_tile_box(crop)
                if tile and 0<tile[0]<tile[2]<crop.width and 0<tile[1]<tile[3]<crop.height:
                    # The dot of a half-covered "EXP." reads as '[' in front of the number; .03 would cut the first digit.
                    exp=candidate['regions']['exp'];exp=replace(exp,x0=exp.x0+.01*step/width)
                    found.append({**candidate,'regions':{**candidate['regions'],'exp':exp},'anchor_mode':'lv_hp_badge_mp_bar'})
    return found


def tiny_layouts(image,tokens):
    """A HUD too small for OCR to read all its HP/MP/EXP labels (6 px tall): the LV or HP label, the orange
    level badge and the left ends of the red HP and blue MP bars place the same geometry instead."""
    pixels=image.convert('RGB').load();width,height=image.size;found=[];badges=set()
    def start(left,right,y,colour):return bar_start(pixels,max(0,left),min(width,right),y,colour)
    for token in sorted(tokens,key=lambda t:label(t)!='HP'):
        name=label(token)
        if name not in ('LV','HP') or not 6<=token['height']<=TINY_STEP*.15:continue
        x=round(token['x'])
        # Either label places a row through the bars and where the red one starts.
        y,left,right=((round(token['y']+token['height']),x+90,x+round(2.1*TINY_STEP)) if name=='LV' else
                      (round(token['y']+.21*TINY_STEP),x-3,x+10))
        if y>=height:continue
        red=start(left,right,y,lambda r,g,b:r>=110 and r>2.5*max(g,b))
        if red is None:continue
        blue=start(red+40,red+TINY_STEP,y,mp_blue)
        if blue is None:continue
        step=blue-red
        if name=='LV':
            lv,origin,top=token,red,token['y']-.054*step
            if abs(red-lv['x']-1.87*step)>.06*step:continue
        else:
            origin,top=token['x'],token['y']
            lv=dict(text='LV',x=origin-1.88*step,y=top+.08*step,width=.18*step,height=.16*step,confidence=0.)
        size=dict(y=top,height=.082*step,confidence=0.)
        anchors=[dict(size,text=text,x=origin+n*step,width=w*step) for n,(text,w) in enumerate((('HP',.14),('MP',.16),('EXP',.2)))]
        for candidate in layouts([lv,*anchors],image.size):
            region=candidate['regions']['level']
            if region is None:continue
            # Label rounding can end the level box on the badge's edge: look 3 px wider, then keep the badge inside.
            x0,y0,x1,y1=region.pixels(*image.size);x0,y0,x1,y1=max(0,x0-3),max(0,y0-3),min(width,x1+3),min(height,y1+3)
            tile=level_tile_box(image.crop((x0,y0,x1,y1)))
            if (tile and 0<tile[0]<tile[2]<x1-x0 and 0<tile[1]<tile[3]<y1-y0
                    and .10*step<=tile[2]-tile[0]<=.30*step and .06*step<=tile[3]-tile[1]<=.18*step):  # A stretched badge is taller.
                badge=(x0+tile[0],y0+tile[1],x0+tile[2],y0+tile[3])
                if badge in badges:continue  # The same bar, placed a pixel or two apart by its other label.
                badges.add(badge)
                region=Region((x0+max(0,tile[0]-2))/width,(y0+max(0,tile[1]-2))/height,
                              min(x1,x0+tile[2]+2)/width,min(y1,y0+tile[3]+2)/height)
                found.append({**candidate,'regions':{**candidate['regions'],'level':region},'anchor_mode':'lv_badge_bars'})
    return found


def _ocr_pages(images, psm):
    """One Tesseract process for several images: one process start and model load, faster PNG
    encoding of identical pixels. Measured token-identical to one _ocr call per image."""
    with tempfile.TemporaryDirectory(prefix='msxp-hud-') as directory:
        paths=[Path(directory)/f'{index}.png' for index in range(len(images))]
        for image,path in zip(images,paths):
            image.save(path,format='PNG',compress_level=1)
        listing=Path(directory)/'pages.txt'
        # A non-image input file is read by Tesseract as a list of image paths.
        listing.write_text(''.join(f'{path}\n' for path in paths),encoding='utf-8')
        data=pytesseract.image_to_data(str(listing),lang='eng',config=f'--psm {psm}',
                                       output_type=Output.DICT,timeout=10*len(images))
    pages={n for n,level in zip(data.get('page_num',[]),data.get('level',[])) if level==1}
    if pages!=set(range(1,len(images)+1)):
        # A silently skipped page would hide a HUD; fail like a Tesseract error instead.
        raise RuntimeError(f'Tesseract returned pages {sorted(pages)} for {len(images)} images')
    return [_tokens(data,page) for page in range(1,len(images)+1)]


def scan(image, box=None, *, batched=False):
    """Sparse OCR tokens at each magnification (2x, 3x), in full-frame pixels.

    box (pixels) limits OCR to a crop at the full-frame magnification; it cannot see other HUDs.
    batched=True is an opt-in experiment: same images, one Tesseract process.
    """
    if image.width * image.height > 4096 * 2160:
        return []
    if ocr_engine.get() is None:configure_tesseract()  # The CLI path only; a PATH search per call adds up.
    left,top=box[:2] if box else (0,0)
    crop=image.crop(box) if box else image
    scales=[min(magnification, math.sqrt(1920 * 1080 * magnification**2 / (image.width * image.height)))
            for magnification in (2.0,3.0)]
    def binary(scale):
        return crop.convert("L").resize((round(crop.width*scale),round(crop.height*scale)),
                                        Image.Resampling.BICUBIC).point(lambda p: 0 if p > 160 else 255)
    # The default path builds, reads and releases one scale at a time; only batching holds both.
    pages=(_ocr_pages([binary(scale) for scale in scales],11) if batched
           else [_ocr(binary(scale),11) for scale in scales])
    for scale,tokens in zip(scales,pages):
        for token in tokens:
            for key in ("x","y","width","height"):
                token[key] /= scale
            token["x"]+=left;token["y"]+=top
    return pages


def locate(image, box=None, *, batched=False):
    """Search the whole frame so a small/offset game isn't tied to stream borders."""
    return locate_from_tokens(image,scan(image,box,batched=batched))


def locate_from_tokens(image,pages):
    """Apply the same geometry and badge checks to already-recognized scale pages."""
    candidates=[]
    for tokens in pages:
        candidates.extend(layouts(tokens, image.size,deduplicate=False))
    # Both scales must contribute to uniqueness, including partly obscured HUDs.
    if not candidates:
        tokens=[t for page in pages for t in page]
        candidates=tiny_layouts(image,tokens) or covered_layouts(image,tokens)
    found=merge_layouts(candidates,image.size)
    for candidate in found:
        region=candidate['regions']['level']
        if candidate.get('level_bottom_trimmed') and region is not None:
            crop=image.crop(region.pixels(*image.size))
            tile=level_tile_box(crop)
            # Trimming padding is safe only while every orange badge edge remains inside real pixels.
            if tile is None or not (0<tile[0]<tile[2]<crop.width and 0<tile[1]<tile[3]<crop.height):
                candidate['regions']['level']=None
    if (len(found)!=1 or found[0]['regions']['level'] is not None
            or found[0].get('anchor_mode')!='hp_mp_exp' or found[0].get('level_ambiguous')):
        return found
    candidate=found[0];hp=candidate['anchors']['hp'];step=candidate['anchor_step']
    # An overlay can hide LV while leaving the native orange digits visible.
    bounds=(hp['x']-1.61*step,hp['y']+.03*step,hp['x']-1.28*step,hp['y']+.24*step)
    if not (0<=bounds[0]<bounds[2]<=image.width and 0<=bounds[1]<bounds[3]<=image.height):
        return found
    region=Region(bounds[0]/image.width,bounds[1]/image.height,bounds[2]/image.width,bounds[3]/image.height)
    crop=image.crop(region.pixels(*image.size))
    tile=level_tile_box(crop)
    if (tile is not None and 0<tile[0]<tile[2]<crop.width and 0<tile[1]<tile[3]<crop.height
            and .05*step<=tile[2]-tile[0]<=.30*step and .06*step<=tile[3]-tile[1]<=.15*step):
        found=[{**candidate,'regions':{**candidate['regions'],'level':region},
                'level_region_source':'hp_mp_exp_orange_badge'}]
    return found


def search_box(candidate, size):
    """Pixel box covering every token layouts() could bind to this HUD, with margin."""
    step,hp=candidate['anchor_step'],candidate['anchors']['hp']
    return (max(0,math.floor(hp['x']-2.6*step)),max(0,math.floor(hp['y']-.5*step)),
            min(size[0],math.ceil(hp['x']+3.6*step)),min(size[1],math.ceil(hp['y']+.6*step)))


class CachedLocator:
    """Search a recent unique full-frame HUD's neighbourhood first; any doubt rescans the full frame.

    Only a unique full-frame result seeds, and reuse never extends the seed. Within
    refresh_seconds a competing HUD elsewhere in the frame is NOT detected. Setting doubt
    makes the next call scan the full frame (`full`, default `scan`), as does any mismatch.
    `region` (image, box) is tried before `scan` on the box; either may confirm the seed.
    """

    def __init__(self, refresh_seconds, *, clock=time.monotonic, scan=locate):
        self.refresh_seconds,self.clock,self.scan=refresh_seconds,clock,scan
        self.seed=None;self.doubt=False

    def __call__(self, image, full=None, region=None):
        now=self.clock()
        seed,doubt,self.doubt=self.seed,self.doubt,False
        if not doubt and seed and image.size==seed['size'] and 0<=now-seed['at']<=self.refresh_seconds:
            # Each method misses some frames the other reads (docs/capture-performance.md).
            for method,check in (('layout',region),('tokens',self.scan)):
                found=check(image,seed['box']) if check else []
                if len(found)==1 and same_layout(found[0],seed['candidate'],image.size):
                    return [{**found[0],'search':'cached_region','region_method':method,
                             'full_frame_age_seconds':now-seed['at']}]
        found=(full or self.scan)(image)
        self.seed=dict(at=now,size=image.size,candidate=found[0],box=search_box(found[0],image.size)) if len(found)==1 else None
        return found


def same_layout(a, b, size):
    """Same anchor spacing, EXP geometry and level availability as the seed (merge_layouts tolerance)."""
    limit=.05*min(a['anchor_step'],b['anchor_step'])
    if abs(a['anchor_step']-b['anchor_step'])>limit or (a['regions']['level'] is None)!=(b['regions']['level'] is None):
        return False
    return all(abs(x-y)<=limit for field in ('exp','level') if a['regions'][field] is not None
               for x,y in zip(a['regions'][field].pixels(*size),b['regions'][field].pixels(*size)))


def disputed_level_digits(gray, level):
    """Native digit checks can veto a fallback consensus, never supply a level."""
    masks=[]
    for threshold in (120,160):
        mask=gray.point(lambda p:255 if p>threshold else 0)
        spans=[];start=None
        for x in range(mask.width+1):
            on=x<mask.width and mask.crop((x,0,x+1,mask.height)).getbbox() is not None
            if on and start is None:start=x
            if not on and start is not None:spans.append((start,x));start=None
        if len(spans)!=len(str(level)):return False,[]
        masks.append((threshold,mask,spans))
    attempts=[]
    for index,expected in reversed(list(enumerate(str(level)))):
        votes=[]
        for threshold,mask,spans in masks:
            a,b=spans[index];glyph=mask.crop((a,0,b,mask.height))
            glyph=glyph.crop(glyph.getbbox())
            image=ImageOps.invert(glyph).resize((glyph.width*8,glyph.height*8),Image.Resampling.NEAREST)
            tokens=_ocr(ImageOps.expand(image,20,fill=255),10,'0123456789')
            text=''.join(t['text'] for t in tokens);confidence=min((t['confidence'] for t in tokens),default=0)
            attempts.append(dict(variant=f'native{threshold}-digit{index}',text='',confidence=confidence,digit=text,position=index))
            if confidence>=.4 and re.fullmatch('[0-9]',text):votes.append(text)
        if len(votes)==2 and votes[0]==votes[1] and votes[0]!=expected:return True,attempts
    return False,attempts


def level_reading(crop):
    """Badge digit model first (docs/badge-digits.md); Tesseract only when it is unsure.

    Tesseract suppresses orange tile backgrounds with RGB minimum, not luma thresholding."""
    level,details=read_badge(crop)
    if level is not None:
        return level,[dict(variant='badge_digits',text=details['text'],confidence=round(details['confidence'],4))]
    red,green,blue = crop.convert("RGB").split()
    box=level_tile_box(crop)
    if box is None:
        return None,[]
    gray = ImageChops.darker(ImageChops.darker(red,green),blue)
    gray = gray.crop(box)
    native = gray
    gray = gray.resize((gray.width*5,gray.height*5),Image.Resampling.BICUBIC)
    attempts=[]
    def neutral(*thresholds,psm=7):
        for threshold in thresholds:
            processed=ImageOps.expand(gray.point(lambda p:0 if p>threshold else 255),10,fill=255)
            tokens=_ocr(processed,psm,"0123456789")
            attempts.append(dict(variant=f"neutral{threshold}"+("-word" if psm==8 else ""),text="".join(t['text'] for t in tokens),
                                 confidence=min((t['confidence'] for t in tokens),default=0)))
    def options():
        return [(v,a['confidence']) for a in attempts
                if a['confidence']>=.4 and (v:=parse_level(a['text'])) is not None]
    neutral(160,180,200)
    confident=options()
    fallback=len(confident)<2
    if len(confident)<2:
        attempts.extend(_read_field(crop,'level',None))
        confident=options()
    # Last resort: compression can dim thin strokes (a 7's bar) below 160, dropping that digit, and a line
    # read (PSM 7) can still miss a clean two-tile 7 that a word read (PSM 8) gets. Readings that already
    # reach consensus never get here; any confident disagreement still vetoes.
    for psm in (8,7):
        if len(confident)<2:
            neutral(140,120,psm=psm)
            confident=options()
    if len(confident)<2 or len({v for v,c in confident})!=1:
        return None,attempts
    if fallback:
        disputed,digits=disputed_level_digits(native,confident[0][0])
        attempts.extend(digits)
        if disputed:return None,attempts
    return confident[0][0],attempts
