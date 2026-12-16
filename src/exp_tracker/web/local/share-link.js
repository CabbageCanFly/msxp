// The installed app (display-mode: standalone) has no address bar to share from, so its masthead shows a share
// button (in each page's HTML, CSS shows it only there), as the big apps do. Phones open the system share sheet
// (it has Copy too); mice copy the link. Loaded by every page with a masthead (tracker, player, EXP table, local).
const button = document.querySelector('.masthead .share-icon'), status = button?.nextElementSibling;
let timer;
const copied = (on) => { button.dataset.copied = String(on); status.textContent = on ? 'Link copied' : ''; };
const sheet = () => navigator.share({ title: document.title, url: location.href }).catch(() => {});  // Closing the sheet rejects.
button?.addEventListener('click', () => {
  if (navigator.share && matchMedia('(pointer: coarse)').matches) { sheet(); return; }
  navigator.clipboard.writeText(location.href).then(() => { copied(true); clearTimeout(timer); timer = setTimeout(() => copied(false), 1600); },
    () => navigator.share && sheet());
});
