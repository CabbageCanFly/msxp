// The installed app (display-mode: standalone) has no address bar to share from, so the masthead gets a share
// button there, as the big apps do. Phones open the system share sheet (it has Copy too); mice copy the link.
// Loaded by every page with a masthead (tracker, player, EXP table and local pages).
const about = document.querySelector('.masthead .about-icon');
if (about && matchMedia('(display-mode: standalone)').matches) {
  // Each platform's own share glyph: iOS a box with an up arrow, elsewhere three linked dots.
  const glyph = /iPhone|iPad|Macintosh/.test(navigator.userAgent)
    ? '<path d="M12 3v12M7.5 7.5 12 3l4.5 4.5M8 11H6v10h12V11h-2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    : '<g fill="currentColor"><circle cx="18" cy="5.5" r="2.6"/><circle cx="6" cy="12" r="2.6"/><circle cx="18" cy="18.5" r="2.6"/></g><path d="m8.3 10.8 7.4-4M8.3 13.2l7.4 4" stroke="currentColor" stroke-width="1.8"/>';
  const check = '<path d="m5 12.5 4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>';
  const button = document.createElement('button'), status = document.createElement('span');
  button.type = 'button'; button.className = 'share-icon'; button.title = 'Share this page'; button.setAttribute('aria-label', 'Share this page');
  status.className = 'share-status'; status.setAttribute('aria-live', 'polite');
  const draw = (copied) => { button.innerHTML = `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">${copied ? check : glyph}</svg>`; button.dataset.copied = String(copied); status.textContent = copied ? 'Link copied' : ''; };
  draw(false);
  about.before(button, status);
  let timer;
  const sheet = () => navigator.share({ title: document.title, url: location.href }).catch(() => {});  // Closing the sheet rejects.
  button.addEventListener('click', () => {
    if (navigator.share && matchMedia('(pointer: coarse)').matches) { sheet(); return; }
    navigator.clipboard.writeText(location.href).then(() => { draw(true); clearTimeout(timer); timer = setTimeout(() => draw(false), 1600); },
      () => navigator.share && sheet());
  });
}
