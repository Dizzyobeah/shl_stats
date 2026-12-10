// Minimal service worker: Chrome/Android want one with a fetch handler before offering install.
// It does not cache anything; the app needs the live websocket and database anyway.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});
