/* Temporary, outbound-only host for synthetic demonstrations. Requires Node 24. */
'use strict';
const fs=require('node:fs');
const path=require('node:path');
const ch=require('./live/channel.js');
const score=require('./score.js');
const issue=require('./public/validate.js');
const model=require('./server.cjs').loadModel(process.env.AHRF_MODEL);
const duration=Number(process.env.AHRF_MINUTES||240);
if(!(duration>=1&&duration<=240))throw Error('Choose 1 to 240 minutes.');
const out=process.env.AHRF_INVITATION;
if(out && (fs.realpathSync(path.dirname(out))+path.sep).startsWith(fs.realpathSync(__dirname)+path.sep))throw Error('Use a private invitation folder.');
if(out && fs.existsSync(out))throw Error('Use a new invitation file.');
const base='https://ccmzhangrui.github.io/ahrf-fluid-management-demo/reassessment/calculator/live/';
const seen=new Set();
let finished=false,active=null;
function quit(){
  if(finished)return;
  finished=true;active?.stop();console.log('Session ended. This invitation can no longer be used.');process.exit(0);
}
process.on('SIGINT',quit);process.on('SIGTERM',quit);
(async()=>{
  const keys=await ch.generate(), pub=await ch.raw(keys);
  const salt=ch.rand(24), room=await ch.room(pub);
  const end=Date.now()+duration*60000;
  const url=base+'#'+end+'.'+ch.b64(pub)+'.'+ch.b64(salt);
  let total=0,minute=0,events=0,emitted=false,pending=0,attempts=0;
  const until=setTimeout(quit,duration*60000);
  async function handle(b,socket){
    const time=Date.now();
    if(time>=end)return quit();
    if(b.length<105||b.length>1200||pending>=8||b[0]!==4)return;
    if(Math.floor(time/60000)!==minute){minute=Math.floor(time/60000);events=0}
    if(++events>120)return;
    pending++;
    try {
      const client=b.slice(0,65),key=await ch.shared(keys,client,salt,end);
      const {id,when,values}=await ch.read(key,'request',b.slice(65));
      if(!/^[a-zA-Z0-9_-]{22}$/.test(id)||!Number.isSafeInteger(when)||Math.abs(time-when)>180000||seen.has(id))return;
      if(seen.size>=1200)return;
      seen.add(id);
      let result;
      if(values===null)result={ready:total<240};
      else if(total>=240||events>70)result={error:'limit'};
      else if(issue(values))result={error:'invalid'};
      else {
        const p=score(model,values);
        if(!Number.isFinite(p)||p<0||p>1)return;
        total++;
        result={percent:Number((100*p).toFixed(1))};
      }
      socket.send(room+'/out/'+ch.b64(client.slice(1,17)),await ch.seal(key,'response',{id,...result}));
    } catch {} finally {pending--;}
  }
  function start(){
    if(finished||Date.now()>=end)return quit();
    let sock=ch.connect(room+'/in',b=>{void handle(b,sock)},()=>{
      if(finished)return;
      console.log('Disconnected. Retrying…');
      if(!emitted && ++attempts>4){clearTimeout(until);console.error('Network unavailable. Please try another network.');process.exit(1)}
      setTimeout(start,4500);
    });
    active=sock;
    sock.ready.then(()=>{
      if(!emitted){
        if(out)fs.writeFileSync(out,url+'\n',{mode:0o600,flag:'wx'});
        console.log('Private invitation. Share only with invited colleagues using synthetic values.\n'+url);
        console.log('Ends at '+new Date(end).toLocaleString()+'. Leave this window open. Press Control+C to stop.');
        emitted=true;
      } else console.log('Reconnected.');
    },()=>{});
  }
  start();
})().catch(e=>{console.error(e.message);process.exit(1)});
