// Increment the version when changing any bundled asset.
const PREFIX = 'duo-games:' + self.registration.scope + ':';
const CACHE = PREFIX + '10';
const CORE = ['./', 'index.html', 'games/', 'games/index.html', 'games/shared/duo.js', 'games/shared/save.js', 'games/shared/party.js', 'games/shared/hub.js', 'games/shared/vfix.js', 'games/shared/fonts/fonts.css', 'games/shared/fonts/Nunito.woff', 'games/shared/fonts/RuslanDisplay.woff', 'games/shared/fonts/PressStart2P.woff', 'games/shared/fonts/RussoOne.woff', 'games/shared/fonts/Oswald.woff', 'games/shared/fonts/PTSansCaption-Regular.woff', 'games/shared/fonts/PTSansCaption-Bold.woff', 'games/shared/fonts/Caveat.woff', 'games/shared/fonts/RubikMonoOne.woff', 'games/shared/fonts/Rubik.woff', 'games/check.html', 'games/shared/vendor/qrcode.js', 'games/shared/vendor/jsQR.js',
  'games/morskoy-boy/', 'games/zabeg/', 'games/artilleriya/', 'games/risuy/'];

for (const game of ['', 'games/', 'games/morskoy-boy/', 'games/zabeg/', 'games/artilleriya/', 'games/risuy/']) {
  CORE.push(game + 'manifest.webmanifest');
  if (game && game !== 'games/') CORE.push(game + 'index.html');
}
for (const name of ['java-game', 'ogon-i-voda', 'morskoy-boy', 'zabeg', 'artilleriya', 'risuy']) {
  for (const size of [180, 192, 512]) CORE.push('games/icons/' + name + '-' + size + '.png');
}
const urls = new Set(CORE.map(path => new URL(path, self.registration.scope).href));

self.addEventListener('install', event => {
  // Install atomically so a broken download leaves the previous version usable.
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await cache.addAll([...urls].map(url => new Request(url, { cache: 'reload' })));
    await self.skipWaiting();
  })());
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(k => k.startsWith(PREFIX) && k !== CACHE).map(k => caches.delete(k)));
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  url.search = '';
  url.hash = '';
  if (!urls.has(url.href)) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const cached = await cache.match(url.href);
    if (cached) return cached;
    const response = await fetch(url.href);
    if (response.ok) await cache.put(url.href, response.clone()).catch(() => {});
    return response;
  })());
});
self.addEventListener('message', event => {
  if (event.data !== 'offline-check' || !event.ports[0]) return;
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    const saved = new Set((await cache.keys()).map(r => r.url));
    event.ports[0].postMessage([...urls].every(url => saved.has(url)));
  })());
});
