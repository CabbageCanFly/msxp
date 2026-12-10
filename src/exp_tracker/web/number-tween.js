// Presentation only: one idle-free loop for numeric text and EXP bars, never the underlying readings.
(() => {
  const bindings = new WeakMap(), states = new WeakMap(), pending = new Map(), active = new Map();
  const motion = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)');
  let frame = null, queued = false, painted = -Infinity, enabled = true;
  const numeric = value => Number.isFinite(value) && Math.abs(value) <= Number.MAX_SAFE_INTEGER;
  function write(node, value, format) {
    if (!format) { node.value = value ?? 0; return; }
    const text = format(value);
    if (node.textContent !== text) node.textContent = text;
  }
  function clear(node) {
    if (bindings.get(node)?.format) node.removeAttribute?.('aria-label');
    bindings.delete(node); states.delete(node); pending.delete(node); active.delete(node);
  }
  function finish() {
    for (const [node, state] of active) {
      state.value = state.target; write(node, state.value, state.format);
    }
    active.clear();
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
  }
  function tick(now) {
    frame = null;
    if (document.hidden || motion?.matches) { finish(); return; }
    const interval = 1000 / NumberTween.fps;
    const elapsed = now - painted;
    if (elapsed + .001 >= interval) {
      // Retain fractional intervals and tolerate timestamp roundoff to avoid skipped frames.
      painted = Number.isFinite(painted) ? painted + Math.floor((elapsed + .001) / interval) * interval : now;
      const selection = globalThis.getSelection?.();
      for (const [node, state] of active) {
        if (!node.isConnected || selection && !selection.isCollapsed) { active.delete(node); continue; }
        const t = Math.min(1, Math.max(0, (now - state.start) / state.duration));
        const eased = t * t * (3 - 2 * t);
        state.value = t === 1 ? state.target : state.from + (state.target - state.from) * eased;
        write(node, state.value, state.format);
        if (t === 1) active.delete(node);
      }
    }
    if (active.size) frame = requestAnimationFrame(tick);
  }
  function flush() {
    queued = false;
    // Read visibility together before writing any animation frames; no layout reads in the frame loop.
    const updates = [...pending].map(([node, binding]) => {
      const old = states.get(node);
      let animate = enabled && !!old && old.scope === binding.scope && numeric(old.value) && numeric(binding.value)
        && old.target !== binding.value && node.isConnected && !document.hidden && !motion?.matches;
      if (animate) {
        const box = node.getBoundingClientRect();
        animate = box.width > 0 && box.height > 0 && box.bottom > 0 && box.right > 0
          && box.top < innerHeight && box.left < innerWidth;
      }
      return {node, binding, old, animate};
    });
    pending.clear();
    for (const {node, binding, old, animate} of updates) {
      const {value, format, scope} = binding;
      if (old && old.scope === scope && old.target === value) {
        old.format = format; write(node, old.value, format); continue;
      }
      const state = {value: animate ? old.value : value, target: value, from: old?.value, start: performance.now(), duration: NumberTween.duration, format, scope};
      states.set(node, state);
      if (animate) active.set(node, state); else active.delete(node);
      write(node, state.value, format);
    }
    if (active.size && frame === null) frame = requestAnimationFrame(tick);
  }
  function set(node, value, format, scope = '') {
    const binding = {value, format, scope};
    bindings.set(node, binding);
    // Final text is available synchronously for size fitting and tooltips; batching keeps customized overlay
    // stats from animating through the default metric that the same render replaces.
    write(node, value, format);
    if (format) node.setAttribute('aria-label', format(value));
    if (typeof requestAnimationFrame !== 'function' || !node.isConnected) {
      states.set(node, {value, target: value, format, scope}); active.delete(node); return node;
    }
    pending.set(node, binding);
    if (!queued) { queued = true; queueMicrotask(flush); }
    return node;
  }
  function copy(node, fresh) {
    const binding = bindings.get(fresh);
    if (!binding) { clear(node); return false; }
    set(node, binding.value, binding.format, binding.scope); return true;
  }
  globalThis.document?.addEventListener('visibilitychange', () => { if (document.hidden) finish(); });
  motion?.addEventListener('change', () => { if (motion.matches) finish(); });
  globalThis.NumberTween = {set, copy, clear, duration: 3500, fps: 30,
    get enabled() { return enabled; },
    set enabled(value) { enabled = value; if (!enabled) finish(); }};
})();
