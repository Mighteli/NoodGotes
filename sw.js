// NoodGotes service worker – keeps the app usable offline and updates it when online.
const V = 'noodgotes-ef82479808';
const CORE = ["./", "index.html", "manifest.webmanifest", "lib/pdf.min.js", "lib/pdf.worker.min.js", "lib/pdf-lib.min.js", "fonts/fonts.css", "fonts/figtree-latin-400-normal.woff2", "fonts/figtree-latin-500-normal.woff2", "fonts/figtree-latin-600-normal.woff2", "fonts/figtree-latin-700-normal.woff2", "fonts/figtree-latin-800-normal.woff2", "fonts/caveat-latin-500-normal.woff2", "fonts/caveat-latin-600-normal.woff2", "fonts/caveat-latin-700-normal.woff2", "fonts/source-serif-4-latin-400-normal.woff2", "fonts/source-serif-4-latin-600-normal.woff2", "fonts/source-serif-4-latin-700-normal.woff2", "fonts/nunito-latin-400-normal.woff2", "fonts/nunito-latin-700-normal.woff2", "fonts/oswald-latin-400-normal.woff2", "fonts/oswald-latin-700-normal.woff2", "fonts/jetbrains-mono-latin-400-normal.woff2", "fonts/jetbrains-mono-latin-700-normal.woff2", "fonts/merriweather-latin-400-normal.woff2", "fonts/merriweather-latin-700-normal.woff2", "fonts/playfair-display-latin-400-normal.woff2", "fonts/playfair-display-latin-700-normal.woff2", "fonts/patrick-hand-latin-400-normal.woff2", "fonts/kalam-latin-400-normal.woff2", "fonts/kalam-latin-700-normal.woff2", "fonts/indie-flower-latin-400-normal.woff2", "fonts/shadows-into-light-latin-400-normal.woff2", "fonts/gochi-hand-latin-400-normal.woff2", "fonts/permanent-marker-latin-400-normal.woff2", "fonts/comic-neue-latin-400-normal.woff2", "fonts/comic-neue-latin-700-normal.woff2", "fonts/amatic-sc-latin-400-normal.woff2", "fonts/amatic-sc-latin-700-normal.woff2", "icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png", "karten/E10.webp", "karten/E7.webp", "karten/E8.webp", "karten/E9.webp", "karten/EA.webp", "karten/EK.webp", "karten/EO.webp", "karten/EU.webp", "karten/G10.webp", "karten/G7.webp", "karten/G8.webp", "karten/G9.webp", "karten/GA.webp", "karten/GK.webp", "karten/GO.webp", "karten/GU.webp", "karten/H10.webp", "karten/H7.webp", "karten/H8.webp", "karten/H9.webp", "karten/HA.webp", "karten/HK.webp", "karten/HO.webp", "karten/HU.webp", "karten/S10.webp", "karten/S7.webp", "karten/S8.webp", "karten/S9.webp", "karten/SA.webp", "karten/SK.webp", "karten/SO.webp", "karten/SU.webp", "karten/back.webp"];
self.addEventListener('install', e => { e.waitUntil(caches.open(V).then(c => c.addAll(CORE)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('noodgotes-') && k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
function fresh(req, key) {
  // network first (newest version when online), cache as soon as the network is slow or gone
  return new Promise(resolve => {
    let done = false;
    const fromCache = () => caches.match(key, {ignoreSearch: true}).then(r => { if (r && !done) { done = true; resolve(r); } return r; });
    const timer = setTimeout(fromCache, 3500);
    fetch(req).then(res => {
      clearTimeout(timer);
      if (res && res.ok) { const copy = res.clone(); caches.open(V).then(c => c.put(key, copy)); }
      if (!done) { done = true; resolve(res); }
    }).catch(() => { clearTimeout(timer); fromCache().then(r => { if (!done) { done = true; resolve(r || Response.error()); } }); });
  });
}
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  if (req.mode === 'navigate' || url.pathname.endsWith('/index.html')) { e.respondWith(fresh(req, 'index.html')); return; }
  if (url.pathname.endsWith('/stundenplan.json')) { e.respondWith(fresh(req, 'stundenplan.json')); return; }
  e.respondWith(caches.match(req, {ignoreSearch: true}).then(hit => hit || fetch(req).then(res => {
    if (res && res.ok) { const copy = res.clone(); caches.open(V).then(c => c.put(req, copy)); }
    return res;
  })));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  if (!e.notification.data || e.notification.data.nood !== 'lernplan') return;
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(cs => {
    for (const c of cs) { if ('focus' in c) { c.postMessage({nood: 'lernplan'}); return c.focus(); } }
    return self.clients.openWindow('./#lernplan');
  }));
});
