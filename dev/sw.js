// Service Worker: macht die App offline nutzbar.
// Bei Änderung der CDN-Versionen in index.html: CDN_ASSETS anpassen und CACHE hochzählen.
// Normale Version und DEV-Version (Ordner /dev/) haben je einen eigenen Cache. Beide liegen auf
// derselben Website wie andere Apps (dfoerder.github.io) – beim Aufräumen nur die eigenen löschen.
const IS_DEV = /\/dev\/$/.test(self.registration.scope);
const PREFIX = IS_DEV ? 'lyrics-liste-dev-' : 'lyrics-liste-';
const CACHE = PREFIX + 'v2';
const isOwnCache = k => k.startsWith(PREFIX) && (IS_DEV || !k.startsWith('lyrics-liste-dev-'));

const APP_SHELL = [
  './',
  './manifest.webmanifest',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/apple-touch-icon.png'
];

const CDN_ASSETS = [
  'https://cdnjs.cloudflare.com/ajax/libs/react/18.2.0/umd/react.production.min.js',
  'https://cdnjs.cloudflare.com/ajax/libs/react-dom/18.2.0/umd/react-dom.production.min.js',
  'https://cdnjs.cloudflare.com/ajax/libs/babel-standalone/7.23.9/babel.min.js'
];

// Erst bei Bedarf geladene Bibliotheken (Notenanzeige, PDF-Leser): beim ersten Abruf gespeichert,
// danach aus dem Cache – auch offline
const LAZY_ASSETS = [
  'https://cdn.jsdelivr.net/npm/opensheetmusicdisplay@1.8.9/build/opensheetmusicdisplay.min.js',
  'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js',
  'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js'
];

self.addEventListener('install', event=>{
  event.waitUntil((async ()=>{
    const cache = await caches.open(CACHE);
    await cache.addAll(APP_SHELL);
    await cache.addAll(CDN_ASSETS.map(url=>new Request(url, {mode:'cors'})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event=>{
  event.waitUntil((async ()=>{
    const keys = await caches.keys();
    await Promise.all(keys.filter(k=>isOwnCache(k) && k!==CACHE).map(k=>caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event=>{
  const req = event.request;
  if(req.method!=='GET') return;
  const url = new URL(req.url);

  // CDN-Bibliotheken: versionierte URLs, ändern sich nie → Cache zuerst
  if(CDN_ASSETS.includes(url.href) || LAZY_ASSETS.includes(url.href)){
    event.respondWith(caches.match(req).then(hit=>hit || fetchAndCache(req)));
    return;
  }

  // Gemeinfreie Lieder zum Laden: nicht hier speichern, sie kommen beim Laden in die Sammlung (nur der Katalog bleibt offline da)
  if(url.origin===self.location.origin && url.pathname.includes('/lieder/') && !url.pathname.endsWith('/katalog.json')) return;

  // Eigene Dateien: Netz zuerst (damit Updates sofort ankommen), offline aus dem Cache
  if(url.origin===self.location.origin){
    event.respondWith((async ()=>{
      try{
        return await fetchAndCache(req);
      }catch(e){
        const hit = await (await caches.open(CACHE)).match(req, {ignoreSearch:true});
        if(hit) return hit;
        if(req.mode==='navigate') return (await caches.open(CACHE)).match('./');
        throw e;
      }
    })());
  }
  // Alles andere geht normal ans Netz
});

async function fetchAndCache(req){
  const res = await fetch(req);
  if((res.ok || res.type==='opaque') && !res.redirected){
    const cache = await caches.open(CACHE);
    cache.put(req, res.clone());
  }
  return res;
}
