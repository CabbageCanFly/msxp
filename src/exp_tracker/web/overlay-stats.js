// Shared stat choices for the public Browser Source and local Window Capture overlays.
(() => {
  const metrics = {rate: 'EXP / hour', percent: '% / hour', gain: 'EXP earned', eta: 'Next level ETA', mesoRate: 'Mesos / hour', mesos: 'Mesos earned'};
  const counts = {card: 4, bar: 4, rates: 4, live: 5};
  const hideable = ['card', 'bar', 'rates'];
  const hiddenStats = (options, layout = options.layout) => new Set([...new Set((options[`${layout}hide`] ?? '').split(',').filter(i => /^[1-4]$/.test(i)))].slice(0, 3));
  const statCount = options => (counts[options.layout] ?? 4) - hiddenStats(options).size;
  // Keep room for the title and optional icon when only one stat remains.
  const statWidth = (options, fallback = 500) => hideable.includes(options.layout) ? Math.max(170, 125 * statCount(options)) : fallback;
  const levelMode = options => hideable.includes(options.layout) && statCount(options) === 1 ? 'off' : options.showlevel ?? 'on';
  const windows = (metric, local) => ['5', '10', '15', '30', '60', ...(['gain', 'mesos'].includes(metric) ? ['1440', ...(local && metric === 'gain' ? ['session'] : [])] : [])];
  const keys = (local) => Object.entries(counts).filter(([layout]) => local || layout !== 'live').flatMap(([layout, count]) => Array.from({length: count}, (_, i) => `${layout}${i + 1}`));
  function read(search, local = false) {
    const q = new URLSearchParams(search), result = {};
    for (const key of keys(local)) {
      const value = q.get(key), [metric, window] = (value ?? '').split(':');
      if (Object.hasOwn(metrics, metric) && (local || !metric.startsWith('meso')) && windows(metric, local).includes(window) && value === `${metric}:${window}`) result[key] = value;
    }
    for (const layout of hideable) {
      const key = `${layout}hide`, hidden = hiddenStats({[key]: q.get(key) ?? ''}, layout);
      if (hidden.size) result[key] = [...hidden].sort().join(',');
    }
    return result;
  }
  function query(q, options, local = false) {
    for (const key of keys(local)) if (options[key]) q.set(key, options[key]);
    for (const layout of hideable) {
      const hidden = hiddenStats(options, layout);
      if (hidden.size) q.set(`${layout}hide`, [...hidden].sort().join(','));
    }
  }
  const timeLabel = (window) => window === 'session' ? 'session' : window === '1440' ? '24 h' : `${window} min`;
  const label = (metric, window) => metric === 'eta' ? 'NEXT LEVEL' : metric === 'gain' ? (window === 'session' ? 'This session' : `Last ${timeLabel(window)}`) : `${{rate:'EXP/h', percent:'%/h', gain:'EXP', mesoRate:'Mesos/h', mesos:'Mesos'}[metric]} · ${timeLabel(window)}`;
  function statCells(doc, layout) {
    return layout === 'live' ? ['live-rate', 'live-eta', 'live-other', 'live-percent', 'live-exp'].map(id => doc.getElementById(id))
      : Array.from(doc.querySelectorAll(layout === 'rates' ? '.rate-stats strong' : '.general-stats strong'));
  }
  function previewHighlight(layout, index) {
    const doc = document.getElementById('overlay-preview')?.contentDocument;
    if (!doc) return;
    for (const area of doc.querySelectorAll('[data-stat-highlight]')) delete area.dataset.statHighlight;
    const area = index == null ? null : statCells(doc, layout)[index - 1]?.parentElement;
    if (area) area.dataset.statHighlight = 'true';
  }
  function editor(root, options, local, changed) {
    if (!root) return;
    const layout = options.layout;
    root.hidden = !counts[layout];
    if (root.hidden) { previewHighlight(null, null); return; }
    const selections = Array.from({length: counts[layout]}, (_, i) => options[`${layout}${i + 1}`]);
    const canHide = hideable.includes(layout), hidden = hiddenStats(options), customized = selections.some(Boolean) || canHide && hidden.size > 0;
    const shown = selections.filter((_, i) => !canHide || !hidden.has(String(i + 1)));
    const overlap = shown.includes('rate:60') && shown.includes('gain:60')
      ? '60m EXP/h and Last 60 min can show the same number when a full hour is tracked.' : '';
    function visibility() {
      if (!canHide) return;
      const hidden = hiddenStats(options);
      for (const row of root.querySelectorAll('.stat-edit-row')) {
        const off = hidden.has(row.dataset.slot), [name, metric, period, toggle] = row.children;
        row.dataset.statHidden = String(off); metric.disabled = off; period.disabled = off || metric.value === 'default';
        toggle.textContent = off ? 'Show' : 'Hide'; toggle.disabled = !off && hidden.size === 3;
        toggle.setAttribute('aria-label', `${off ? 'Show' : 'Hide'} ${name.textContent}`);
        toggle.title = toggle.disabled ? 'At least one stat must remain visible.' : '';
      }
    }
    if (root.dataset.layout === layout) {
      const reset = root.querySelector('.stat-reset'), note = root.querySelector('.stat-overlap');
      if (reset) reset.disabled = !customized;
      if (note && note.textContent !== overlap) note.textContent = overlap;
      visibility();
      return;
    }
    previewHighlight(null, null);
    root.dataset.layout = layout;
    const rows = document.createElement('div'); rows.className = 'stat-edit-rows';
    rows.dataset.hideable = String(canHide);
    for (let i = 1; i <= counts[layout]; i++) {
      const key = `${layout}${i}`, row = document.createElement('div'); row.className = 'stat-edit-row';
      row.dataset.slot = String(i);
      const name = document.createElement('label'), metric = document.createElement('select'), window = document.createElement('select');
      metric.id = `stat-${key}`; name.htmlFor = metric.id;
      name.textContent = layout === 'live' ? ['Main', 'Top right', 'Bottom left', 'Bottom middle', 'Bottom right'][i - 1] : `Stat ${i}`;
      metric.setAttribute('aria-label', `${name.textContent}: statistic`); window.setAttribute('aria-label', `${name.textContent}: time window`);
      for (const [value, text] of [['default', 'Default'], ...Object.entries(metrics).filter(([m]) => local || !m.startsWith('meso'))]) {
        const option = document.createElement('option'); option.value = value; option.textContent = text; metric.append(option);
      }
      const [chosen, period = '15'] = (options[key] ?? 'default').split(':'); metric.value = chosen;
      function periods(preferred) {
        row.dataset.metric = metric.value;
        const hourly = ['rate', 'percent', 'mesoRate'].includes(metric.value);
        const rateHint = 'Lookback window used to calculate the hourly rate.';
        window.setAttribute('aria-description', hourly ? rateHint : metric.value === 'eta' ? 'EXP/hour lookback used to calculate the next-level ETA.' : '');
        window.replaceChildren(); window.disabled = metric.value === 'default';
        window.title = window.disabled ? 'Uses the layout default time window.' : hourly ? rateHint : '';
        if (window.disabled) {
          const option = document.createElement('option'); option.value = 'auto'; option.textContent = 'Auto'; window.append(option); return;
        }
        for (const value of windows(metric.value, local)) {
          const option = document.createElement('option'); option.value = value; option.textContent = value === 'session' ? 'Session' : value === '1440' ? '24h' : metric.value === 'eta' ? `${value}m pace` : `${value}m`; window.append(option);
        }
        window.value = windows(metric.value, local).includes(preferred) ? preferred : metric.value === 'eta' ? '5' : '15';
      }
      periods(period);
      function save() { if (metric.value === 'default') delete options[key]; else options[key] = `${metric.value}:${window.value}`; changed(); }
      metric.addEventListener('change', () => { periods(metric.value === 'eta' ? '5' : window.value); save(); }); window.addEventListener('change', save);
      let hovered = false, focused = false;
      const highlight = () => previewHighlight(layout, hovered || focused ? i : null);
      row.addEventListener('mouseenter', () => { hovered = true; highlight(); });
      row.addEventListener('mouseleave', () => { hovered = false; highlight(); });
      row.addEventListener('focusin', () => { focused = true; highlight(); });
      row.addEventListener('focusout', event => { focused = row.contains(event.relatedTarget); highlight(); });
      row.append(name, metric, window);
      if (canHide) {
        const toggle = document.createElement('button'); toggle.type = 'button'; toggle.className = 'stat-visibility'; toggle.textContent = 'Hide';
        toggle.addEventListener('click', () => {
          const hidden = hiddenStats(options), slot = String(i);
          if (hidden.has(slot)) hidden.delete(slot);
          else if (hidden.size < 3) hidden.add(slot);
          else return;
          if (hidden.size) options[`${layout}hide`] = [...hidden].sort().join(','); else delete options[`${layout}hide`];
          changed();
        });
        row.append(toggle);
      }
      rows.append(row);
    }
    const note = document.createElement('p'); note.className = 'stat-overlap';
    note.setAttribute('role', 'status'); note.textContent = overlap; rows.append(note);
    const title = document.createElement('span'); title.textContent = 'Stats';
    const reset = document.createElement('button'); reset.type = 'button'; reset.className = 'stat-reset'; reset.textContent = 'Reset';
    reset.setAttribute('aria-label', 'Reset stats to default for this layout'); reset.disabled = !customized;
    reset.addEventListener('click', () => {
      for (let i = 1; i <= counts[layout]; i++) delete options[`${layout}${i}`];
      if (canHide) delete options[`${layout}hide`];
      delete root.dataset.layout; changed();
    });
    title.append(reset); root.replaceChildren(title, rows);
    visibility();
  }
  function fitHeader() {
    if (!globalThis.getComputedStyle) return;
    const body = document.body;
    delete body.dataset.headerCrowded;
    if (!hideable.includes(body.dataset.layout) || body.dataset.statCount === '4' || body.dataset.title === 'none' || body.dataset.name === 'none') return;
    const header = document.querySelector('#card > header'), identity = header?.querySelector('.identity');
    if (!identity) return;
    const visible = element => getComputedStyle(element).display !== 'none';
    const names = [...identity.children].filter(visible), others = [...header.children].filter(e => e !== identity && visible(e));
    const style = getComputedStyle(header), gap = parseFloat(style.columnGap) || 0, nameGap = parseFloat(getComputedStyle(identity).columnGap) || 0;
    const required = names.reduce((sum, e) => sum + e.scrollWidth, 0) + Math.max(0, names.length - 1) * nameGap
      + others.reduce((sum, e) => sum + e.getBoundingClientRect().width, 0) + others.length * gap;
    const available = header.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    body.dataset.headerCrowded = String(required > available);
  }
  function apply(options) {
    const hidden = hiddenStats(options);
    document.body.dataset.statCount = String(statCount(options));
    document.body.dataset.showlevel = levelMode(options);
    if (hideable.includes(options.layout)) statCells(document, options.layout).forEach((cell, i) => { if (cell) cell.parentElement.hidden = hidden.has(String(i + 1)); });
    fit();
  }
  let watchedLabel = null;
  function fitBar() {
    if (!globalThis.getComputedStyle) return;
    const label = document.querySelector('.progress-label');
    if (!label) return;
    delete label.dataset.percentageOnly;
    const children = [...label.children];
    for (const child of children) child.style.removeProperty('font-size');
    if (document.body.dataset.layout !== 'bar' || !label.clientWidth) return;
    if (watchedLabel !== label && globalThis.MutationObserver) {
      // Refit as the EXP/percentage tween changes the text, without a polling loop.
      new MutationObserver(fitBar).observe(label, {childList:true, characterData:true, subtree:true});
      watchedLabel = label;
    }
    const visible = children.filter(e => getComputedStyle(e).display !== 'none');
    const gap = parseFloat(getComputedStyle(label).columnGap) || 0;
    const needed = visible.reduce((sum, e) => sum + e.scrollWidth, 0);
    const available = label.clientWidth - 10 - Math.max(0, visible.length - 1) * gap;
    if (document.body.dataset.statCount === '2') {
      const exp = visible.find(e => e.id === 'exp');
      if (exp && exp.scrollWidth) {
        const room = available - (needed - exp.scrollWidth), base = parseFloat(getComputedStyle(exp).fontSize);
        const size = Math.min(base, base * room / exp.scrollWidth);
        // Keep the percentage readable; drop the EXP number before it needs tiny text.
        if (size < 11) label.dataset.percentageOnly = 'true';
        else if (size < base) exp.style.setProperty('font-size', `${size.toFixed(2)}px`);
        return;
      }
    }
    if (needed > available && available > 0) {
      const sizes = visible.map(e => parseFloat(getComputedStyle(e).fontSize));
      visible.forEach((e, i) => e.style.setProperty('font-size', `${(sizes[i] * available / needed).toFixed(2)}px`));
    }
  }
  function fit() { fitHeader(); fitBar(); }
  globalThis.addEventListener?.('resize', fit);
  globalThis.document?.fonts?.ready?.then(fit);
  const originals = new WeakMap();
  function render(options, resolve, scope = '') {
    apply(options);
    const layout = options.layout;
    const cells = statCells(document, layout);
    cells.forEach((cell, i) => {
      if (!cell) return;
      const caption = cell.parentElement.querySelector('span'), choice = options[`${layout}${i + 1}`];
      if (!caption) return;
      if (!originals.has(caption)) originals.set(caption, caption.textContent);
      if (!choice) { if (caption.dataset.customStat) { caption.textContent = originals.get(caption); delete caption.dataset.customStat; } return; }
      const [metric, window] = choice.split(':');
      caption.textContent = label(metric, window); caption.dataset.customStat = 'true'; caption.title = caption.textContent;
      const result = resolve(metric, window);
      if (result && typeof result === 'object') NumberTween.set(cell, result.value, v => v == null ? '—' : result.format(v), `${scope}:${layout}:${choice}`);
      else { NumberTween.clear(cell); cell.textContent = result ?? '—'; }
      cell.title = `${caption.textContent}: ${cell.textContent}`;
      cell.dataset.size = cell.textContent.length > 8 ? 'long' : 'normal'; cell.dataset.paused = 'false';
    });
  }
  globalThis.OverlayStats = {read, query, editor, render, label, apply, statCount, statWidth, levelMode};
})();
