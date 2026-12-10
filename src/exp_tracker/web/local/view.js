import '../number-tween.js';
import '../overlay-stats.js';
import '../overlay-style.js';
// View model and overlay options shared by the local dashboard and the pop-out overlay.
import {eta, intervals, requirement, sessionStats, windowStats} from './exp.js';

NumberTween.duration = 500;  // Local capture can update every second.
NumberTween.fps = 60;

export const CHANNEL = 'msxp-local';
export const WINDOWS = [5, 10, 15, 30, 60];

const integer = new Intl.NumberFormat('en-US');
export const exp = (n) => n == null ? '—' : integer.format(Math.round(n));
export const percent = (bp) => bp == null ? '—' : (bp / 100).toFixed(2) + '%';

export function duration(seconds) {
  if (seconds == null || !isFinite(seconds)) return '—';
  const s = Math.max(0, Math.round(seconds)), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return h >= 24 ? `${Math.floor(h / 24)}d ${h % 24}h` : h ? `${h}h ${m}m` : m ? `${m}m` : `${s}s`;
}

export const slug = (job) => job.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
export const jobIcon = (job) => `/static/jobs/${slug(job)}.png`;
// Names and icons from data/jobs.json (Beginner, first and second jobs).
export const JOBS = ['Beginner', 'Swordsman', 'Fighter', 'Page', 'Spearman', 'Magician', 'Wizard (Fire, Poison)', 'Wizard (Ice, Lightning)',
  'Cleric', 'Archer', 'Hunter', 'Crossbowman', 'Rogue', 'Assassin', 'Bandit'];

/**
 * Everything both pages display, from a character record and its accepted readings (oldest first).
 * Rates need 80 % coverage of their window; until then the session's rate so far is shown, labelled
 * as such, while `live`. `levelOnly` counts only EXP earned at the current level (the 24h total includes all).
 */
export function summarize(table, character, readings, now, window = 15, {sessionId = null, levelOnly = false, live = false} = {}) {
  const last = character?.last ?? null, all = intervals(readings);
  const scoped = levelOnly && last ? all.filter((it) => it.level === last.level) : all;
  const current = sessionId ?? readings.at(-1)?.sessionId ?? null;
  const session = sessionStats(scoped.filter((it) => it.sessionId === current));
  const rates = Object.fromEntries(WINDOWS.map((m) => [m, windowStats(scoped, now, m * 60)]));
  const selected = rates[window] ?? rates[15];
  // "So far" only describes a session that is still running, never an old one.
  const early = live && !selected.ok && session.perHour != null;
  const perHour = selected.ok ? selected.perHour : early ? session.perHour : null;
  const total = last && requirement(table, last.level);
  const recent = windowStats(scoped, now, 300), day = windowStats(all, now, 86400);
  return {
    name: character?.name ?? '', job: character?.job ?? '', last, total,
    progress: last && total ? Math.min(100, last.exp / total * 100) : last ? last.bp / 100 : 0,
    perHour, window, covered: early ? session.covered : selected.covered, early,
    rates: Object.fromEntries(WINDOWS.map((m) => [m, rates[m].ok ? rates[m].perHour : null])),
    recent: recent.covered > 0 ? recent.gain : null,
    percentPerHour: perHour != null && total ? perHour / total * 100 : null,
    eta: eta(table, last, perHour),
    dayGain: day.covered > 0 ? day.gain : null, dayCovered: day.covered, totalGain: character?.totalGain ?? 0,
    intervals: scoped, allIntervals: all,
    age: last ? (now - last.at) / 1000 : null,
  };
}

/** Pickups for display, from stored rows: mesos and items (largest count first) of the last 24 hours. */
// Items picked up in the last `minutes` (24 hours by default), most first; mesos over the last 24 hours.
export function summarizePickups(rows, now, minutes = 1440) {
  const day = rows.filter((r) => r.at >= now - 86400e3), since = now - minutes * 60e3;
  const items = new Map();
  for (const r of day) if (r.kind === 'item' && r.at >= since) {
    const item = items.get(r.name) ?? {name: r.name, itemId: r.itemId, count: 0};
    item.count += r.count; items.set(r.name, item);
  }
  return {mesosDay: day.reduce((sum, r) => sum + (r.kind === 'mesos' ? r.amount : 0), 0),
    items: [...items.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))};
}

/**
 * What was tracked between two times (inclusive), for removing it: EXP gained, mesos and items. Days
 * older than `detailSince` keep only a daily summary, so those count only when the range covers the
 * whole local day (`oldDays`: their summaries).
 */
export function trackedBetween(readings, pickups, from, to, days = [], detailSince = -Infinity) {
  const inside = (r) => r.at >= from && r.at <= to, gains = readings.filter((r) => inside(r) && r.gain != null);
  const found = pickups.filter(inside), items = summarizePickups(found.filter((r) => r.kind === 'item'), to).items;
  const oldDays = days.filter((d) => {
    const start = new Date(`${d.day}T00:00`), end = new Date(start);
    end.setDate(end.getDate() + 1);
    return +start >= from && +end - 1 <= to && +end <= detailSince;
  });
  return {exp: gains.reduce((sum, r) => sum + r.gain, 0) + oldDays.reduce((sum, d) => sum + (d.gain || 0), 0), expReadings: gains.length, oldDays,
    mesos: found.reduce((sum, r) => sum + (r.kind === 'mesos' ? r.amount : 0), 0), mesoPickups: found.filter((r) => r.kind === 'mesos').length, items};
}

// ---------- overlay options (ported from product.js; same URL parameters as the live overlay) ----------

// Anything unknown falls back to the first choice. 'name' has no Twitch option here; 'bg' is the
// opaque window colour around the card (OBS Window Capture cannot see transparency).
// 'live', 'items', 'focus', 'last' and 'kind' exist only here (the local pop-out): a live EXP or mesos line, and
// the items picked up over the last N minutes, of one category or all. title 'none' leaves the header to the name, as on the site's overlay.
export const OVERLAY_CHOICES = {layout: ['card', 'bar', 'rates', 'chart', 'live', 'items'], title: ['site', 'tracker', 'none'], icon: ['off', 'on'], job: ['off', 'on'], showlevel: ['on', 'off'], focus: ['exp', 'mesos'],
  last: ['1440', '5', '10', '15', '30', '60'], kind: ['all', 'equip', 'use', 'etc'], animation: ['on', 'off'],
  name: ['none', 'character'], theme: ['night', 'day', 'red', 'green', 'blue', 'purple'], bg: ['dark', 'green', 'magenta', 'none'],
  interval: ['60', '300', '1800'], range: ['60', '15', '30', '720', '1440']};
export const {colors: OVERLAY_COLORS, themes: THEME_COLORS, headerInk, randomOverlayColors} = OverlayStyle;
// The pop-out window around each card (5 px each side), measured with the footer hidden.
export const OVERLAY_SIZES = {card: [500, 135], bar: [500, 135], rates: [500, 96], chart: [500, 180], live: [370, 300], items: [370, 203]};
// The pop-out window for options `o`: without a background (bg=none) the card fills it, so it loses the card's
// 5 px margin all round.
// An empty header (no title, no name) is half height: 14 px less (popout.css).
export const compactHeader = (o) => o.title === 'none' && o.name === 'none';
export const overlaySize = (o) => {
  const [defaultWidth, h] = OVERLAY_SIZES[o.layout] ?? OVERLAY_SIZES.card, short = compactHeader(o) ? 14 : 0;
  const w = OverlayStats.statWidth(o, defaultWidth);
  return o.bg === 'none' ? [w - 10, h - 10 - short] : [w, h - short];
};

export function overlayOptions(search) {
  return Object.assign(OverlayStyle.options(search, OVERLAY_CHOICES), OverlayStats.read(search, true));
}

export function overlayQuery(options) {
  const q = new URLSearchParams();
  for (const [key, allowed] of Object.entries(OVERLAY_CHOICES)) if (options[key] !== allowed[0]) q.set(key, options[key]);
  for (const key of OVERLAY_COLORS) if (options[key]) q.set(key, options[key]);
  OverlayStats.query(q, options, true);
  return String(q);
}

export const historyLabel = (o) => `${Number(o.interval) / 60} min · ${o.range === '1440' ? '24h' : o.range === '720' ? '12h' : o.range === '60' ? 'last hour' : `last ${o.range} min`}`;
