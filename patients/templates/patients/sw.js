{% load static %}// Service worker: makes the site installable and keeps the app shell fast.
// Patient data is NEVER cached; pages and documents always come from the server.
var CACHE = "pms-static-v1";

self.addEventListener("install", function (event) {
    self.skipWaiting();
});

self.addEventListener("activate", function (event) {
    event.waitUntil(
        caches.keys().then(function (keys) {
            return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
        }).then(function () { return self.clients.claim(); })
    );
});

self.addEventListener("fetch", function (event) {
    var req = event.request;
    if (req.method !== "GET") return;
    var url = new URL(req.url);
    if (url.origin !== location.origin) return;

    // Static assets (css, js, icons): cache-first
    if (url.pathname.indexOf("/static/") === 0) {
        event.respondWith(
            caches.match(req).then(function (hit) {
                return hit || fetch(req).then(function (res) {
                    var copy = res.clone();
                    caches.open(CACHE).then(function (c) { c.put(req, copy); });
                    return res;
                });
            })
        );
        return;
    }

    // Pages: always go to the network; show a friendly message if offline
    if (req.mode === "navigate") {
        event.respondWith(
            fetch(req).catch(function () {
                return new Response(
                    "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'>" +
                    "<body style='font-family:sans-serif;text-align:center;padding:3rem 1rem;color:#6b4c3a;background:#fefae0'>" +
                    "<h1>You are offline</h1><p>Patient records need an internet connection. " +
                    "Please reconnect and try again.</p></body>",
                    { headers: { "Content-Type": "text/html; charset=utf-8" } }
                );
            })
        );
    }
});
