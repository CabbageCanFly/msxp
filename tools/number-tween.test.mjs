import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const source = readFileSync(new URL('../src/exp_tracker/web/number-tween.js', import.meta.url), 'utf8');
const format = n => n == null ? '—' : Math.round(n).toLocaleString('en-US');
function page() {
  let now = 0, next = 0;
  const frames = new Map(), jobs = [], events = {}, motion = {matches: false, addEventListener: (_, fn) => { events.motion = fn; }};
  const document = {hidden: false, addEventListener: (name, fn) => { events[name] = fn; }};
  const context = vm.createContext({document, performance: {now: () => now}, innerWidth: 800, innerHeight: 600,
    matchMedia: () => motion, queueMicrotask: fn => jobs.push(fn), requestAnimationFrame: fn => { frames.set(++next, fn); return next; },
    cancelAnimationFrame: id => frames.delete(id)});
  vm.runInContext(source, context);
  const flush = () => { while (jobs.length) jobs.shift()(); };
  const step = at => { now = at; const callbacks = [...frames.values()]; frames.clear(); callbacks.forEach(fn => fn(at)); };
  const node = () => ({isConnected: true, textContent: '', attributes: {}, setAttribute(k, v) { this.attributes[k] = v; },
    getBoundingClientRect() { return this.bounds ?? {left: 0, top: 0, right: 100, bottom: 20, width: 100, height: 20}; }});
  return {api: context.NumberTween, context, document, motion, events, frames, flush, step, node};
}

test('first values are immediate; a shared loop tweens updates, ignores repeated polls and stops at the exact target', () => {
  const p = page(), n = p.node(), second = p.node();
  p.api.set(n, 210000, format); p.flush(); assert.equal(n.textContent, '210,000'); assert.equal(p.frames.size, 0);
  p.api.set(second, 20, format); p.flush();
  p.api.set(n, 211500, format); p.api.set(second, 40, format); p.flush();
  assert.equal(n.textContent, '210,000'); assert.equal(n.attributes['aria-label'], '211,500'); assert.equal(p.frames.size, 1);
  p.step(1750); assert.equal(n.textContent, '210,750'); assert.equal(second.textContent, '30');
  p.api.set(n, 211500, format); p.flush(); assert.equal(n.textContent, '210,750');
  p.step(3500); assert.equal(n.textContent, '211,500'); assert.equal(second.textContent, '40'); assert.equal(p.frames.size, 0);
});

test('disabling animation finishes active tweens and snaps pending and repeated updates; enabling restores tweening', () => {
  const p = page(), n = p.node(), bar = p.node();
  assert.equal(p.api.enabled, true);
  p.api.set(n, 100, format); p.api.set(bar, 10, null); p.flush();
  p.api.set(n, 200, format); p.api.set(bar, 20, null); p.flush(); p.step(1750);
  assert.equal(n.textContent, '150'); assert.equal(bar.value, 15);
  p.api.enabled = false;
  assert.equal(n.textContent, '200'); assert.equal(bar.value, 20); assert.equal(p.frames.size, 0);
  p.api.set(n, 200, format); p.flush(); assert.equal(n.textContent, '200');
  p.api.set(n, 300, format); p.flush(); assert.equal(n.textContent, '300'); assert.equal(p.frames.size, 0);
  p.api.enabled = true;
  p.api.set(n, 400, format); p.flush(); p.step(3500); assert.equal(n.textContent, '350');
  p.api.set(n, 500, format); p.api.enabled = false; p.flush();
  assert.equal(n.textContent, '500'); assert.equal(p.frames.size, 0);
});

test('retargeting starts at the visible value, downward corrections work, and unavailable numbers cancel old animations', () => {
  const p = page(), n = p.node();
  p.api.set(n, 100, format); p.flush(); p.api.set(n, 200, format); p.flush(); p.step(1750);
  assert.equal(n.textContent, '150');
  p.api.set(n, 50, format); p.flush(); assert.equal(n.textContent, '150'); p.step(3500); assert.equal(n.textContent, '100');
  p.api.set(n, null, format); p.flush(); p.step(7000); assert.equal(n.textContent, '—'); assert.equal(p.frames.size, 0);
});

test('character and level changes snap, and a patched leaderboard row preserves the current tween', () => {
  const p = page(), live = p.node(), fresh = p.node(); fresh.isConnected = false;
  p.api.set(live, 100, format, 'CharA:60'); p.flush();
  p.api.set(fresh, 200, format, 'CharA:60'); assert.equal(p.api.copy(live, fresh), true); p.flush(); p.step(1750);
  assert.equal(live.textContent, '150');
  p.api.set(fresh, 10, format, 'CharA:61'); p.api.copy(live, fresh); p.flush(); assert.equal(live.textContent, '10');
  p.api.set(fresh, 900, format, 'CharB:61'); p.api.copy(live, fresh); p.flush(); assert.equal(live.textContent, '900');
  assert.equal(p.api.copy(live, {}), false); p.step(7000); assert.equal(p.frames.size, 0);
});

test('hidden pages, reduced motion, offscreen and unsafe values do not start animation work', () => {
  for (const mode of ['hidden', 'reduced', 'offscreen', 'unsafe']) {
    const p = page(), n = p.node(); p.api.set(n, 10, format); p.flush();
    if (mode === 'hidden') p.document.hidden = true;
    if (mode === 'reduced') p.motion.matches = true;
    if (mode === 'offscreen') n.bounds = {left: 0, right: 100, top: 700, bottom: 720, width: 100, height: 20};
    const target = mode === 'unsafe' ? Number.MAX_SAFE_INTEGER + 1 : 20;
    p.api.set(n, target, format); p.flush(); assert.equal(n.textContent, format(target)); assert.equal(p.frames.size, 0);
  }
  const p = page(), n = p.node(); p.api.set(n, 10, format); p.flush(); p.api.set(n, 20, format); p.flush();
  p.document.hidden = true; p.events.visibilitychange(); assert.equal(n.textContent, '20'); assert.equal(p.frames.size, 0);
});

test('local duration is half a second; EXP bars and text finish together; removed nodes stop receiving frames', () => {
  const p = page(), n = p.node(), bar = p.node(); p.api.duration = 500;
  p.api.set(n, 10, format, '60'); p.api.set(bar, 10, null, '60'); p.flush();
  p.api.set(n, 20, format, '60'); p.api.set(bar, 20, null, '60'); p.flush(); p.step(250);
  assert.equal(n.textContent, '15'); assert.equal(bar.value, 15);
  p.step(500); assert.equal(n.textContent, '20'); assert.equal(bar.value, 20); assert.equal(p.frames.size, 0);
  p.api.set(n, 30, format, '60'); p.flush(); n.isConnected = false; p.step(1000); assert.equal(p.frames.size, 0);
});

test('customized overlay stats animate only the final metric in a render and respect the frame-rate cap', () => {
  const p = page(), n = p.node(); p.api.set(n, 100, format, 'gain'); p.flush();
  p.api.set(n, 6000, format, 'rate'); p.api.set(n, 200, format, 'gain'); p.flush();
  assert.equal(n.textContent, '100'); p.step(1750); assert.equal(n.textContent, '150');
  p.step(1760); assert.equal(n.textContent, '150'); p.step(3500); assert.equal(n.textContent, '200');
});

test('30 and 60 FPS caps keep their cadence on 60 and 144 Hz displays without extending the tween', () => {
  for (const hz of [60, 144]) for (const fps of [30, 60]) {
    const p = page(), n = p.node(); let paints = 0;
    assert.equal(p.api.fps, 30);
    p.api.fps = fps; p.api.duration = 500;
    const count = value => { paints++; return String(Math.round(value)); };
    p.api.set(n, 0, count); p.flush(); p.api.set(n, 1000, count); p.flush(); paints = 0;
    for (let i = 1; i <= hz; i++) p.step(i * 1000 / hz);
    assert.ok(paints >= fps / 2 - 1 && paints <= fps / 2 + 2, `${fps} FPS on ${hz} Hz painted ${paints} frames`);
    assert.equal(n.textContent, '1000'); assert.equal(p.frames.size, 0);
  }
});
