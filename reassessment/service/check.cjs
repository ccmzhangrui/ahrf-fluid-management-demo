'use strict';
const assert = require('node:assert/strict');
const http = require('node:http');
const {createServer,loadModel} = require('./server.cjs');
const model = loadModel(process.env.AHRF_MODEL);
const sample = [52,71,71,0,0.95,-0.03,1.29,-0.07,-445,1,0,-115];
async function run(opts,fn) {
  const app=createServer(model,opts);
  await new Promise(resolve=>app.listen(0,'127.0.0.1',resolve));
  const port=app.address().port;
  const origin=opts.origin || 'http://127.0.0.1:'+port;
  const req=(data,url='/api/predict',headers={})=>new Promise((resolve,reject)=>{
    const body=data ? JSON.stringify(data) : '';
    const r=http.request({hostname:'127.0.0.1',port,method:data?'POST':'GET',path:url,
      headers:{Host:new URL(origin).host,Origin:origin,'content-type':'application/json','content-length':Buffer.byteLength(body),'x-ahrf-request':'forecast',...headers}},
      res=>{let text='';res.setEncoding('utf8');res.on('data',s=>text+=s);res.on('end',()=>resolve([res.statusCode,text,res.headers]));});
    r.on('error',reject);r.end(body);
  });
  try {await fn(req);} finally {app.close();app.closeAllConnections();}
}
(async()=>{
 await run({perMinute:500},async req=>{
   const [status,page,h]=await req(null,'/');
   assert.equal(status,200);assert.equal(h['cache-control'],'no-store');
   assert.ok(!page.includes('AHRF_local')&&!page.includes('type="file"'));
   for(const x of ['/score.js','/AHRF_local.json','/server.cjs','/.env']) assert.equal((await req(null,x))[0],404);
   assert.equal((await req(null))[0],405);
   assert.equal((await req(sample,undefined,{origin:'https://unrelated.example'}))[0],403);
   for(const x of [[],{},sample.slice(1),[...sample,'extra'],sample.map((v,i)=>i===0?null:v),sample.map((v,i)=>i===2?100:v),sample.map((v,i)=>i===8?'value':v)]) {
     assert.equal((await req(x))[0],422);
   }
   const check=async (v,p)=>{
    const [code,body]=await req(v);assert.equal(code,200);
    assert.deepEqual(JSON.parse(body),{percent:p});
   };
   await check(sample,15.9);
   await check(sample.map((v,i)=>i===8?400:v),14.8);
   if(process.argv[2]){
     const src=require('node:fs').readFileSync(process.argv[2],'utf8');
     const rows=JSON.parse(src.split(' = ')[1].split(';')[0]).flat();
     assert.equal(rows.length,216);
     for (const [,p,,...v] of rows) await check(v,Number((100*p).toFixed(1)));
     console.log('PASS · all 216 synthetic assessments through the HTTP endpoint');
   }
 });
 const key=require('node:crypto').randomBytes(32).toString('hex');
 await run({origin:'https://research.example',proxyKey:key,perMinute:1},async req=>{
   const headers={'x-ahrf-user':'approved-test-user','x-ahrf-proxy':key};
   assert.equal((await req(null,'/'))[0],403);
   assert.equal((await req(sample))[0],403);
   assert.equal((await req(sample,undefined,headers))[0],200);
   assert.equal((await req(sample,undefined,headers))[0],429);
 });
 console.log('PASS · study predictions, validation, file isolation, proxy access checks and request limits');
})().catch(e=>{console.error(e.message);process.exitCode=1});
