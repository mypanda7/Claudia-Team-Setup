// Shows pings and opens the chat on a tap. No fetch handler, so it never touches a page's requests.
self.addEventListener('push', (event) => {
  let d = {};
  try {
    d = event.data.json();
  } catch {
    return;
  }
  const id = Number(d.g);
  // The path is built here from a closed list, never taken from the ping: the trusted devices page or a chat's number.
  const path = d.to === 'trusted' ? '/#trusted' : Number.isInteger(id) && id > 0 ? `/dm/${id}` : '/';
  // The same tag replaces the earlier ping: one per chat (renotify, so each still sounds); the others each show.
  const tag = path.startsWith('/dm/') ? `chat-${id}` : undefined;
  event.waitUntil(self.registration.showNotification(String(d.t), { body: String(d.b), tag, renotify: !!tag, icon: '/icon-192.png', data: { path } }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const { path } = event.notification.data;
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(async ([open]) => {
      if (!open) return self.clients.openWindow(path);
      await open.focus();
      open.postMessage({ open: path });
    }),
  );
});
