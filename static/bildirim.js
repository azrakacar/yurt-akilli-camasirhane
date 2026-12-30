"use strict";

// Bildirime dokununca açık olan sayfaya dönülür, sayfa kapalıysa yeniden açılır.
self.addEventListener("notificationclick", (olay) => {
  olay.notification.close();
  olay.waitUntil(self.clients.matchAll({ type: "window" }).then((sayfalar) =>
    sayfalar.length ? sayfalar[0].focus() : self.clients.openWindow("/")));
});
