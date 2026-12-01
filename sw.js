// No personal data or API responses are cached. Offline navigation only shows a notice.
self.addEventListener('fetch',e=>{if(e.request.mode==='navigate')e.respondWith(fetch(e.request).catch(()=>new Response('<h1>Transcendental Family</h1><p>Please reconnect to access your records.</p>',{headers:{'Content-Type':'text/html'}})))});
