// Aplikace funguje i bez signálu: data se berou nejdřív ze sítě, při výpadku z mezipaměti.
const C="trh-byty-v1";
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil(caches.open(C).then(c=>c.addAll(["./","index.html","manifest.webmanifest","icon.svg"])))});
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
self.addEventListener("fetch",e=>{if(e.request.method!=="GET")return;
  e.respondWith(fetch(e.request).then(r=>{const k=new Request(e.request.url.split("?")[0]);const cp=r.clone();caches.open(C).then(c=>c.put(k,cp));return r})
  .catch(()=>caches.match(e.request.url.split("?")[0])))});
