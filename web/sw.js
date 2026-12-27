// Notifications only. Pages always come from the network, so releases show at once.
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
self.addEventListener('push',event=>{
  let message={};
  try{message=event.data?.json()||{}}catch{}
  event.waitUntil(self.registration.showNotification(message.title||'TechWatch',{
    body:message.body||'New stories are ready.',tag:message.tag||'techwatch',
    icon:'/assets/branding/app-icon-192.png',badge:'/assets/branding/badge-96.png',data:{url:message.url||'/'}}));
});
self.addEventListener('notificationclick',event=>{
  event.notification.close();
  const target=new URL(event.notification.data?.url||'/',self.location.origin);
  const url=target.origin===self.location.origin?target.href:self.location.origin+'/';
  event.waitUntil((async()=>{
    const open=(await self.clients.matchAll({type:'window',includeUncontrolled:true}))[0];
    if(open){try{await open.focus();await open.navigate(url);return}catch{}}
    await self.clients.openWindow(url);
  })());
});
