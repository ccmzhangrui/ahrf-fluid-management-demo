/* Short research demonstration. All messages contain synthetic values only.
   MQTT 3.1.1 over secure WebSocket, clean session, QoS 0, no retained messages.
   The broker has no credentials for the application. Do not publish the link. */
'use strict';
const AhrfChannel = (()=>{
  const enc=new TextEncoder(), dec=new TextDecoder('utf-8',{fatal:true});
  const utf=x=>enc.encode(x), rand=n=>crypto.getRandomValues(new Uint8Array(n));
  const join=(...parts)=>{
    const b=new Uint8Array(parts.reduce((n,p)=>n+p.length,0));
    let at=0;for(const p of parts){b.set(p,at);at+=p.length;}return b;
  };
  const b64=b=>btoa(String.fromCharCode(...b)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
  const un64=s=>Uint8Array.from(atob(s.replaceAll('-','+').replaceAll('_','/')),c=>c.charCodeAt(0));
  const channelUrl='wss://broker.emqx.io:8084/mqtt';
  const mqttText=s=>{const b=utf(s);return join([b.length>>8,b.length&255],b)};
  function packet(head,body) {
    const n=body.length;
    if(n>2048)throw Error('Too large');
    return join(n<128?[head,n]:[head,(n&127)|128,n>>7],body);
  }
  function connect(topic,onData,closed) {
    const socket=new WebSocket(channelUrl,'mqtt');
    socket.binaryType='arraybuffer';
    let subscribed=false, done=false, pending=new Uint8Array(), last=Date.now(), beat=0;
    let yes,no;
    const ready=new Promise((resolve,reject)=>{yes=resolve;no=reject});
    const deadline=setTimeout(stop,16500);
    function stop(){
      if(done)return;
      done=true;clearTimeout(deadline);clearInterval(beat);
      if(socket.readyState===1)socket.send(new Uint8Array([224,0]));
      socket.close();no(Error('offline'));closed?.();
    }
    socket.onclose=stop;socket.onerror=stop;
    socket.onopen=()=>socket.send(packet(16,join(mqttText('MQTT'),[4,2,0,45],mqttText('ar'+b64(rand(12))))));
    function handle(h,body) {
      last=Date.now();
      if(h===32 && body.length===2 && body[1]===0 && !subscribed){
        socket.send(packet(130,join([0,1],mqttText(topic),[0])));
      } else if(h===144 && body.length===3 && body[0]===0 && body[1]===1 && body[2]===0 && !subscribed){
        subscribed=true;clearTimeout(deadline);
        beat=setInterval(()=>{if(Date.now()-last>44000)stop();else if(socket.readyState===1)socket.send(new Uint8Array([192,0]));},18000);
        yes();
      } else if(h===48 && subscribed && body.length>2){
        const n=body[0]*256+body[1];
        if(n>150||body.length<=n+2)return;
        if(dec.decode(body.subarray(2,2+n))===topic)onData(body.slice(n+2));
      }
    }
    socket.onmessage=e=>{
      try{
        if(e.data.byteLength>8192)return stop();
        pending=join(pending,new Uint8Array(e.data));
        while(pending.length>=2){
          const offset=pending[1]<128?2:3;
          if(pending.length<offset)return;
          const n=(pending[1]&127)+(offset===3?pending[2]*128:0);
          if(n>2048)return stop();
          if(pending.length<n+offset)return;
          handle(pending[0],pending.subarray(offset,n+offset));
          pending=pending.slice(n+offset);
        }
      } catch {stop();}
    };
    return {ready,stop,send:(to,b)=>{
      if(done||!subscribed||socket.readyState!==1)throw Error('offline');
      socket.send(packet(48,join(mqttText(to),b)));
    }};
  }
  // Every visitor creates a different ephemeral key pair. The invitation,
  // host public key and expiry are carried in the URL fragment only.
  const curve={name:'ECDH',namedCurve:'P-256'};
  const generate=()=>crypto.subtle.generateKey(curve,false,['deriveBits']);
  const raw=async k=>new Uint8Array(await crypto.subtle.exportKey('raw',k.publicKey));
  const room=async pub=>'demo/ahrf/v1/'+b64(new Uint8Array(await crypto.subtle.digest('SHA-256',pub)).slice(0,18));
  async function shared(keys,peer,salt,expiry){
    const pub=await crypto.subtle.importKey('raw',peer,curve,false,[]);
    const bits=await crypto.subtle.deriveBits({name:'ECDH',public:pub},keys.privateKey,256);
    const secret=await crypto.subtle.importKey('raw',bits,'HKDF',false,['deriveKey']);
    return crypto.subtle.deriveKey({name:'HKDF',hash:'SHA-256',salt,info:utf('ahrf-v1-'+expiry)},secret,
        {name:'AES-GCM',length:256},false,['encrypt','decrypt']);
  }
  async function seal(key,purpose,obj) {
    const iv=rand(12);
    const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:utf(purpose)},key,utf(JSON.stringify(obj)));
    return join(iv,new Uint8Array(cipher));
  }
  async function read(key,purpose,b) {
    const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:b.slice(0,12),additionalData:utf(purpose)},key,b.slice(12));
    return JSON.parse(dec.decode(plain));
  }
  return {rand,utf,join,b64,un64,connect,generate,raw,room,shared,seal,read};
})();
if(typeof module!=='undefined')module.exports=AhrfChannel;
