self.addEventListener('push', event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (_) { data = { title: 'Private Job Alert', body: event.data?.text() || 'A new job update is available.' }; }
  const title = data.title || 'Private Job Alert';
  const options = {
    body: data.body || 'A new job matching your alert is available.',
    icon: '/pja-logo.svg',
    badge: '/pja-logo.svg',
    data: { url: data.url || '/jobs/' },
    tag: data.tag || 'pja-job-alert'
  };
  event.waitUntil(self.registration.showNotification(title, options));
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const target = new URL(event.notification.data?.url || '/jobs/', self.location.origin).href;
  event.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
    for (const client of list) {
      if (client.url === target && 'focus' in client) return client.focus();
    }
    return clients.openWindow(target);
  }));
});
