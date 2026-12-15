const CACHE_NAME = 'private-job-alert-shell-v3';
const APP_SHELL = ['/', '/index.html', '/pja-logo.svg', '/manifest.webmanifest'];
self.addEventListener('install', event => event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(APP_SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', event => event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key)))).then(() => self.clients.claim())));
self.addEventListener('fetch', event => {
 const request=event.request,url=new URL(request.url);
 if(request.method!=='GET'||url.origin!==self.location.origin)return;
 if(request.mode==='navigate'){event.respondWith(fetch(request).then(response=>{if(response&&response.ok)caches.open(CACHE_NAME).then(cache=>cache.put(request,response.clone()));return response;}).catch(()=>caches.match(request).then(cached=>cached||caches.match('/index.html'))));return;}
 if(['style','script','image','font'].includes(request.destination))event.respondWith(caches.match(request).then(cached=>cached||fetch(request).then(response=>{if(response&&response.ok)caches.open(CACHE_NAME).then(cache=>cache.put(request,response.clone()));return response;})));
});
self.addEventListener('push',event=>{let data={};try{data=event.data?event.data.json():{};}catch(_){data={title:'Private Job Alert',body:event.data?.text()||'A new job update is available.'};}event.waitUntil(self.registration.showNotification(data.title||'Private Job Alert',{body:data.body||'A new job matching your alert is available.',icon:'/pja-logo.svg',badge:'/pja-logo.svg',data:{url:data.url||'/jobs/'},tag:data.tag||'pja-job-alert'}));});
self.addEventListener('notificationclick',event=>{event.notification.close();const target=new URL(event.notification.data?.url||'/jobs/',self.location.origin).href;event.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(list=>{for(const client of list)if(client.url===target&&'focus'in client)return client.focus();return clients.openWindow(target);}));});
