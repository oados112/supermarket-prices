// פתיחה בלי קליטה: הדף נפתח מיד מהעותק השמור, וברקע נבדק אם יש חדש. העותק נעול בסיסמה כמו הדף עצמו.
const CACHE = 'prices-v1', PAGE = './', EXTRA = ['manifest.webmanifest', 'icon-192.png', 'icon-180.png'];
const FONTS = ['fonts.googleapis.com', 'fonts.gstatic.com'];
let checking = null;

// שומר רק את הדף שלנו, ולא דף כניסה של רשת אלחוטית או הודעת שגיאה. מחזיר true אם הוא חדש
async function refresh() {
  const r = await fetch(PAGE, { cache: 'no-cache' });
  if (!r.ok || r.redirected) return false;
  const c = await caches.open(CACHE), text = await r.clone().text();
  if (!text.includes('const LOCKED = {') || !text.trimEnd().endsWith('</html>')) return false;
  const old = await c.match(PAGE);
  if (old && await old.text() === text) return false;
  await c.put(PAGE, r);
  return !!old;
}
const check = () => checking ??= refresh().then(async isNew => {
  if (isNew) for (const w of await self.clients.matchAll()) w.postMessage('new');
}).catch(() => {}).finally(() => { checking = null; });

self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(refresh().then(async () => (await caches.open(CACHE)).addAll(EXTRA)));
});
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith('prices-') && k !== CACHE) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener('message', e => { if (e.data === 'check') e.waitUntil(check()); });

self.addEventListener('fetch', e => {
  const q = e.request, u = new URL(q.url), here = new URL('./', self.location);
  if (q.method !== 'GET') return;
  if (q.mode === 'navigate' && (u.pathname === here.pathname || u.pathname === here.pathname + 'index.html')) {
    const saved = caches.open(CACHE).then(c => c.match(PAGE));
    e.respondWith(saved.then(r => r || fetch(q)));
    e.waitUntil(saved.then(check));
  } else if (FONTS.includes(u.hostname) || u.origin === here.origin && EXTRA.some(f => u.pathname === here.pathname + f)) {
    e.respondWith(caches.open(CACHE).then(async c => {
      const hit = await c.match(q.url); if (hit) return hit;
      const r = await fetch(q.url, { mode: 'cors', credentials: 'omit' }); if (r.ok) await c.put(q.url, r.clone());
      return r;
    }));
  }
});
