// Shared overlay palette and URL validation for public and browser-local views.
// A classic script as well as a side-effect module, following overlay-stats.js.
(() => {
const OVERLAY_COLORS = ['background', 'header', 'graph', 'bar', 'text', 'level', 'badge', 'accent'];
const THEME_COLORS = {night: {background: '232c3e', header: '995c2c', graph: 'ffc56b', bar: 'a6ef2e', text: 'ffc56b', level: 'ffc56b', badge: '2b354a'},
  day: {background: 'fff9e9', header: '8a6440', graph: 'a8520a', bar: '7fcc12', text: 'a8520a', level: 'ffb534', badge: '6e5139'},
  red: {background: '301f26', header: '8c3547', graph: 'ff9b9b', bar: 'ef6575', text: 'ffb4b4', level: 'ffd5bd', badge: '542b38'},
  green: {background: '1c3029', header: '32684e', graph: '8fe0b2', bar: '70ce82', text: 'b1ebc6', level: 'e4f3b0', badge: '294b3b'},
  blue: {background: '1d2b40', header: '335e91', graph: '8fc9ff', bar: '66b5ef', text: 'b4d9ff', level: 'd4e9ff', badge: '2b4566'},
  purple: {background: '2a233b', header: '62458c', graph: 'c4a1ff', bar: 'ad87ef', text: 'dbc4ff', level: 'f1d5ff', badge: '45335e'}};

function headerInk(hex) {
  const rgb = hex.match(/../g).map((c) => { const s = parseInt(c, 16) / 255; return s <= .04045 ? s / 12.92 : ((s + .055) / 1.055) ** 2.4; });
  return .2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2] > .179 ? 'dark' : 'light';
}

function randomOverlayColors() {
  const hue = Math.random() * 360, accent = hue + (Math.random() < .5 ? 30 : 180);
  const style = Math.floor(Math.random() * 3), light = style === 1, vibrant = style === 2, tone = Math.random();
  const hex = (h, s, l) => {
    h = (h % 360 + 360) % 360; s /= 100; l /= 100;
    const a = s * Math.min(l, 1 - l);
    return [0, 8, 4].map((n) => { const k = (n + h / 30) % 12; return Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, '0'); }).join('');
  };
  // Light palettes use deep values; dark and vibrant palettes use pale values for contrast.
  return {background: hex(hue, light || vibrant ? 55 : 28, light ? 94 + tone * 3 : (vibrant ? 12 : 10) + tone * (vibrant ? 4 : 6)),
    header: hex(hue, vibrant ? 80 : 50, light ? 78 : vibrant ? 43 : 30), badge: hex(hue, vibrant ? 55 : 30, light ? 88 : 20 + tone * (vibrant ? 1 : 3)),
    graph: hex(accent, vibrant ? 95 : 80, light ? 30 : vibrant ? 76 : 72), bar: hex(accent, vibrant ? 95 : 80, light ? 40 : vibrant ? 55 : 58),
    text: hex(accent, 75, light ? 24 : 82), level: hex(accent, 85, light ? 20 : 88)};
}

function options(search, choices) {
  const q = new URLSearchParams(search), options = {};
  for (const [key, allowed] of Object.entries(choices)) options[key] = allowed.includes(q.get(key)) ? q.get(key) : allowed[0];
  if (options.interval === '1800') { if (!['720', '1440'].includes(options.range)) options.range = '1440'; }
  else if (['720', '1440'].includes(options.range)) options.range = '60';
  for (const key of OVERLAY_COLORS) if (/^[0-9a-f]{6}$/i.test(q.get(key) ?? '')) options[key] = q.get(key).toLowerCase();
  return options;
}
globalThis.OverlayStyle = {colors: OVERLAY_COLORS, themes: THEME_COLORS, headerInk, randomOverlayColors, options};
})();
