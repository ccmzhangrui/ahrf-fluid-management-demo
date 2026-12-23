const el=id=>document.getElementById(id);
let zh=new URLSearchParams(location.search).get('lang')==='zh';
const tr=(a,b)=>zh?b:a;
const copy={
by:['Fluid balance study','液体平衡研究'],lang:['中文','English'],title:['Fluid balance after stabilisation','循环稳定后液体平衡复评'],
sub:['Acute hypoxaemic respiratory failure · Synthetic cases only','急性低氧性呼吸衰竭 · 仅供合成病例演示'],
which:['Synthetic case','合成病例'],at:['At this assessment','当前评分时点'],target:['Probability of meeting the 24 h target','未来 24 小时联合达标概率'],
more:['Six additional predictors','其余 6 项预测变量'],m12:['12 predictors','12 项模型'],m6:['6 predictors','6 项对照'],
axis:['Assessment time in hours after stabilisation (TP)','距首次循环稳定（TP）的小时数'],
outcome:['What counts as success?','怎样算达标？'],
definition:['Survival over the next 24 h with net balance ≤ −1000 mL and no repeated hypotension, worsening acute kidney injury, new renal replacement therapy, lactate rise or escalation of vasoactive support.','随后 24 小时存活，净平衡 ≤ −1000 mL，且未出现反复低血压、急性肾损伤加重或新启肾脏替代治疗、乳酸升高及血管活性药物升级。'],
scope:['How to read the curves','如何读图'],
warning:['Each point forecasts a different 24 h period. The lines show predictions from two models under usual care. They do not show a response to diuretics. Bedside use has not been validated.','每个点都预测从该时刻开始的 24 小时。两条线展示常规照护下两种模型的预测，不能据此推断利尿剂疗效。尚未验证床旁应用。'],
foot:['AHRF Fluid Balance Study Group · Research demonstration','AHRF 液体平衡研究组 · 仅供研究演示'],code:['Code and methods ↗','代码与方法 ↗']};
const labels=[['Time from admission to entry','入 ICU 至入组','h'],['Last MAP · 2 h','2 h 末次平均动脉压','mmHg'],['Lowest MAP · 6 h','6 h 最低平均动脉压','mmHg'],['KDIGO stage · 24 h','24 h 末次 KDIGO 分期',''],['Last creatinine · 24 h','24 h 末次肌酐','mg/dL'],['Creatinine change · 24 h','24 h 肌酐变化','mg/dL'],['Last lactate · 12 h','12 h 末次乳酸','mmol/L'],['Lactate change · 24 h','24 h 乳酸变化','mmol/L'],['Net balance · 24 h','24 h 净平衡','mL'],['Stability criteria · 6 h','6 h 循环稳定',''],['Active vasoactive drugs','当前血管活性药物',''],['Net balance · 2 h','2 h 净平衡','mL']];
const names=[['Falling fluid balance','净平衡逐步下降'],['Positive fluid balance','持续正平衡'],['Negative fluid balance','持续负平衡'],['Fall in blood pressure','血压下降'],['Gap in lactate testing','乳酸复测间断'],['Resolving vasopressor use','升压药停用']];
const obj=el('sel'),h=el('hour');
function language(){
 document.documentElement.lang=zh?'zh':'en';document.title='AHRF | '+tr(...copy.title);
 for(const [id,value] of Object.entries(copy))el(id).textContent=tr(...value);
 const initial=obj.selectedIndex;
 obj.replaceChildren(...names.map((pair,i)=>new Option('0'+(i+1)+'  ·  '+tr(...pair),i)));
 obj.selectedIndex=Math.max(0,initial);
 h.setAttribute('aria-label',tr(...copy.axis));render();
}
function selectHour(v){h.value=v;render()}
function render(){
 const n=+h.value,rows=cases[+obj.value],r=rows[n/2-1];
 el('time').textContent='TP + '+n+' h';el('window').textContent=tr('Net balance ≤ −1000 mL without adverse events','净平衡 ≤ −1000 mL 且无不良事件')+' · TP + '+n+' h  →  TP + '+(n+24)+' h';
 el('minus').disabled=n===2;el('plus').disabled=n===72;
 document.querySelector('.jumps').replaceChildren(...[2,12,24,36,48,60,72].map(v=>{
 const b=document.createElement('button');b.textContent=v+' h';b.style.left=(v-2)/70*100+'%';b.onclick=()=>selectHour(v);b.className=v===n?'chosen':'';return b}));
 const entry=i=>{
 const x=r[i+3],v=x===null?tr('Unavailable','无记录'):i===9?(x?tr('Met','符合'):tr('Unmet','不符合')):x.toLocaleString('en-US');
 return '<div><dt>'+tr(...labels[i])+'</dt><dd>'+v+' <small>'+(x===null?'':labels[i][2])+'</small></dd></div>'};
 el('basics').innerHTML=[8,11,1,10,4,6].map(entry).join('');el('other').innerHTML=[0,2,3,5,7,9].map(entry).join('');
 el('p12').textContent=(100*r[1]).toFixed(1)+'%';el('p6').textContent=(100*r[2]).toFixed(1)+'%';
 const graph=el('graph'),w=Math.max(graph.clientWidth,250),height=w<420?150:172,right=w-11;
 const x=t=>39+(right-39)*(t-2)/70,top=50,y=b=>height-25-(height-40)*b*100/top;
 let s='<svg role="img" aria-label="'+tr(...copy.axis)+'" viewBox="0 0 '+w+' '+height+'">';
 const line=(x1,y1,x2,y2,col)=>'<path d="M'+x1+' '+y1+'L'+x2+' '+y2+'" stroke="'+col+'"/>';
 const txt=(a,b,v,align)=>'<text x="'+a+'" y="'+b+'" font-size="12" fill="#685e77" text-anchor="'+align+'">'+v+'</text>';
 for(let f of [0,.5,1])s+=line(39,y(f*top/100),right,y(f*top/100),'#dcd6ea')+txt(32,y(f*top/100)+4,(top*f)+'%','end');
 for(let t of [2,12,24,36,48,60,72])s+=txt(x(t),height-5,t,'middle');
 s+=line(x(n),7,x(n),height-25,'#6a5891');
 for(let j of [1,2]){
 const color=j===1?'#5b31ae':'#127579';
 s+='<polyline points="'+rows.map(z=>x(z[0])+','+y(z[j])).join(' ')+'" stroke="'+color+'" stroke-width="2.5" stroke-linejoin="round" fill="none" '+(j===2?'stroke-dasharray="6 4"':'')+'/>';
 s+='<circle cx="'+x(n)+'" cy="'+y(r[j])+'" r="4.5" fill="'+color+'" stroke="white" stroke-width="1.5"/>';
 }
 graph.innerHTML=s+'</svg>';
 graph.onclick=e=>selectHour(Math.round(1+35*(e.clientX-graph.getBoundingClientRect().left-39)/(right-39))*2);
}
h.oninput=render;obj.onchange=render;el('minus').onclick=()=>selectHour(+h.value-2);el('plus').onclick=()=>selectHour(+h.value+2);
el('lang').onclick=()=>{zh=!zh;if(location.protocol.startsWith('http'))history.replaceState(null,'','?lang='+(zh?'zh':'en'));language()};
window.addEventListener('resize',render);language();
