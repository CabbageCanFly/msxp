"""Bounded in-memory identity suggestions and diagnostic verification reasons only."""

from collections import Counter, deque
from dataclasses import asdict
from datetime import datetime
import hashlib
import math
import re
import time

from exp_tracker.evidence.diagnostic_evidence import CONFIRM_GAP_SECONDS, NEURAL_SEED_SCORE, WRAP_FROM_BP, WRAP_TO_BP
from exp_tracker.evidence.exp_consistency import MODES, assess, displayed_bp
from exp_tracker.identity.jobs import match, min_level, next_level, tier
from exp_tracker.ocr.models import Reading, TINY_STEP, one_letter_off, same_character_name, saved_spelling, split_w
from exp_tracker.ocr.name_glyphs import refine, validated
from exp_tracker.identity.validation import Observation, validate_transition
from exp_tracker.ocr.name_ocr import clean_name_crop, job_region, name_region, name_text, second_look, untailed_y
from exp_tracker.identity.reviewed_names import group, resolve


# Numeric changes another character could explain; the rest stay ordinary EXP-validity questions.
OWNERSHIP_RISK = {'reset_loss_or_character_switch', 'level_decrease',
                  'level_change_requires_confirmation', 'possible_offstream_progression'}
PANEL_EDGE = re.compile(r'-?[I!|:]$')  # Divider reads seen live; real final "l"/"1" glyphs are left alone.
SMALL_NAME_RECHECK = .99  # A live thresholded misread scored up to .976; correct ones .984-.9995.
PENDING_TTL_SECONDS = 600
# Job checks while the next advancement is possible: every capture for a window after a level-up or a stream
# start (advancements cluster there), then every 90 s for 3 hours, then every 2 minutes.
JOB_WINDOW_SECONDS = {1: 3600, 2: 3600, 3: 3 * 3600}  # By the advancement's tier; 3rd job takes longer.
JOB_AFTER_WINDOW = ((3 * 3600, 90), (None, 120))
JOB_BREAK_SECONDS = 1800  # A HUD after this long without one is a new stream.
PERMANENT_BEGINNER_LEVEL, PERMANENT_BEGINNER_SECONDS = 12, 600  # Above it a Beginner stays one on purpose.


class IdentitySuggestions:
    """One instance per channel. Only select() records a committed identity and its source."""

    def __init__(self, channel, *, confirmed=None, pending_ttl=PENDING_TTL_SECONDS, confirmation_source='operator_confirmed'):
        self.channel = channel
        self.confirmed = confirmed
        self.confirmation_source = confirmation_source
        self.pending_ttl = pending_ttl
        self.proposed = None
        self.proposed_evidence = []
        self.pending_switch = None
        self.history = deque(maxlen=16)
        self.streak = []
        self.seen = deque(maxlen=128)
        self.last_at = None
        self.reference_seen_at = None

    @property
    def reference(self):
        return self.confirmed or self.proposed

    def _resolve(self, state, at, by):
        self.history.append({**self.pending_switch, 'state': state, 'resolved_at': at, 'resolved_by': by})
        self.pending_switch = None

    def select(self, name, at, *, source='operator_confirmed'):
        """Integration boundary: call only after the Store selection/session transaction commits."""
        if self.pending_switch:
            self._resolve('confirmed' if same_character_name(self.pending_switch['name'], name) else 'superseded', at,
                          'operator_selection' if source=='operator_confirmed' else source)
        self.confirmed, self.proposed, self.proposed_evidence, self.streak = name, None, [], []
        self.confirmation_source = source
        self.reference_seen_at = None

    def dismiss(self, at):
        """Operator rejected the pending switch; the same name needs two new frames to return."""
        if self.pending_switch:
            self._resolve('dismissed', at, 'operator')
            self.streak = []

    def snapshot(self, status):
        return dict(channel=self.channel, confirmed_name=self.confirmed, proposed_name=self.proposed,
                    proposed_evidence=self.proposed_evidence, reference_name=self.reference,
                    reference_source=self.confirmation_source if self.confirmed else 'ocr_proposed' if self.proposed else None,
                    pending_switch=dict(self.pending_switch) if self.pending_switch else None,
                    history=list(self.history),
                    confirming_name=self.streak[-1]['name'] if self.streak else None,
                    confirming_frames=len(self.streak), latest_status=status, trusted=False,
                    review_required=bool(self.pending_switch or (self.proposed and not self.confirmed)))

    def observe(self, evidence):
        when = datetime.fromisoformat(evidence['received_at'])
        reason = evidence['status']
        if self.last_at and when <= self.last_at:
            reason = 'out_of_order'
        elif evidence['pixel_sha256'] and evidence['pixel_sha256'] in self.seen:
            reason = 'duplicate_frame'
        else:
            if self.last_at and (when - self.last_at).total_seconds() > CONFIRM_GAP_SECONDS:
                self.streak = []
            self.last_at = when
            if evidence['pixel_sha256']:
                self.seen.append(evidence['pixel_sha256'])
            pending = self.pending_switch
            if evidence['status'] != 'candidate':
                self.streak = []
            else:
                name = evidence['name']
                if same_character_name(name, self.reference):
                    self.reference_seen_at = when
                if pending and same_character_name(name, pending['name']):
                    pending['last_seen_at'] = evidence['received_at']
                if self.streak and not same_character_name(self.streak[-1]['name'], name):
                    self.streak = []
                reference = {k: evidence[k] for k in ('name', 'pixel_sha256', 'received_at', 'box', 'score')}
                self.streak = (self.streak + [reference])[-2:]
                if len(self.streak) == 2:
                    if self.reference is None or same_character_name(name, self.reference):
                        if pending:
                            self._resolve('superseded', evidence['received_at'], name)
                        self.proposed, self.proposed_evidence = name, list(self.streak)
                    elif pending and same_character_name(name, pending['name']):
                        pending['evidence'] = list(self.streak)
                    else:
                        if pending:
                            self._resolve('superseded', evidence['received_at'], name)
                        self.pending_switch = dict(kind='possible_character_switch', name=name, state='pending',
                            evidence=list(self.streak), created_at=evidence['received_at'],
                            last_seen_at=evidence['received_at'], review_required=True)
            pending = self.pending_switch
            # Absence of name evidence never clears a hold; expiry needs time AND the reference seen since.
            if pending and self.reference_seen_at:
                last = datetime.fromisoformat(pending['last_seen_at'])
                if self.reference_seen_at > last and (when - last).total_seconds() >= self.pending_ttl:
                    self._resolve('expired', evidence['received_at'], 'reference_seen_without_pending_name')
        return self.snapshot(reason)


class IdentityCapture:
    def __init__(self, channel, *, interval=0, confirmed=None, confirmation_source='operator_confirmed', known=(), reviewed_names=()):
        self.suggestions = IdentitySuggestions(channel, confirmed=confirmed,confirmation_source=confirmation_source)
        self.known = tuple(known)  # The streamer's other saved names: repairs may spell these, never a new name.
        self.reviewed_names = reviewed_names
        self.interval = interval
        self.last_check = None
        self.previous = None
        self.latest = None
        self.job = self.job_seen = self.job_checked = None
        self.level = None  # The character's confirmed level, set by the writer: one misread frame never counts.
        self.window = self.window_level = self.last_hud = None
        self.reads = Counter()  # Candidate reads per spelling since start; kept across switches.

    def select(self, name, at, *, source='operator_confirmed'):
        """After a committed switch/new session; numbers never compare across characters."""
        self.suggestions.select(name, at, source=source)
        self.previous = None
        self.job = self.job_seen = self.job_checked = None
        self.level = self.window = self.window_level = self.last_hud = None  # A new character starts a new window.

    def job_due(self, now):
        """Whether this capture reads the job line (see JOB_WINDOW_SECONDS)."""
        level = self.level
        if self.job is not None and level is not None and level < min_level(self.job):
            self.job = self.job_seen = None  # A recreated character (an opted-in reset) starts over; the saved job only rises.
        if self.last_hud is None or now - self.last_hud >= JOB_BREAK_SECONDS:
            self.window = now
        self.last_hud = now
        if level is not None and level != self.window_level:
            if self.window_level is not None and level > self.window_level:
                self.window = now  # A level-up.
            self.window_level = level
        if self.job is None or self.job_seen != self.job:
            wait = 0  # Until two reads agree.
        elif level is None or (advance := next_level(self.job)) is None or level < advance:
            return False
        elif self.job == 'Beginner' and level > PERMANENT_BEGINNER_LEVEL:
            wait = PERMANENT_BEGINNER_SECONDS
        else:
            age, window = now - self.window, JOB_WINDOW_SECONDS[tier(self.job) + 1]
            wait = 0 if age < window else next(w for limit, w in JOB_AFTER_WINDOW if limit is None or age < window + limit)
        return self.job_checked is None or now - self.job_checked >= wait

    def read_job(self, image, layout, read_name, now):
        """One read of the job line; two agreeing reads make it known, and it only moves up a tier."""
        self.job_checked = now
        box = job_region(layout, image.size)
        raw = read_name(image.crop(box)).get('raw') or {}
        texts, scores = raw.get('txts'), raw.get('scores')
        text = texts[0] if isinstance(texts, list) and len(texts) == 1 and isinstance(texts[0], str) and len(texts[0]) <= 160 else None
        score = (scores[0] if isinstance(scores, list) and len(scores) == 1 and type(scores[0]) in (int, float)
                 and math.isfinite(scores[0]) else None)
        job = match(text) if score is not None and score >= .9 else None
        if job and job == self.job_seen and (self.job is None or tier(job) > tier(self.job)):
            self.job = job
        self.job_seen = job
        return dict(status='candidate' if job else 'unrecognized', job=job, tier=job and tier(job),
                    text=text, score=score, box=box)

    def numeric_check(self, result, received_at, requirements):
        """Use the existing transition validator and both existing rounding hypotheses."""
        pair, level = result.get('candidate'), result.get('visual_level')
        if not result.get('current') or pair is None or level is None:
            return dict(check_now=bool(result.get('current') and (self.previous or self.suggestions.reference)),
                        reason='numeric_unavailable', classification='unknown')
        checks = {mode: assess(level, pair[0], pair[1], requirements, mode) for mode in MODES}
        if all(c['status'] == 'inconsistent' for c in checks.values()):
            return dict(check_now=True, reason='contradicts_both_display_hypotheses',
                        classification='possible_bad_ocr', arithmetic=checks)
        current = self.latest = Observation(self.suggestions.channel, datetime.fromisoformat(received_at),
                                            Reading(level, *pair))
        before = self.previous
        transition = validate_transition(before, current, max_gap_seconds=CONFIRM_GAP_SECONDS)
        classification = transition.reason
        if before and transition.reason == 'level_change_requires_confirmation':
            seconds = (current.captured_at - before.captured_at).total_seconds()
            a, b = before.reading, current.reading
            if b.level < a.level:
                classification = 'level_decrease'
            elif seconds > CONFIRM_GAP_SECONDS:
                classification = 'possible_offstream_progression'
            elif (b.level == a.level + 1 and displayed_bp(a.percentage) >= WRAP_FROM_BP
                  and displayed_bp(b.percentage) < WRAP_TO_BP):
                classification = 'possible_normal_level_up'
        # Do not let a suspect sample replace the numerical comparison anchor.
        if transition.status in ('accepted', 'baseline'):
            self.previous = current
        return dict(check_now=transition.status in ('ambiguous', 'rejected'),
                    reason=transition.reason, classification=classification,
                    transition=asdict(transition), arithmetic=checks)

    def needs_confirmation(self):
        return self.suggestions.reference is None or bool(self.suggestions.streak and
            not same_character_name(self.suggestions.streak[-1]['name'], self.suggestions.reference))

    def inspect(self, result, frame, image, layouts, read_name, requirements, *, max_age, clock=time.monotonic):
        started = clock()
        digest = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest() if image else None
        evidence = dict(status='unavailable', name=None, score=None, raw=None, box=None,
                        received_at=frame.received_at, pixel_sha256=digest,
                        frame_sha256=frame.sha256, trusted=False,
                        provenance=dict(field='own_name_status_panel', layout_count=len(layouts),
                                        frame_sequence=frame.sequence, owner_verified=False))
        numeric = self.numeric_check(result, frame.received_at, requirements)
        needs_confirmation = self.needs_confirmation()
        due = (bool(self.reviewed_names) or self.last_check is None or started - self.last_check >= self.interval
               or numeric['check_now'] or needs_confirmation)
        evidence['verification_reason'] = ('numeric_event' if numeric['check_now'] else
                                           'confirmation' if needs_confirmation else 'periodic')
        if len(layouts) > 1:
            evidence['status'] = 'multiple_huds'
        elif not result.get('current') or image is None or not layouts:
            evidence['status'] = 'ineligible_frame'
        elif not due:
            evidence['status'] = 'not_due'
        else:
            self.last_check = started
            try:
                region = name_region(layouts[0], image.size)
                evidence['box'] = region['box']
                evidence['provenance'].update(search=layouts[0].get('search', 'full_frame'),
                    full_frame_age_seconds=layouts[0].get('full_frame_age_seconds', 0))
                def parsed(response):
                    texts, scores = (response.get('raw') or {}).get('txts'), (response.get('raw') or {}).get('scores')
                    if (isinstance(texts, list) and len(texts) == 1 and isinstance(texts[0], str)
                            and len(texts[0]) <= 160 and isinstance(scores, list) and len(scores) == 1
                            and type(scores[0]) in (int, float) and math.isfinite(scores[0]) and 0 <= scores[0] <= 1):
                        return scores[0], name_text(texts[0]) if scores[0] >= .5 else None
                    return None
                crop = image.crop(region['box'])
                response = read_name(clean_name_crop(crop)); read = parsed(response)
                # Thresholding small text can erase a faint stroke (a "t" bar, read as "l"). A weak
                # thresholded read gets one antialiased read, and the more confident spelling is kept.
                if crop.height < 24 and (not read or read[0] < SMALL_NAME_RECHECK):
                    try:
                        plain = read_name(clean_name_crop(crop, binary=False)); plain_read = parsed(plain)
                        if plain_read and plain_read[1] and plain_read[0] > (read[0] if read else 0):
                            evidence.update(first_read=dict(text=response.get('text'), score=read and read[0]), repair='antialiased')
                            response, read = plain, plain_read
                    except (OSError, RuntimeError, ValueError, KeyError):
                        pass  # Optional context must not discard the original name evidence.
                text = response.get('text')
                # The box ends past the panel divider, which OCR can append to a name as "I", "!" or ":".
                # Only the edge-trimmed second look may drop it, and only by spelling the rest exactly.
                if isinstance(text, str) and (edge := PANEL_EDGE.search(text)) and edge.start() >= 2:
                    try:
                        second = read_name(second_look(crop)); second_read = parsed(second)
                        if second_read and second_read[0] >= NEURAL_SEED_SCORE and second_read[1] == text[:edge.start()]:
                            evidence.update(first_read=dict(text=text, score=read and read[0]), repair='panel_edge')
                            response, read = second, second_read
                    except (OSError, RuntimeError, ValueError, KeyError):
                        pass  # Optional context must not discard the original name evidence.
                if read and (spelled := untailed_y(crop, read[1])):
                    evidence.update(first_read=dict(text=response.get('text'), score=read[0]), repair='untailed_y')
                    read = (read[0], spelled)
                # Tiny HUD text loses whole strokes (an "I" read as "J" or dropped, an "x" as a "w"), so there a read
                # one letter off exactly one saved name is that name; it can't switch to a misspelled duplicate.
                tiny = None
                if layouts[0].get('anchor_step', TINY_STEP) < TINY_STEP:
                    names = (self.suggestions.reference, *self.known)
                    first = dict(text=response.get('text'), score=read and read[0])
                    tiny = read and saved_spelling(read[1], names)
                    if not tiny:
                        # Rounding can cut off the letters' last row, garbling several of them: look one row lower.
                        left, top, right, bottom = region['box']
                        lower = image.crop((left, top + 1, right, min(image.height, bottom + 1)))
                        try:
                            retries = [(value, parsed(value)) for value in
                                       (read_name(clean_name_crop(lower, binary=binary)) for binary in (None, False))]
                            best = max((r for r in retries if r[1]), key=lambda r: r[1][0], default=None)
                            tiny = best and saved_spelling(best[1][1], names)
                            if tiny:response, read = best
                        except (OSError, RuntimeError, ValueError, KeyError):
                            pass  # Optional context must not discard the original name evidence.
                if tiny:
                    evidence.update(first_read=first, repair='saved_spelling')
                    read = (read[0], tiny)
                glyphs = refine(crop,read[1]) if read and not tiny else None
                observed = validated(read[1],glyphs) if glyphs else read and read[1]
                reference = self.suggestions.reference
                saved = (reference, *self.known)
                target = lambda name: next((n for n in saved if same_character_name(name, n)), None)
                # A strong plain read of another saved name needs no repair; a retry could only weaken it.
                if reference and not tiny and not same_character_name(observed, reference) and not (target(observed) and read[0] >= NEURAL_SEED_SCORE):
                    second = read_name(second_look(crop))
                    second_read = parsed(second)
                    retry_read = None
                    if not target((second_read or (0, None))[1]):
                        # One extra top row tolerates rounding of the HUD anchor without changing discovery.
                        left, top, right, bottom = region['box']
                        try:
                            retry = read_name(second_look(image.crop((left, max(0, top - 1), right, bottom))))
                            retry_read = parsed(retry)
                            if retry_read and retry_read[0] >= NEURAL_SEED_SCORE and target(retry_read[1]):
                                second, second_read = retry, retry_read
                        except (OSError, RuntimeError, ValueError, KeyError):
                            pass  # Optional context must not discard the original name evidence.
                    use_retry = bool(target((second_read or (0, None))[1]))
                    # A compressed final double letter can appear as one. Two preprocessing variants
                    # must independently read the longer spelling before it can count as a vote.
                    if not use_retry and not glyphs and crop.height >= 24 and observed and observed[-1].isalpha():
                        repeated = observed + observed[-1]
                        if any(v and v[0] >= NEURAL_SEED_SCORE and same_character_name(v[1], repeated)
                               for v in (second_read, retry_read)):
                            try:
                                binary = read_name(clean_name_crop(crop, binary=True))
                                binary_read = parsed(binary)
                            except (OSError, RuntimeError, ValueError, KeyError):
                                binary_read = None
                            if binary_read and binary_read[0] >= NEURAL_SEED_SCORE and same_character_name(binary_read[1], repeated):
                                second, second_read, use_retry = binary, binary_read, True
                    # A split W can only spell a saved name: the thresholded crop must collapse to it too.
                    if not use_retry and not glyphs and observed and target(split_w(observed)):
                        try:
                            binary = read_name(clean_name_crop(crop, binary=True))
                            binary_read = parsed(binary)
                        except (OSError, RuntimeError, ValueError, KeyError):
                            binary_read = None
                        if (binary_read and binary_read[0] >= NEURAL_SEED_SCORE and binary_read[1]
                                and same_character_name(split_w(binary_read[1]), target(split_w(observed)))):
                            second, second_read, use_retry = binary, (binary_read[0], target(split_w(observed))), True
                            evidence['repair'] = 'split_w'
                    if use_retry:
                        evidence['first_read'] = dict(text=response.get('text'), score=read and read[0])
                        response, read = second, second_read
                        glyphs = None
                    elif not glyphs and observed and target(split_w(observed)):
                        # Uncorroborated, it neither confirms the current name nor votes for another one.
                        evidence['split_w_read'] = dict(text=response.get('text'), score=read[0])
                        read = None
                evidence['raw'] = response
                if read:
                    evidence['score'], evidence['name'] = read
                    if glyphs:
                        evidence['name'] = observed
                        evidence['glyph_refinement'] = glyphs
                # Saved names that differ only by W vs Wv/vv/VV look identical on screen: neither may confirm or vote.
                alike = {n.casefold() for n in (reference, *self.known) if n and evidence['name']
                         and split_w(n).casefold() == split_w(evidence['name']).casefold()}
                if len(alike) > 1:
                    evidence.update(look_alike_read=dict(name=evidence['name'], score=evidence['score']), name=None, score=None)
                evidence['status'] = 'candidate' if evidence['name'] else 'unreadable_or_conflicting'
                # The job line sits at a fixed place above the name, so a cached HUD reads it too.
                if group(self.reviewed_names, evidence.get('name')) or self.job_due(started):
                    try:  # A failed job read must preserve this frame's name.
                        evidence['job'] = self.read_job(image, layouts[0], read_name, started)
                    except (OSError, RuntimeError, ValueError, KeyError) as error:
                        evidence['job'] = dict(status='failed', error=type(error).__name__)
                # One letter off the tracked name (t read as f), not itself a saved name, with neither a level/EXP change
                # that could mean another character nor a different job: a misread (blurry frames usually lose the numbers
                # too). Like a look-alike, it neither confirms nor votes, so it can't create a duplicate or switch to one.
                # Only while the tracked spelling has been read at least as often: a misread saved name gives way.
                job_read = (evidence.get('job') or {}).get('job')
                if evidence['name']:self.reads[evidence['name'].casefold()] += 1
                if (evidence['name'] and reference and one_letter_off(evidence['name'], reference)
                        and self.reads[reference.casefold()] >= self.reads[evidence['name'].casefold()]
                        and not any(same_character_name(evidence['name'], n) for n in self.known)
                        and numeric.get('transition', {}).get('status') != 'ambiguous'
                        and not (job_read and self.job and job_read != self.job)):
                    evidence.update(near_miss_read=dict(name=evidence['name'], score=evidence['score']), name=None, score=None,
                                    status='unreadable_or_conflicting')
            except (OSError, RuntimeError, ValueError, KeyError) as error:
                evidence.update(status='failed', error=type(error).__name__)
        if clock() - frame.arrived_monotonic > max_age:
            evidence.update(status='stale_local_frame', name=None)
            if evidence.get('job'):evidence['job'].update(status='stale_local_frame', job=None, tier=None)
        evidence['seconds'] = clock() - started
        resolution = resolve(evidence, self.reviewed_names, selected=self.suggestions.reference)
        vote = evidence
        if resolution:
            vote = dict(evidence, name=resolution['name'],
                        status='candidate' if resolution['status']=='resolved' else 'unreadable_or_conflicting')
        if evidence['status'] == 'not_due':
            # Skipping work must not manufacture another vote or break a real confirmation.
            suggestion = self.suggestions.snapshot('not_due')
        else:
            suggestion = self.suggestions.observe(vote)
        reference, observed, pending = suggestion['reference_name'], vote['name'], suggestion['pending_switch']
        mismatch = bool(observed and reference and not same_character_name(observed, reference))
        verified = bool(observed and same_character_name(observed, reference))
        conflict = dict(reference_name=reference, reference_source=suggestion['reference_source'],
                        observed_name=observed if mismatch else None,
                        pending_name=pending['name'] if pending else None) if mismatch or pending else None
        anomaly = numeric['classification'] in OWNERSHIP_RISK
        hold = [r for r, on in (('name_mismatch', mismatch), ('pending_switch', bool(pending)),
                                ('unverified_numeric_anomaly', anomaly and not verified),
                                ('reviewed_name_unresolved', bool(resolution and resolution['status']!='resolved'))) if on]
        # A same-character change (name verified, or the existing wrap rule) becomes the next comparison anchor.
        if (numeric.get('transition', {}).get('status') == 'ambiguous' and not conflict
                and (verified or numeric['classification'] == 'possible_normal_level_up')):
            self.previous = self.latest
        return dict(evidence=evidence, suggestion=suggestion, numeric_check=numeric,
                    verification_requested=bool(numeric['check_now'] or needs_confirmation),
                    identity_conflict=conflict, reading_hold_recommended=bool(hold), hold_reasons=hold,
                    tracking_action='none')

    def missing(self, received_at):
        return self.suggestions.observe(dict(status='capture_failed', received_at=received_at, pixel_sha256=None))
