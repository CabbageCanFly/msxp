"""Cheap per-stream check: does the last found HUD's label spot still show those labels?

Compares the static HP/MP/EXP/LV label pixels saved from the last unique HUD with the same
pixels in a new frame (normalized correlation, so brightness changes do not matter). Pillow
only. It never finds a HUD elsewhere; callers must keep a full search for that.
"""

import time

PAD = 4            # Pixels around each label token; covers OCR box jitter.
SHIFT = 1          # Search +-1 px in case the stream's scaling moves the picture slightly.
MATCH = 0.80       # A label at or above this is the same label.
MISS = 0.40        # A label below this is clearly something else.
LABELS = ('hp', 'mp', 'exp', 'lv')


def _patch(gray, box):
    return gray.crop(box).tobytes()  # One byte per pixel in mode L.


def correlation(a, b):
    """Zero-mean normalized correlation; flat patches score 0 (they confirm nothing)."""
    n = len(a)
    mean_a, mean_b = sum(a) / n, sum(b) / n
    da = [x - mean_a for x in a]
    db = [y - mean_b for y in b]
    var_a, var_b = sum(x * x for x in da), sum(y * y for y in db)
    if var_a < n or var_b < n:  # Standard deviation under one grey level.
        return 0.0
    return sum(x * y for x, y in zip(da, db)) / (var_a * var_b) ** .5


def snapshot(image, candidate):
    """Label patches of one unique HUD, or None when too few labels fit the frame."""
    width, height = image.size
    boxes = {}
    for key in LABELS:
        token = (candidate.get('anchors') or {}).get(key)
        if not token:
            continue
        box = (round(token['x']) - PAD, round(token['y']) - PAD,
               round(token['x'] + token['width']) + PAD, round(token['y'] + token['height']) + PAD)
        if box[0] - SHIFT >= 0 and box[1] - SHIFT >= 0 and box[2] + SHIFT <= width and box[3] + SHIFT <= height:
            boxes[key] = box
    if len(boxes) < 3:
        return None
    return dict(size=image.size, labels={key: (box, image.crop(box).convert('L').tobytes())
                                         for key, box in boxes.items()})


def check(image, saved):
    """Verdict 'present', 'absent' or 'unsure' (or 'no_snapshot') with per-label scores."""
    if saved is None or image.size != saved['size']:
        return dict(verdict='no_snapshot', scores={})
    scores = {}
    for key, (box, reference) in saved['labels'].items():
        area = image.crop((box[0] - SHIFT, box[1] - SHIFT, box[2] + SHIFT, box[3] + SHIFT)).convert('L')
        w, h = box[2] - box[0], box[3] - box[1]
        scores[key] = round(max(correlation(reference, _patch(area, (dx, dy, dx + w, dy + h)))
                                for dx in range(2 * SHIFT + 1) for dy in range(2 * SHIFT + 1)), 3)
    values = list(scores.values())
    if all(score < MISS for score in values):
        verdict = 'absent'
    elif sum(score >= MATCH for score in values) >= len(values) - 1:
        verdict = 'present'
    else:
        verdict = 'unsure'
    return dict(verdict=verdict, scores=scores)


FULL_EVERY = 5  # While 'absent' repeats, still run the full search on the 1st and every 5th.


class Gate:
    """Per-stream wrapper around the full HUD search; one attempt at a time.

    Watch-only unless skip=True: then an 'absent' verdict skips the search, except the 1st in a
    row and every FULL_EVERY-th, which catch a moved or new HUD. Any found HUD refreshes the
    snapshot; `last` holds this attempt's verdict for the capture record.
    """

    def __init__(self, skip=False, clock=time.perf_counter):
        self.skip, self.clock = skip, clock
        self.saved, self.absent_run, self.last = None, 0, None

    def __call__(self, image, locate):
        started = self.clock()
        result = check(image, self.saved)
        self.absent_run = self.absent_run + 1 if result['verdict'] == 'absent' else 0
        skipped = self.skip and self.absent_run > 0 and (self.absent_run - 1) % FULL_EVERY != 0
        result.update(absent_run=self.absent_run, skipped=skipped, seconds=round(self.clock() - started, 4))
        self.last = result
        if skipped:
            return []
        found = locate(image)
        result['found'] = len(found)
        if len(found) == 1:
            self.saved = snapshot(image, found[0]) or self.saved
            self.absent_run = 0
        return found
