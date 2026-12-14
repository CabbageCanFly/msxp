"""Server-owned publication of public player state; HTTP requests only present it.

One refresher builds each due channel's card and tracked-EXP packet together, in one
read transaction, and publishes them as an immutable entry. Requests never build cards,
replay history or call Twitch. They time-present the latest entries and reuse the
serialized body for at most PRESENT_SECONDS of as-of clock. A character poll that names the
content revisions it already holds is sent the chart history and tracked packet only when changed.

A visitor may also view one of the channel's unselected characters. Those views are
built by the same refresher, on demand, at most MAX_VIEWS at once. Least recently
polled views are replaced when full. A view is rebuilt only while polled, but kept for
VIEW_KEEP_SECONDS (and in the publication cache) so returning to it is immediate.
Database-managed directories also allow MAX_CHANNEL_VIEWS hidden/historical channels
on demand, with the same idle expiry. Directory refreshes have priority. Viewing
never changes the selection.
"""
from collections import OrderedDict
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import sqlite3
import os
import threading
import time

from ..identity.character_automation import PLACEHOLDER_CHARACTER
from ..history.diagnostics import Diagnostics, due, operation
from ..history.product import refresh, tracked_statistics
from ..storage.store import Store, utc
from ..storage import streamer_aliases
from ..storage import streamer_roster
from ..identity import reviewed_names
from ..twitch.twitch_probe import outside_maplestory

PRESENT_SECONDS = 1  # A presented body is reused for at most this long.
TRACKED_SECONDS = 30  # Tracked windows age even without a new capture, as before.
IDLE_AFTER_SECONDS = 3600  # No capture for this long: the channel is idle.
IDLE_REFRESH_SECONDS = 600  # An idle channel's 24h windows still age, so it is refreshed this often.
IDLE_EVERY = 4  # While other channels are due, at most every IDLE_EVERY-th build refreshes an idle one.
SAVE_SECONDS = 60  # Restart-cache write per channel at most this often; close() writes the rest.
SUMMARY_SECONDS = 5  # Idle refresher: at most one inactive character's Characters-list summary per this many seconds.
RETRY_SECONDS = (5, 60)  # Failed channel refresh: exponential backoff bounds.
# Never in public responses, at any depth: internal identities, capture scheduling, and
# diagnostics no public page reads. Calculations, publisher state and /dev keep them.
PRIVATE_FIELDS = frozenset({
    'source_identity', 'coordinator_instance', 'run_id', 'run_ids', 'session_id',
    'updated_at', 'next_due_at', 'expected_completion_seconds', 'requested_interval_seconds',
    'actual_interval_seconds', 'skipped_deadlines',
    'excluded', 'holes', 'latest_endpoint', 'last_observed_eta', 'eligibility_checks',
    'evidence_counts', 'published_alternatives', 'reviewed_identity'})
CHARACTER_ONLY = ('current_level_windows', 'tracked_current_level_windows')  # Only the character page's level toggle reads them.
BOARD_WINDOWS = ('5', '10', '15', '30')  # The Streamers list's window buttons (tracker.html).
BOARD_FIELDS = ('channel', 'character', 'source_kind', 'twitch', 'age_seconds', 'stale', 'stale_after_seconds',
                'percentage_state', 'level_context', 'day_buckets', 'tracked_status', 'publication', 'alts')
MAX_VIEWS = 8  # Unselected-character views across all channels.
# Streamers-list versions a poll can name (about 2 min at one presentation a second); an older or unknown one gets the full list.
BOARD_SNAPSHOTS = 120
CLOCK_FIELDS = ('checked_at', 'valid_until')  # Twitch status times no page reads; they move every minute on every row.
VIEW_IDLE_SECONDS = 60
VIEW_KEEP_SECONDS = 1800  # A first view replays the character's saved runs (seconds); keep it for a return visit.
MAX_CHANNEL_VIEWS = 8  # Hidden/historical channels requested directly, separate from directory slots.


def is_idle(player, now):
    latest = player.get('latest_attempt_at')
    return latest is None or now - datetime.fromisoformat(latest) >= timedelta(seconds=IDLE_AFTER_SECONDS)


def broadcast(players, statuses, now):
    """Twitch status is separate from capture health; unknown never means offline."""
    for value in players:
        value['twitch'] = dict(statuses.get(value['channel'], dict(status='not_applicable' if value['source_kind'] == 'file' else 'unknown', reason='source_unavailable')))
        status = value['twitch']
        status['capture_disagreement'] = bool(status['status'] == 'offline' and value.get('latest_attempt_at') and status.get('checked_at')
            and datetime.fromisoformat(value['latest_attempt_at']) >= datetime.fromisoformat(status['checked_at']) - timedelta(seconds=60)
            and value['latest_attempt_status'] != 'capture_failed')
    # Callers pass values fresh from player() (already copied): updating them in place saves a second deep copy,
    # which was most of the streamer list's build time.
    return [refresh(p, now=now, activity=p.get('activity'), copy=False) for p in players]


def numbers(estimates):
    """Each estimate's value without the evidence behind it (hypotheses, requirements, basis)."""
    return estimates and {k: v and {n: v[n] for n in ('value', 'seconds') if n in v} for k, v in estimates.items()}


def board_pace(pace):
    return pace and dict({k: pace[k] for k in ('active', 'age_seconds', 'tentative', 'level') if k in pace},
        estimates=numbers(pace['estimates']), presentation=pace.get('presentation') and
        {k: pace['presentation'][k] for k in ('state', 'running', 'expire_after_seconds', 'pause_after_seconds')})


def board(p):
    """Only what the Streamers list reads (product.js entry, sort and ETA). Everything was ~130 KB
    gzipped per 2 s poll for 36 players; the profile and overlay keep it on /api/players/{channel}."""
    value = {k: p[k] for k in BOARD_FIELDS if k in p}
    if p.get('previous_usernames'):value['previous_usernames']=p['previous_usernames']
    reading, level = p.get('reading'), p.get('display_level')
    value['reading'] = reading and dict(reading, level=reading['level'] and {k: reading['level'].get(k) for k in ('value', 'status')},
        exp_validity=reading.get('exp_validity') and {'status': reading['exp_validity'].get('status')})
    value['display_level'] = level and dict({k: level.get(k) for k in ('value', 'timestamp', 'age_seconds', 'last_known')},
        evidence={k: level['evidence'].get(k) for k in ('value', 'status')})
    eta = lambda e: e and dict({k: e.get(k) for k in ('age_seconds', 'historical', 'window_minutes')},
        estimate=e.get('estimate') and {'seconds': e['estimate']['seconds']})
    value['recent_windows'] = {m: dict(status=w.get('status'), eta=eta(w.get('eta')), pace=board_pace(w.get('pace')),
        last_observed_pace=board_pace(w.get('last_observed_pace'))) for m, w in (p.get('recent_windows') or {}).items() if m in BOARD_WINDOWS}
    value['windows'] = {m: {'eligible': w.get('eligible')} for m, w in (p.get('windows') or {}).items() if m in BOARD_WINDOWS}
    value['responsive_pace'] = board_pace(p.get('responsive_pace'))
    day = (p.get('tracked_windows') or {}).get('1440')
    value['tracked_windows'] = {'1440': day and {k: day.get(k) for k in ('available', 'gain')}}
    return value


def encode(body):
    return json.dumps(body, allow_nan=False).encode()


def public(value):
    """The same values without PRIVATE_FIELDS."""
    if isinstance(value, dict):return {k: public(v) for k, v in value.items() if k not in PRIVATE_FIELDS}
    if isinstance(value, list):return [public(v) for v in value]
    return value


def public_character(character):
    """Visitors never see the internal pre-recognition placeholder as a name."""
    return dict(character, label='—') if character and character['label'] == PLACEHOLDER_CHARACTER else character


def public_roster(rows, level):
    """Selectable characters: the current one first, then most recently seen; no placeholder."""
    rows = [dict(r, level=level if r['current'] and level is not None else r['level'])
            for r in rows if r['label'] != PLACEHOLDER_CHARACTER]
    rows.sort(key=lambda r: (not r['current'], r['last_seen_at'] is None,
        -datetime.fromisoformat(r['last_seen_at']).timestamp() if r['last_seen_at'] else 0, r['id']))
    # The job only when known, like the profile's character; rows restored from an older cache have none.
    return [{**{k: r[k] for k in ('id', 'label', 'level', 'last_seen_at', 'current')}, **({'job': r['job']} if r.get('job') else {})}
            for r in rows]


def unclocked(value):
    """A row without what changes with the clock alone: its ages, which pages advance themselves, and CLOCK_FIELDS."""
    if isinstance(value, dict):return {k: unclocked(v) for k, v in value.items() if not k.endswith('age_seconds') and k not in CLOCK_FIELDS}
    if isinstance(value, list):return [unclocked(v) for v in value]
    return value


def players_body(rows, **fields):
    """{"players": [...], **fields} around rows that are already serialized."""
    return b'{"players": [' + b', '.join(rows) + b'], ' + encode(fields)[1:]


def revision(value):
    """Content revision of a published section: equal content, equal revision."""
    return hashlib.sha256(encode(value)).hexdigest()[:16]


class Publisher:
    def __init__(self, server, *, clock, background):
        self.server, self.clock, self.background = server, clock, background
        self.lock = threading.Lock()  # Guards the published fields below.
        self.work = threading.Lock()  # One refresher; inline requests take turns.
        self.entries = {}; self.heads = []; self.truncated = False; self.statuses = {}
        self.visibility = {}
        self.username_aliases = {}; self.previous_usernames = {}
        self.character_aliases = {}
        self.channel_views = {}; self.directory_logins = set()
        self.generation = 0; self.failures = {}; self.wanted = set()
        self.cards = {}  # Card cache owned by the refresher (see Diagnostics.card).
        self.presented = {}; self.present_locks = {}
        self.board_snapshots = OrderedDict()  # players_revision -> (channels, row fingerprints); see homepage().
        self.views = {}; self.viewed = {}  # ('view', login, character) -> entry / last poll (monotonic).
        # (login, character) -> the last build's reading and 24 h buckets, kept after the character becomes inactive.
        self.summaries = {}; self.summary_due = 0.0
        self.stats = dict(steps=0, builds=0, build_seconds=0.0, max_build_seconds=0.0, failures=0,
            last_error=None, presentations=0, present_seconds=0.0, ready_at=None, started_at=None)
        self.stop = threading.Event(); self.wake = threading.Event(); self.thread = None
        self.checkpoints_restored=set()
        self.reader=None  # (Store, file identity, thread): kept across steps; see reading().
        self.saved={}  # Channel -> monotonic time of its last restart-cache write.
        self.stats.update(restored=0,cache_error=getattr(server,'publication_cache_error',None))

    # Refresher ---------------------------------------------------------------

    def start(self):
        self.stats['started_at'] = time.monotonic()
        try:  # Channel list only, so the first homepage already names warming channels.
            with Store(self.server.database, read_only=True) as store, store._transaction():
                self.refresh_aliases(store)
                from ..storage.streamer_roster import visible
                self.publish_heads(Diagnostics(store).heads(public_directory=True), self.statuses,visible(store))
                cache=getattr(self.server,'publication_cache',None)
                if cache:
                    cache.prune(self.directory_logins)
                    for head in self.heads:
                        try:
                            entry=cache.restore_entry(store,head,self.clock())
                            if entry:
                                self.entries[head['login']]=entry;self.stats['restored']+=1
                            self.summaries.update(cache.restore_summaries(store,head,self.clock()))
                        except (ValueError,TypeError,KeyError,sqlite3.Error):self.stats['cache_error']='restore_failed'
        except Exception as error:
            self.stats['last_error'] = type(error).__name__
        if self.background:
            self.thread = threading.Thread(target=self.run, name='publisher', daemon=True)
            self.thread.start()

    def close(self, timeout=30):
        self.stop.set(); self.wake.set()
        if self.thread:self.thread.join(timeout)
        if not self.thread or not self.thread.is_alive():
            self.flush()
            if not self.thread:self.drop_reader()  # Inline mode: steps ran on this thread.

    def flush(self):
        """Write entries newer than their last restart-cache write (a clean stop, e.g. systemd's SIGINT)."""
        cache=getattr(self.server,'publication_cache',None)
        unsaved=[(login,entry) for login,entry in self.entries.items()
            if not entry.get('restored') and self.saved.get(login,(None,))[-1]!=entry['built_at']]
        if not cache or not unsaved:return
        try:
            with Store(self.server.database, read_only=True) as store:
                diagnostics=Diagnostics(store)
                with store._transaction():
                    heads={h['login']:h for h in diagnostics.heads()}
                    for login,entry in unsaved:
                        head=heads.get(login)
                        # The same selection and session only: a summary is stored under the head's character.
                        if head is not None and cache.compatible(entry['key'],head):
                            cache.save(store,diagnostics,head,entry,self.server.checkpoints)
        except (ValueError,TypeError,KeyError,sqlite3.Error,OSError):self.stats['cache_error']='save_failed'

    def run(self):
        while not self.stop.is_set():
            try:busy = self.step()
            except Exception as error:  # Database unavailable: keep the last entries, retry.
                busy = False; self.stats['failures'] += 1; self.stats['last_error'] = type(error).__name__
            if not busy:
                self.wake.wait(1); self.wake.clear()
        self.drop_reader()  # SQLite closes a connection only on the thread that opened it.

    @contextmanager
    def reading(self):
        """The read-only connection, kept across steps so SQLite's page cache survives between builds.

        Reopened when the database file is replaced at the same path (a kept connection would read the old
        file forever), on another thread, and after any error.
        """
        try:
            stat=os.stat(self.server.database);identity=(stat.st_dev,stat.st_ino)
        except OSError:identity=None
        if self.reader is not None and self.reader[1:]!=(identity,threading.get_ident()):self.drop_reader()
        if self.reader is None:self.reader=(Store(self.server.database,read_only=True),identity,threading.get_ident())
        try:yield self.reader[0]
        except BaseException:
            self.drop_reader();raise

    def drop_reader(self):
        reader,self.reader=self.reader,None
        if reader is not None:
            try:reader[0].close()
            except sqlite3.ProgrammingError:pass  # Opened on another thread; released with the object.

    def settle(self):
        """Inline mode: build everything due now, as the former synchronous requests did."""
        for _ in range(64):
            if not self.step():return

    def want(self, channel):
        """A viewer is waiting for this channel: build it before other cold channels."""
        with self.lock:
            if self.visibility and channel not in self.directory_logins:
                if channel not in self.channel_views and len(self.channel_views)>=MAX_CHANNEL_VIEWS:
                    evicted=min(self.channel_views,key=self.channel_views.get)
                    del self.channel_views[evicted];self.wanted.discard(evicted)
                self.channel_views[channel]=time.monotonic()
            self.wanted.add(channel)
        self.wake.set()

    def step(self):
        """Refresh heads and Twitch status, then build at most one due channel."""
        with self.work:
            self.stats['steps'] += 1
            now = self.clock()
            runtime=getattr(self.server,'runtime_reader',None)
            if runtime:
                self.server.coordinator_status,self.server.active_run_ids=runtime.read(now)
            with self.reading() as store:
                diagnostics = Diagnostics(store)
                with store._transaction():
                    directory = diagnostics.heads(public_directory=True)
                    self.refresh_aliases(store)
                    from ..storage.streamer_roster import visible
                    visibility=visible(store)
                    with self.lock:
                        idle=time.monotonic()-VIEW_IDLE_SECONDS
                        directory_logins={h['login'] for h in directory}
                        self.channel_views={c:seen for c,seen in self.channel_views.items()
                            if seen>=idle and c not in directory_logins}
                        requested=list(self.channel_views)
                    extra=[h for c in requested for h in diagnostics.heads(c)]
                    heads=[*directory,*extra]
                    logins=[h['login'] for h in directory]
                    sources = store.db.execute('''SELECT s.login,r.configuration_json AS config,
                        (SELECT payload_json FROM diagnostic_attempts WHERE run_id=r.run_id ORDER BY attempt_index DESC LIMIT 1) AS payload
                        FROM streamers s LEFT JOIN (SELECT streamer_id,MAX(rowid) AS latest FROM diagnostic_runs GROUP BY streamer_id) l
                            ON l.streamer_id=s.id LEFT JOIN diagnostic_runs r ON r.rowid=l.latest
                        WHERE s.login IN ('''+(','.join('?' for _ in logins) or 'NULL')+') ORDER BY s.login',logins).fetchall()
                twitch = [r['login'] for r in sources if (json.loads(r['config'] or '{}').get('source_kind') or
                    json.loads(r['payload'] or '{}').get('source', {}).get('kind')) == 'twitch']
                self.publish_heads(directory, self.statuses,visibility,extra=extra)
                statuses = self.server.twitch_availability.snapshot(twitch, now=now)
                with self.lock:self.statuses = statuses
                now = self.clock()  # Network time is not part of the subsequent database snapshot.
                pending = self.due(directory, now)
                requested = self.due(extra, now)
                views = self.due_views(diagnostics, heads, now)
                # Browsing must not delay a channel's first publication, but routine refreshes alternate with
                # views: with many channels something is always due, which starved views forever.
                cold = pending and (self.entries.get(pending[0]) is None or self.entries[pending[0]].get('restored'))
                if cold:self.build(diagnostics, store, pending[0], now)
                elif requested:self.build(diagnostics, store, requested[0], now)
                elif self.background and time.monotonic() >= self.summary_due and (missing := self.missing_summaries(now)):
                    # Rate-limited, never by requests, so capture keeps the CPU. Not lowest priority: like views,
                    # the Characters list stayed "Loading EXP" forever once routine refreshes were always due.
                    self.summary_due = time.monotonic() + SUMMARY_SECONDS
                    self.build(diagnostics, store, missing[0][0], now, view=(('view', *missing[0]), None))
                elif views and (not pending or self.stats['steps'] % 2):self.build(diagnostics, store, views[0][1][1], now, view=views[0][1:])
                elif pending:
                    spare = next((login for login in pending if (entry := self.entries.get(login)) and is_idle(entry['card']['player'], now)), None)
                    self.build(diagnostics, store, spare if spare and self.stats['steps'] % IDLE_EVERY == 0 else pending[0], now)
                if not pending[1:] and self.stats['ready_at'] is None and all(h['login'] in self.entries for h in directory):
                    self.stats['ready_at'] = time.monotonic()
                return len(pending) + len(requested) + len(views) > 1

    def refresh_aliases(self, store):
        aliases=streamer_aliases.load(store)
        character_aliases = {}
        for row in streamer_roster.entries(store) if streamer_roster.ready(store) else ():
            if not row['reviewed_names']:continue
            invalid = store.invalidated_characters(row['streamer_id'])
            valid = {label for cid,label in store.db.execute('SELECT id,label FROM characters WHERE streamer_id=?',
                     (row['streamer_id'],)) if cid not in invalid}
            names = {}
            for rule in row['reviewed_names']:
                if rule['name'] not in valid:continue
                matches = [name for name in reviewed_names.aliases(row['reviewed_names'], rule['name']) if name in valid]
                if matches:names[rule['name'].casefold()] = matches
            if names:character_aliases[row['channel']] = names
        with self.lock:
            if character_aliases != self.character_aliases:
                self.character_aliases = character_aliases
                self.generation += 1
            if aliases!=self.username_aliases:
                self.username_aliases=aliases;self.previous_usernames=streamer_aliases.previous(aliases)
                self.generation+=1

    def alias_character(self, channel, character):
        if character is None:return None
        row = dict(character)
        row.pop('search_aliases', None)
        aliases = self.character_aliases.get(channel, {}).get(row['label'].casefold())
        if aliases:row['search_aliases'] = list(aliases)
        return row

    def canonical(self, channel, query):
        with self.lock:return streamer_aliases.canonical(self.username_aliases,channel,query)

    def publish_heads(self, heads, statuses, visibility=None, *, extra=()):
        """Channel list and Twitch status; removed channels lose every cached state."""
        directory=list(heads); truncated=False
        heads=[*directory,*extra]
        logins = {h['login'] for h in heads}
        with self.lock:
            if visibility is not None and visibility!=self.visibility:
                self.visibility=dict(visibility);self.generation+=1
            directory_logins={h['login'] for h in directory}
            if (directory_logins!=self.directory_logins or truncated!=self.truncated
                    or [h['login'] for h in heads] != [h['login'] for h in self.heads]):self.generation += 1
            self.directory_logins=directory_logins
            self.heads = heads; self.truncated = truncated; self.statuses = statuses
            for login in [c for c in self.entries if c not in logins]:
                del self.entries[login]; self.generation += 1
            for head in self.heads:
                entry = self.entries.get(head['login'])
                if entry and (entry['key'][1:3] != tuple(head)[1:3] or entry['key'][7:10]!=tuple(head)[7:10]):
                    # Ownership and operator revisions invalidate old publications immediately. A retention fold
                    # (revision [10]) changes no shown value, so the old one stays on show until due() rebuilds it.
                    del self.entries[head['login']]; self.generation += 1
                    self.failures.pop(head['login'], None)
            for cache in (self.cards, self.failures, self.presented, self.present_locks, self.views, self.viewed):
                for key in [k for k in cache if (k[1] if isinstance(k, tuple) else k) not in logins | {'home', 'home-characters'}]:del cache[key]
            self.summaries = {k: v for k, v in self.summaries.items() if k[0] in logins}
            self.wanted &= logins; self.checkpoints_restored &= logins

    def due(self, heads, now):
        """Cold (wanted first), then new captures and expired entries older than TRACKED_SECONDS,
        oldest first, then other time-only expiries, then idle channels every IDLE_REFRESH_SECONDS. With many
        live channels something always expires, and new readings queued behind those reached viewers
        several captures at once."""
        ranked = []
        for head in heads:
            login = head['login']; entry = self.entries.get(login); failure = self.failures.get(login)
            if failure and now < failure[1]:continue
            if entry is None or entry.get('restored'):rank = (0 if login in self.wanted else 1, '')
            elif entry['key'] != tuple(head):rank = (2, entry['built_at'])
            elif is_idle(entry['card']['player'], now):
                # Last: step() spaces these out, so a backlog (all built together at startup) never blocks live captures.
                if timedelta(0) <= now - datetime.fromisoformat(entry['built_at']) < timedelta(seconds=IDLE_REFRESH_SECONDS):continue
                rank = (4, entry['built_at'])
            elif not timedelta(0) <= now - datetime.fromisoformat(entry['built_at']) < timedelta(seconds=TRACKED_SECONDS):
                rank = (2, entry['built_at'])
            elif due(entry['card']['player'], entry['card']['recent_as_of'], now):rank = (3, entry['built_at'])
            else:continue
            ranked.append((rank, login))
        return [login for _, login in sorted(ranked)]

    def due_views(self, diagnostics, heads, now):
        """Polled views of unselected characters: cold first, then due, oldest first.

        A view whose character became selected, or whose saved data changed, is dropped
        at once: it is never served in place of the channel entry or a fresh build. A
        retention fold changes no shown value, so it only makes the view due.
        """
        heads = {h['login']: h for h in heads}; idle = time.monotonic() - VIEW_IDLE_SECONDS
        kept = time.monotonic() - VIEW_KEEP_SECONDS; cache = getattr(self.server, 'publication_cache', None)
        with self.lock:
            for key in [k for k, seen in self.viewed.items() if seen < kept or k[1] not in heads
                        or heads[k[1]]['selected_character_id'] == k[2]]:
                self.drop_view(key)
            wanted = list(self.viewed.items())
        rosters = {}; ranked = []
        for key, seen in wanted:
            failure = self.failures.get(key)
            if failure and now < failure[1]:continue
            if key[1] not in rosters:rosters[key[1]] = {r['id']: r for r in diagnostics.roster(key[1])}
            head = heads[key[1]]; row = rosters[key[1]].get(key[2])
            current = (head['manual_revision'], head['rename_revision'], head['invalidation_revision'],
                       head['retention_revision'], row and row['revision'])
            entry = self.views.get(key)
            # A retention fold alone ([3]) changes no shown value: that view stays on show and is rebuilt below.
            if entry is not None and (entry['key'][:3] != current[:3] or entry['key'][4:] != current[4:]):
                with self.lock:
                    if self.views.pop(key, None):self.generation += 1
                entry = None
            if seen < idle:continue  # Nobody is polling it: kept as is, rebuilt on return.
            if entry is None and cache:
                try:
                    with diagnostics.store._transaction():entry = cache.restore_view(diagnostics.store, key[1], key[2], current, now)
                except (ValueError, TypeError, KeyError, sqlite3.Error):self.stats['cache_error'] = 'view_restore_failed'
                if entry:
                    with self.lock:
                        if key in self.viewed:self.views[key] = entry; self.generation += 1
            if entry is None:rank = (0, '')
            elif (entry.get('restored') or entry['key'] != current or due(entry['card']['player'], entry['card']['recent_as_of'], now)
                    or not timedelta(0) <= now - datetime.fromisoformat(entry['built_at']) < timedelta(seconds=TRACKED_SECONDS)):
                rank = (1, entry['built_at'])
            else:continue
            ranked.append((rank, key, current))
        return [(rank[0], key, current) for rank, key, current in sorted(ranked)]

    def build(self, diagnostics, store, login, now, *, view=None):
        """view: (('view', login, character), revision) builds that unselected character instead."""
        tick = time.perf_counter(); name = view[0] if view else login
        try:
            with store._transaction():
                # Card and tracked packet share one database snapshot and clock.
                head = diagnostics.heads(login)[0]
                cache=getattr(self.server,'publication_cache',None)
                if cache and not view and login not in self.checkpoints_restored:
                    try:cache.restore_checkpoints(store,head,self.server.checkpoints,now)
                    except (ValueError,TypeError,KeyError,sqlite3.Error):self.stats['cache_error']='checkpoint_restore_failed'
                    self.checkpoints_restored.add(login)
                character = view[0][2] if view else None
                # A switched selection can show its saved profile before capture opens its next session.
                if character is None and head['session_id'] is None:
                    ended=store.db.execute('SELECT end_reason FROM sessions WHERE character_id=? ORDER BY id DESC LIMIT 1',
                        (head['selected_character_id'],)).fetchone()
                    if ended and ended[0]=='character_switch':character=head['selected_character_id']
                roster = diagnostics.roster(login)
                row = next((r for r in roster if r['id'] == (character or head['selected_character_id'])), None)
                if view:
                    # Summary-only builds need the same revision key as a visitor's view.
                    view = (view[0], (head['manual_revision'], head['rename_revision'], head['invalidation_revision'],
                        head['retention_revision'], row and row['revision']))
                # A view keeps no card cache; due_views decides when it is rebuilt.
                _, card, extras = diagnostics.card({} if view else self.cards, head, now=now,
                    checkpoints=self.server.checkpoints, eta_cache=self.server.eta_cache, character=character)
                tracked = diagnostics.rolling_history(login, now=now, checkpoints=self.server.checkpoints, character=character)
        except Exception as error:
            attempts = self.failures.get(name, (0, None))[0] + 1
            self.failures[name] = (attempts, now + timedelta(seconds=min(RETRY_SECONDS[1], RETRY_SECONDS[0] * 2 ** (attempts - 1))))
            self.stats['failures'] += 1; self.stats['last_error'] = type(error).__name__
            return
        seconds = time.perf_counter() - tick
        # Projected once per publication; requests present only these public copies.
        shown = dict(player=public(card['player']), history=public(extras['history']), tracked=public(tracked))
        shown['player']['character'] = public_character(shown['player']['character'])
        entry = dict(key=view[1] if view else tuple(head), built_at=now.isoformat(), card=card, extras=extras, tracked=tracked, build_seconds=seconds,
            public=shown, revisions=(revision(shown['history']), revision(shown['tracked'])))
        if not view:
            entry['roster'] = public_roster(roster, (card['player'].get('display_level') or {}).get('value'))
        # The Characters list's copy, valid until a correction or invalidation on the channel.
        character = view[0][2] if view else head['selected_character_id']
        recent = shown['player'].get('recent_windows', {}).get('5', {})
        summary = dict(revision=(head['manual_revision'], head['invalidation_revision'], head['retention_revision']),
            source_revision=row and row['revision'], as_of=tracked['as_of'],
            reading=shown['player']['reading'] or (shown['player'].get('last_seen') or {}).get('reading'),
            display_level=shown['player'].get('display_level'),
            five_minute_pace=recent.get('pace') or recent.get('last_observed_pace'),
            five_minute_eta=recent.get('eta'),
            chart_buckets=[None if b['chart_value'] is None else round(b['chart_value']['approximate']) for b in shown['tracked']['buckets']],
            buckets=[None if b['value'] is None else round(b['value']['approximate']) for b in shown['tracked']['buckets']])
        entry['summary'] = summary
        cache=getattr(self.server,'publication_cache',None)
        if cache:
            try:
                with store._transaction():
                    if view:cache.save_view(store,diagnostics,login,view[0][2],entry)
                    elif time.monotonic()-self.saved.get(login,(-SAVE_SECONDS,))[0]>=SAVE_SECONDS:
                        cache.save(store,diagnostics,head,entry,self.server.checkpoints)
                        self.saved[login]=(time.monotonic(),entry['built_at'])
            except (ValueError,TypeError,KeyError,sqlite3.Error,OSError):self.stats['cache_error']='save_failed'
        with self.lock:
            if not view:
                self.entries[login] = entry; self.wanted.discard(login)
            elif name in self.viewed:  # Never resurrected after its viewers left.
                self.views[name] = entry
            if character is not None:self.summaries[(login, character)] = summary
            self.generation += 1
        self.failures.pop(name, None)
        self.stats['builds'] += 1; self.stats['build_seconds'] += seconds
        self.stats['max_build_seconds'] = max(self.stats['max_build_seconds'], seconds)

    # Presentation ------------------------------------------------------------

    def drop_view(self, key):
        """Called under lock: evict a view and all its presentation variants."""
        self.viewed.pop(key, None);self.views.pop(key, None);self.failures.pop(key, None)
        for cache in (self.presented, self.present_locks):
            for variant in [k for k in cache if isinstance(k, tuple) and k[:3] == key]:del cache[variant]
        self.generation += 1

    def runtime(self, channel=None):
        """Coordinator activity is presentation input: it changes without a database revision."""
        reader=getattr(self.server,'runtime_reader',None)
        if reader:self.server.coordinator_status,self.server.active_run_ids=reader.read(self.clock())
        status = self.server.coordinator_status.copy()
        return json.dumps([status if channel is None else status.get(channel),
            sorted(self.server.active_run_ids.copy()) if channel is None else None], sort_keys=True, default=str)

    def present(self, key, build, runtime=''):
        """Serialized body for this publication and runtime, reused for PRESENT_SECONDS; one builder per key."""
        with self.lock:
            if isinstance(key, tuple) and key[0] == 'view' and key[:3] not in self.viewed:raise LookupError('evicted_view')
            lock = self.present_locks.setdefault(key, threading.Lock())
        with lock:
            now = self.clock()
            with self.lock:
                generation = self.generation
                cached = self.presented.get(key)
            if (cached and cached[0] == generation and cached[3] == runtime
                    and timedelta(0) <= now - cached[1] < timedelta(seconds=PRESENT_SECONDS)):
                return cached[2]
            tick = time.perf_counter()
            body = build(now)
            with self.lock:
                if generation == self.generation:
                    self.presented[key] = (generation, now, body, runtime)
            self.stats['presentations'] += 1; self.stats['present_seconds'] += time.perf_counter() - tick
            return body

    def player(self, entry, now, character_page=True):
        card = entry['card']; record = entry['public']['player']
        # The Streamers list never shows the character page's current-level windows: leave them out before the copy
        # (about a third of a record) instead of copying and refreshing them only to delete them.
        if not character_page:record = {k: v for k, v in record.items() if k not in CHARACTER_ONLY}
        value = refresh(record, now=now, activity=operation(entry['extras']['lifecycle'], self.server.coordinator_status.get(card['channel']), now))
        value = tracked_statistics(value, entry['public']['tracked'], now=now, pace_as_of=datetime.fromisoformat(card['recent_as_of']),
            current_level=character_page)
        value['activity'] = public(value['activity'])  # The coordinator's runtime state joins at presentation.
        value['character'] = self.alias_character(card['channel'], value.get('character'))
        previous=self.previous_usernames.get(card['channel'])
        if previous:value['previous_usernames']=list(previous)
        if entry.get('restored'):value['publication']=dict(state='restored',computed_at=entry['built_at'],updating=True)
        return value

    def homepage(self, since=None):
        """The Streamers list. A poll that names a recent players_revision (since) gets only the rows that changed apart
        from their ages, plus the channel order when it changed: ~4 of 144 rows, 3.5 instead of 62.5 KB gzipped per poll
        (production, 2026-12-03). The list is built and fingerprinted once per presentation, whoever asks."""
        def build(now):
            with self.lock:
                entries = dict(self.entries); heads = [h for h in self.heads if h['login'] in self.directory_logins]
                statuses = self.statuses; truncated = self.truncated
            players = []; warming = []
            for head in heads:
                entry = entries.get(head['login'])
                if entry is None:warming.append(head['login']);continue
                value = self.player(entry, now, character_page=False)
                # Same chart-only buckets as the profile; long-gap gains remain in the 24h total.
                value['day_buckets'] = [None if b['chart_value'] is None else round(b['chart_value']['approximate']) for b in entry['public']['tracked']['buckets']]
                if entry.get('restored'):
                    warming.append(head['login'])
                    value['publication']=dict(state='restored',computed_at=entry['built_at'],updating=True)
                for field in CHARACTER_ONLY:value.pop(field, None)
                # The channel's other characters, so the list's search finds every character without the Characters view.
                alts = [self.alias_character(head['login'], {k: r[k] for k in ('id', 'label', 'level', 'job') if k in r})
                        for r in entry.get('roster', ()) if not r['current']]
                if alts:value['alts'] = alts
                players.append(value)
            rows = [board(p) for p in broadcast(players, statuses, now)]
            channels = tuple(r['channel'] for r in rows)
            prints = {r['channel']: revision(unclocked(r)) for r in rows}
            top = dict(served_at=utc(now), truncated=truncated, experimental=True, poll_seconds=4, players_revision=revision([channels, prints]))
            if warming:top['warming'] = warming
            encoded = [encode(r) for r in rows]
            with self.lock:
                self.board_snapshots[top['players_revision']] = (channels, prints)
                self.board_snapshots.move_to_end(top['players_revision'])
                while len(self.board_snapshots) > BOARD_SNAPSHOTS:self.board_snapshots.popitem(last=False)
            return dict(full=players_body(encoded, **top), rows=dict(zip(channels, encoded)), channels=channels, prints=prints, top=top)
        current = self.present('home', build, self.runtime())
        with self.lock:held = self.board_snapshots.get(since) if since else None
        if held is None:return current['full']
        channels, prints = held
        top = dict(current['top'], since=since)
        if channels != current['channels']:top['channels'] = current['channels']
        return players_body([current['rows'][c] for c in current['channels'] if prints.get(c) != current['prints'][c]], **top)

    def characters(self):
        """Published rosters with each character's saved summary, if any; requests never build cards, charts or windows."""
        def build(now):
            with self.lock:
                # online as on the Streamers list: the tracked character, unless Twitch says the stream is offline.
                rows = [dict(row, channel=head['login'], online=row['current'] and self.statuses.get(head['login'], {}).get('status') != 'offline'
                    and not outside_maplestory(self.statuses.get(head['login'])),
                    **self.summary(head, row['id'], now)) for head in self.heads
                    if head['login'] in self.directory_logins and (entry := self.entries.get(head['login'])) for row in entry['roster']]
                warming = [h['login'] for h in self.heads if h['login'] in self.directory_logins and (
                    h['login'] not in self.entries or self.entries[h['login']].get('restored'))]
                truncated = self.truncated
                for row in rows:
                    row.update(self.alias_character(row['channel'], row))
                    previous=self.previous_usernames.get(row['channel'])
                    if previous:row['previous_usernames']=list(previous)
            return encode(dict(characters=rows, warming=warming, served_at=utc(now), truncated=truncated, poll_seconds=2, experimental=True))
        return self.present('home-characters', build)

    def summary(self, head, character, now):
        """Called under lock: the character's saved reading and 24 h chart moved on to now; nothing if unknown or outdated.

        A retention fold alone changes no shown value: the summary stays until missing_summaries() rebuilds it."""
        found = self.summaries.get((head['login'], character))
        if (not found or tuple(found['revision'][:2]) != (head['manual_revision'], head['invalidation_revision'])
                or now < datetime.fromisoformat(found['as_of'])):return {}
        # Nothing was tracked since the build, so earlier buckets slide left and the new ones are empty.
        n = len(found['buckets']); shift = max(0, int((now - datetime.fromisoformat(found['as_of'])).total_seconds() // 1800))
        buckets = (found['buckets'][shift:] + [None] * n)[:n]; seen = [v for v in buckets if v is not None]
        chart_buckets = (found.get('chart_buckets', found['buckets'])[shift:] + [None] * n)[:n]
        pace = deepcopy(found.get('five_minute_pace'))
        if pace:
            pace['age_seconds'] = max(0, (now - datetime.fromisoformat(pace['end'])).total_seconds())
            if pace['age_seconds'] > 300:pace = None
        eta = deepcopy(found.get('five_minute_eta'))
        if eta:
            eta['age_seconds'] = (now - datetime.fromisoformat(eta['estimated_at'])).total_seconds()
            if not 0 <= eta['age_seconds'] <= 300:eta = None
        return dict(reading=found['reading'], display_level=found['display_level'],
            recent_windows={'5': dict(last_observed_pace=pace, eta=eta)},
            as_of=(datetime.fromisoformat(found['as_of'])+timedelta(minutes=30*shift)).isoformat(),
            day_buckets=chart_buckets, day=sum(seen) if seen else None)

    def preview(self, channel, character=None):
        """Dated display while a report warms; memory only, never replays source history."""
        with self.lock:
            head = next((h for h in self.heads if h['login'] == channel), None)
            entry = self.entries.get(channel)
            if head is None or entry is None:return {}
            character = character or head['selected_character_id']
            row = next((r for r in entry['roster'] if r['id'] == character), None)
            if row is None:return {}
            summary = dict(character_id=character, **self.summary(head, character, self.clock()))
        return dict(roster=self.roster(channel, entry, self.clock()), summary=summary)

    def roster(self, channel, entry, now):
        """Saved EXP times from published summaries; never mistake a HUD sighting for an EXP update."""
        with self.lock:
            head = next((h for h in self.heads if h['login'] == channel), None)
            return [dict(self.alias_character(channel, row), last_exp_at=((self.summary(head, row['id'], now) if head else {}).get('reading') or {}).get('timestamp'))
                for row in entry['roster']]

    def missing_summaries(self, now):
        """Inactive directory characters without a usable summary, or seen after it was built; each roster's most recent first."""
        missing = []
        with self.lock:
            for head in self.heads:
                if head['login'] not in self.directory_logins or not (entry := self.entries.get(head['login'])):continue
                for row in entry['roster']:
                    key = (head['login'], row['id']); found = self.summaries.get(key); failure = self.failures.get(('view', *key))
                    if row['current'] or failure and now < failure[1]:continue
                    if (found and found['revision'] == (head['manual_revision'], head['invalidation_revision'], head['retention_revision'])
                            and datetime.fromisoformat(found['as_of']) <= now
                            and not (row['last_seen_at'] and datetime.fromisoformat(row['last_seen_at']) > datetime.fromisoformat(found['as_of']))):continue
                    missing.append(key)
        return missing

    def entry(self, channel):
        with self.lock:
            if channel in self.channel_views:self.channel_views[channel]=time.monotonic()
            return self.entries.get(channel)

    def character(self, channel, known=(None, None), view=None):
        """Serialized character body, or None while the channel has no published entry.

        known: the viewer's (history, tracked) revisions. A section is omitted only when the
        presented entry still has that revision, so the viewer's copy is the published one.
        view: a character ID from this channel's roster; the selected one, or None, is the
        channel entry. Raises LookupError('unknown_character').
        """
        entry = self.entry(channel)
        if entry is None:return None
        if view is not None and view not in {r['id'] for r in entry['roster']}:raise LookupError('unknown_character')
        if view is not None and view != entry['key'][1]:return self.view(channel, view, known, entry)
        held = tuple(k if k == r else None for k, r in zip(known, entry['revisions']))
        def build(now):
            entry = self.entry(channel)
            if entry is None:raise LookupError(channel)
            body = dict(player=broadcast([self.player(entry, now)], self.statuses, now)[0],
                roster=self.roster(channel, entry, now), view=dict(character_id=entry['key'][1], current=True))
            return self.sections(body, entry, held, now)
        # Bounded keys; the held revisions are runtime, so a cached body is only reused for the same ones.
        key = ('character', channel, held[0] is not None, held[1] is not None)
        try:return self.present(key, build, self.runtime(channel) + json.dumps(held))
        except LookupError:return None

    def sections(self, body, entry, held, now):
        if entry.get('restored'):body=dict(body,publication=dict(state='restored',computed_at=entry['built_at'],updating=True))
        if held[1] != entry['revisions'][1]:body['tracked_history'] = entry['public']['tracked']
        if held[0] != entry['revisions'][0]:body['history'] = entry['public']['history']
        return encode(dict(body, history_revision=entry['revisions'][0], tracked_revision=entry['revisions'][1],
            truncated=entry['extras']['truncated'], served_at=utc(now), experimental=True, poll_seconds=2))

    def view(self, channel, character, known, entry):
        """An unselected character's own saved state: no coordinator activity or Twitch status."""
        if character not in {r['id'] for r in entry['roster']}:raise LookupError('unknown_character')
        key = ('view', channel, character)
        with self.lock:
            if key not in self.viewed and len(self.viewed) >= MAX_VIEWS:
                self.drop_view(min(self.viewed, key=self.viewed.get))
            self.viewed[key] = time.monotonic(); found = self.views.get(key)
        if found is None:
            self.wake.set();return None
        held = tuple(k if k == r else None for k, r in zip(known, found['revisions']))
        def build(now):
            with self.lock:found = self.views.get(key); entry = self.entries.get(channel)
            if found is None or entry is None:raise LookupError(channel)
            value = refresh(found['public']['player'], now=now, activity=dict(state='historical_session'))
            value = tracked_statistics(value, found['public']['tracked'], now=now, pace_as_of=datetime.fromisoformat(found['card']['recent_as_of']))
            value.update(activity=public(value['activity']), twitch=dict(status='not_applicable', reason='inactive_character'))
            value['character'] = self.alias_character(channel, value.get('character'))
            previous=self.previous_usernames.get(channel)
            if previous:value['previous_usernames']=list(previous)
            return self.sections(dict(player=value, roster=self.roster(channel, entry, now), view=dict(character_id=character, current=False)), found, held, now)
        try:return self.present((*key, held[0] is not None, held[1] is not None), build, json.dumps(held))
        except LookupError:return None

    def history(self, channel):
        if self.entry(channel) is None:return None
        def build(now):
            entry = self.entry(channel)
            if entry is None:raise LookupError(channel)
            body=dict(entry['public']['tracked'], served_at=utc(now))
            if entry.get('restored'):body['publication']=dict(state='restored',computed_at=entry['built_at'],updating=True)
            return encode(body)
        try:return self.present(('history', channel), build)
        except LookupError:return None
