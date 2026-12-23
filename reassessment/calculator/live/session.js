/* Access expires when the local study host closes or the invitation ends. */
'use strict';
const inviteSession=(()=>{
  const ch=AhrfChannel;
  const state=document.getElementById('session');
  const parts=/^#(\d{13})\.([A-Za-z0-9_-]{87})\.([A-Za-z0-9_-]{32})$/.exec(location.hash);
  let end=parts?Number(parts[1]):0, peer=null, connecting=null, closed=false, secret=null, idPath='', room='';
  const waiting=new Map();
  const cutoff=()=>end && Date.now()>=end;
  const expires=()=>new Date(end).toLocaleString("en-GB",{hour:'2-digit',minute:'2-digit',day:'numeric',month:'short'});
  function status(text,ok=false){state.textContent=text;state.dataset.live=String(ok);}
  function unavailable(){
    if(!end)return 'Open the full invitation link from the study host.';
    if(cutoff())return 'Invitation expired. Request a new link from the study host.';
    return 'Host unavailable. Check your connection or ask the host to reopen the session.';
  }
  function clear(){
    for(const x of waiting.values())x.reject(Error('offline'));
    waiting.clear();
  }
  function terminate(){
    closed=true;status(unavailable());clear();peer?.stop();
    document.getElementById('risk').textContent='—';
    document.getElementById('ruler').hidden=true;
    document.getElementById('origin').textContent=unavailable();
    document.getElementById('next').textContent=unavailable();
    document.getElementById('calculate').disabled=true;
  }
  async function prepare(){
    const keys=await ch.generate();
    const host=ch.un64(parts[2]);
    secret=await ch.shared(keys,host,ch.un64(parts[3]),end);
    const pub=await ch.raw(keys);
    room=await ch.room(host);
    idPath=room+'/out/'+ch.b64(pub.slice(1,17));
    return pub;
  }
  async function receive(b){
    try{
      const m=await ch.read(secret,'response',b);
      if(closed||cutoff()||!waiting.has(m.id))return;
      const task=waiting.get(m.id);
      if(m.error||m.ready===false) {
        status('Trial limit reached. Please contact the host.');
        task.reject(Error(m.error||'limit'));
      } else {
        status('Connected · Available until '+expires(),true);
        task.resolve(m);
      }
    }catch{}
  }
  let client;
  async function open(){
    if(closed||cutoff())throw Error('offline');
    if(peer)return peer.ready;
    if(connecting)return connecting;
    connecting=(async()=>{
      status('Connecting to the research host…');
      if(!client)client=await prepare();
      if(closed||cutoff())throw Error('offline');
      const s=ch.connect(idPath,receive,()=>{
        if(peer!==s)return;
        clear();peer=null;status(unavailable());
      });
      peer=s;
      return s.ready;
    })();
    try{await connecting}finally{connecting=null}
  }
  async function ask(values,signal){
    if(!end||closed||cutoff()) throw Error('offline');
    await open();
    const id=ch.b64(ch.rand(16));
    const b=await ch.seal(secret,'request',{id,when:Date.now(),values});
    if(signal?.aborted||!peer||closed||cutoff()) throw Error('offline');
    return new Promise((resolve,reject)=>{
      const release=()=>{clearTimeout(timer);clearInterval(retry);signal?.removeEventListener('abort',abort);waiting.delete(id)};
      const abort=()=>{release();reject(Error('offline'))};
      const send=()=>{try{peer.send(room+'/in',ch.join(client,b))}catch{abort()}};
      const timer=setTimeout(()=>{status(unavailable());abort()},14000);
      const retry=setInterval(send,4800);
      waiting.set(id,{resolve:m=>{release();resolve(m)},reject:e=>{release();reject(e)}});
      signal?.addEventListener('abort',abort,{once:true});
      send();
    });
  }
  async function check(){
    if(!end||cutoff())return terminate();
    if(closed||waiting.size)return;
    try{await ask(null)}catch(e){if(e.message!=='limit')status(unavailable())}
  }
  function start(){
    window.addEventListener('hashchange',()=>location.reload());
    if(!end||cutoff())return terminate();
    if(!crypto.subtle||!window.WebSocket){status('Please open the invitation in a current browser.');return}
    setTimeout(terminate,Math.min(end-Date.now(),14400000));
    window.addEventListener('online',check);
    window.addEventListener('offline',()=>peer?.stop());
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)check()});
    window.addEventListener('pageshow',e=>{if(e.persisted)check()});
    window.addEventListener('pagehide',()=>peer?.stop());
    check();
  }
  return {ask,start,unavailable,disabled:()=>closed||cutoff()||!end};
})();
