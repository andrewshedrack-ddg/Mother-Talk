





var CACHE = "mothertalk-v2";
var CORE = [
  "/static/css/style.css",
  "/static/js/play.js",
  "/static/manifest.json",
  "/static/img/logo.png"
];

self.addEventListener("install", function (e) {
  e.waitUntil(
    caches.open(CACHE).then(function (c) { return c.addAll(CORE); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        if (k !== CACHE) { return caches.delete(k); }
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (e) {
  if (e.request.method !== "GET") { return; }
  var path = new URL(e.request.url).pathname;
  var isStatic = path.indexOf("/static/") === 0 ||
                 path.indexOf("/audio/") === 0 ||
                 path.indexOf("/api/story/") === 0;
  if (!isStatic) {
    
    
    
    e.respondWith(
      fetch(e.request).catch(function () { return caches.match("/"); })
    );
    return;
  }
  
  // present, fetch and store when not.
  e.respondWith(
    caches.match(e.request).then(function (hit) {
      if (hit) { return hit; }
      return fetch(e.request).then(function (res) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(e.request, copy); });
        return res;
      }).catch(function () { return caches.match("/"); });
    })
  );
});
