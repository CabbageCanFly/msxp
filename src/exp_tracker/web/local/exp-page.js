// The /exp-table page (exp-table.html): the town scenery and the level planner beside the table, from the same
// modules /local uses. Scenery "off" is remembered like the Twitch pages (localStorage 'scenery'), so it carries over.
import {setScenery} from './scenery.js';
import {openPlanner} from './level-plan.js';

const $ = (id) => document.getElementById(id);
// One request per visit, like /local's (app.js), to a path the API host answers with 404: its access log is how
// /exp-table visits are counted. It carries nothing (no cookies, no data); only the deployed site names an API origin.
const api = document.documentElement.dataset.api;
if (api) fetch(`${api}/ping/exp-table`, {mode: 'no-cors', cache: 'no-store', credentials: 'omit'}).catch(() => {});
// The header fades in on the session's first page, as on the Twitch pages (product.js); the boards wait for the planner.
try {
  if (!sessionStorage.getItem('site-intro-seen')) document.body.dataset.intro = 'true';
  sessionStorage.setItem('site-intro-seen', 'true');
} catch {}  // Storage can be unavailable; the header stays visible.
let on = (() => { try { return localStorage.getItem('scenery') !== 'off'; } catch { return true; } })();
function show() {
  setScenery(on);
  for (const id of ['scenery-toggle', 'scenery-toggle-about']) {
    $(id).setAttribute('aria-pressed', String(on));
    $(id).title = on ? 'Hide town background, mobs and animations' : 'Show town background, mobs and animations';
  }
}
for (const id of ['scenery-toggle', 'scenery-toggle-about']) $(id).addEventListener('click', () => {
  on = !on;
  try { if (on) localStorage.removeItem('scenery'); else localStorage.setItem('scenery', 'off'); } catch {}  // Storage can be unavailable.
  show();
});
show();

const table = await fetch('/static/local/community-exp.json').then((r) => r.ok ? r.json() : null).catch(() => null);
if (table) openPlanner($('planner-body'), table, {});
else $('planner-body').textContent = 'The planner could not load the EXP table. The table on this page is complete.';
// Paint the hidden state first, then fade the boards in (product.css; shown anyway after 2 s if this never runs).
requestAnimationFrame(() => requestAnimationFrame(() => { delete document.body.dataset.loading; }));
