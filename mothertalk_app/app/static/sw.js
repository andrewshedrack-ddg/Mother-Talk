/* MotherTalk service worker: installable PWA + offline cache.
   Pages are always fetched fresh from the server (network first),
   so a change on the server shows at once. Only static files
   (CSS, JS, images), audio clips and story data are served from
   the cache, and only when the server cannot be reached do pages
   fall back to the cached home page. */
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
    // A page (home, login, register, admin, stories, dashboard):
    // always go to the server first. Only when the server cannot
    // be reached do we show the cached home page instead.
    e.respondWith(
      fetch(e.request).catch(function () { return caches.match("/"); })
    );
    return;
  }
  // Static files, audio and story data: serve from the cache when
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
