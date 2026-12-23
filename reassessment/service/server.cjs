'use strict';
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {createHash, timingSafeEqual} = require('node:crypto');
const score = require('./score.js');
const issue = require('./public/validate.js');

const expected = 'c99beb6bd1162f80dff44b24f79a1144409790e084a0a3ed713fb666a7c5950e';
function loadModel(filename) {
  if (!filename) throw Error('Configure AHRF_MODEL outside the web directory.');
  const resolved = fs.realpathSync(filename);
  if (resolved.startsWith(fs.realpathSync(__dirname)+path.sep)) throw Error('Store the model outside the application directory.');
  const raw = fs.readFileSync(resolved);
  if (createHash('sha256').update(raw).digest('hex') !== expected) throw Error('Study model check failed.');
  return JSON.parse(raw.toString('utf8'));
}
const resources = new Map();
for (const [url,file,type] of [
  ['/','index.html','text/html'], ['/layout.css','layout.css','text/css'],
  ['/app.js','app.js','text/javascript'], ['/validate.js','validate.js','text/javascript']
]) {
  resources.set(url,[type+'; charset=utf-8',fs.readFileSync(path.join(__dirname,'public',file))]);
}
const csp = "default-src 'none'; connect-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src data:; form-action 'none'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'";
function sameSecret(a,b) {
  const x=Buffer.from(a||''), y=Buffer.from(b);
  return x.length===y.length && timingSafeEqual(x,y);
}
function createServer(model,opts={}) {
  const host='127.0.0.1';
  const external=opts.origin || '';
  if (external && (new URL(external).protocol!=='https:' || new URL(external).origin!==external ||
      !opts.proxyKey || !/^[A-Za-z0-9_-]{40,128}$/.test(opts.proxyKey))) {
    throw Error('Configure an exact HTTPS origin without trailing slash and a private proxy key.');
  }
  // Per-minute limits are operational settings, not clinical thresholds.
  const counters=new Map();
  let minute=-1,total=0;
  function limited(user) {
    const now=Math.floor(Date.now()/60000);
    if (now!==minute) {counters.clear();minute=now;total=0;}
    if (++total>600) return true;
    const key=createHash('sha256').update(user).digest('hex');
    const n=(counters.get(key)||0)+1;
    counters.set(key,n);
    return n>(opts.perMinute||30);
  }
  const server=http.createServer({maxHeaderSize:8192,requestTimeout:10000,headersTimeout:8000},(req,res)=>{
    const origin=external||'http://'+host+':'+server.address().port;
    const h=req.headers;
    res.setHeader('Cache-Control','no-store');
    res.setHeader('Content-Security-Policy',csp);
    res.setHeader('X-Content-Type-Options','nosniff');
    res.setHeader('Referrer-Policy','no-referrer');
    res.setHeader('Cross-Origin-Resource-Policy','same-origin');
    res.setHeader('X-Frame-Options','DENY');
    const json=(status,value)=>{
      if (res.writableEnded) return;
      res.writeHead(status,{'Content-Type':'application/json; charset=utf-8'});
      res.end(JSON.stringify(value));
    };
    const error=(status,message)=>json(status,{error:message});
    if (h.host!==new URL(origin).host) return error(403,'Invalid host.');
    if (external && (!sameSecret(h['x-ahrf-proxy'],opts.proxyKey) || !h['x-ahrf-user']?.trim())) {
      return error(403,'Authorised research access is required.');
    }
    if (req.method==='GET' && resources.has(req.url)) {
      const [type,bytes]=resources.get(req.url);
      res.writeHead(200,{'Content-Type':type});
      return res.end(bytes);
    }
    if (req.url!=='/api/predict') return error(404,'Not found.');
    if (req.method!=='POST') return error(405,'POST required.');
    if (h.origin!==origin || h['x-ahrf-request']!=='forecast' ||
        (h['sec-fetch-site'] && h['sec-fetch-site']!=='same-origin')) return error(403,'Use this calculator only.');
    if (!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(h['content-type']||'')) return error(415,'JSON required.');
    if (!h['content-length'] || +h['content-length']>1024) return error(413,'Expected a small numeric array.');
    if (limited(external?h['x-ahrf-user']:'local')) return error(429,'Please wait a minute before trying again.');
    const chunks=[];
    req.on('error',()=>error(400,'Incomplete input.'));
    req.on('data',c=>chunks.push(c));
    req.on('end',()=>{
      let v;
      try {v=JSON.parse(Buffer.concat(chunks).toString('utf8'));} catch {return error(400,'Invalid JSON.');}
      const bad=issue(v);
      if (bad) return json(422,{field:bad[0],error:bad[1]});
      try {
        const p=score(model,v);
        if (!Number.isFinite(p)||p<0||p>1) throw Error();
        json(200,{percent:Number((100*p).toFixed(1))});
      } catch {error(500,'Could not calculate.');}
    });
  });
  server.maxRequestsPerSocket=50;
  return server;
}
if (require.main===module) {
  const port=Number(process.env.PORT||8765);
  if (!Number.isInteger(port)||port<1024||port>65535) throw Error('Invalid port.');
  const origin=process.env.AHRF_ORIGIN || '';
  const app=createServer(loadModel(process.env.AHRF_MODEL),{origin,proxyKey:process.env.AHRF_PROXY_KEY});
  app.listen(port,'127.0.0.1',()=>console.log(origin?'Research API ready behind authenticated proxy.':'Open http://127.0.0.1:'+port+'/ on this device.'));
}
module.exports={createServer,loadModel};
