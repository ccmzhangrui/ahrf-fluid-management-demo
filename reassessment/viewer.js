const el=id=>document.getElementById(id);
const copy={
by:'Fluid balance study',title:'Fluid balance after stabilisation',
sub:'Acute hypoxaemic respiratory failure · Synthetic cases only',
which:'Synthetic case',at:'At this assessment',target:'Probability of meeting the 24 h target',
more:'Six additional predictors',m12:'12-predictor model',m6:'6-predictor comparator',
axis:'Assessment time in hours after stabilisation (TP)',
outcome:'What counts as success?',
definition:'Survival over the next 24 h with net balance ≤ −1000 mL and no repeated hypotension, worsening acute kidney injury, new renal replacement therapy, lactate rise or escalation of vasoactive support.',
scope:'How to read the curves',
warning:'Each point forecasts a different 24 h period. The 12-predictor model estimates the chance of success under observed care. It cannot predict the effect of diuretics. Bedside use has not been validated.',
foot:'AHRF Fluid Balance Study Group · Research demonstration',code:'Code and methods ↗'};
const labels=[['Time from admission to entry','h'],['Last MAP · 2 h','mmHg'],['Lowest MAP · 6 h','mmHg'],['KDIGO stage · 24 h',''],['Last creatinine · 24 h','mg/dL'],['Creatinine change · 24 h','mg/dL'],['Last lactate · 12 h','mmol/L'],['Lactate change · 24 h','mmol/L'],['Net balance · 24 h','mL'],['Stability criteria · 6 h',''],['Active vasoactive drugs',''],['Net balance · 2 h','mL']];
const names=['Falling fluid balance','Positive fluid balance','Negative fluid balance','Fall in blood pressure','Gap in lactate testing','Resolving vasopressor use'];
const obj=el('sel'),h=el('hour');
function initialise(){
 document.title='AHRF | '+copy.title;
 for(const [id,value] of Object.entries(copy))el(id).textContent=value;
 const initial=obj.selectedIndex;
 obj.replaceChildren(...names.map((pair,i)=>new Option('0'+(i+1)+'  ·  '+pair,i)));
 obj.selectedIndex=Math.max(0,initial);
 h.setAttribute('aria-label',copy.axis);render();
}
function selectHour(v){h.value=v;render()}
function render(){
 const n=+h.value;
 const compare=el('compare').checked;
 el('comparison').hidden=!compare;
 const original=cases[+obj.value];
 const rows=original.map((v,i)=>el('alternative').checked && v[9]===null ? backup[+obj.value][i] : v);
 const r=rows[n/2-1];
 const alternate=el('alternative').checked && original[n/2-1][9]===null;
 el('m12').textContent=alternate?'12-predictor fallback':copy.m12;
 el('m6').textContent=alternate?'6-predictor fallback':copy.m6;
 el('options').querySelector('summary').textContent='Exploratory analyses'+(compare || el('alternative').checked?' · enabled':'');
 el('modelNote').textContent=el('alternative').checked?(r[9]===null?'Fallback active. No lactate result in the last 12 h. Exploratory estimates only.':'Original estimates retained. The fallback only applies when lactate is unavailable. Try case 05 at hour 24.'):'Original models. For a gap in lactate monitoring, see case 05 at hour 24.';
 el('time').textContent='TP + '+n+' h';el('window').textContent='Net balance ≤ −1000 mL without adverse events'+' · TP + '+n+' h  →  TP + '+(n+24)+' h';
 el('minus').disabled=n===2;el('plus').disabled=n===72;
 document.querySelector('.jumps').replaceChildren(...[2,12,24,36,48,60,72].map(v=>{
 const b=document.createElement('button');b.textContent=v+' h';b.style.left=(v-2)/70*100+'%';b.onclick=()=>selectHour(v);b.className=v===n?'chosen':'';return b}));
 const entry=i=>{
 const x=r[i+3],v=x===null?'Unavailable':i===9?(x?'Met':'Unmet'):x.toLocaleString('en-US');
 return '<div><dt>'+labels[i][0]+'</dt><dd>'+v+' <small>'+(x===null?'':labels[i][1])+'</small></dd></div>'};
 el('basics').innerHTML=[8,11,1,10,4,6].map(entry).join('');el('other').innerHTML=[0,2,3,5,7,9].map(entry).join('');
 el('p12').textContent=(100*r[1]).toFixed(1)+'%';el('p6').textContent=(100*r[2]).toFixed(1)+'%';
 const graph=el('graph'),w=Math.max(graph.clientWidth,250),height=w<420?150:172,right=w-11;
 const x=t=>39+(right-39)*(t-2)/70,top=60,y=b=>height-25-(height-40)*b*100/top;
 let s='<svg role="img" aria-label="'+copy.axis+'" viewBox="0 0 '+w+' '+height+'">';
 const line=(x1,y1,x2,y2,col)=>'<path d="M'+x1+' '+y1+'L'+x2+' '+y2+'" stroke="'+col+'"/>';
 const txt=(a,b,v,align)=>'<text x="'+a+'" y="'+b+'" font-size="12" fill="#685e77" text-anchor="'+align+'">'+v+'</text>';
 for(let f of [0,.5,1])s+=line(39,y(f*top/100),right,y(f*top/100),'#dcd6ea')+txt(32,y(f*top/100)+4,(top*f)+'%','end');
 for(let t of [2,12,24,36,48,60,72])s+=txt(x(t),height-5,t,'middle');
 s+=line(x(n),7,x(n),height-25,'#6a5891');
 for(let j of (compare ? [1,2] : [1])){
 const color=j===1?'#5b31ae':'#127579';
 s+='<polyline points="'+rows.map(z=>x(z[0])+','+y(z[j])).join(' ')+'" stroke="'+color+'" stroke-width="2.5" stroke-linejoin="round" fill="none" '+(j===2?'stroke-dasharray="6 4"':'')+'/>';
 s+='<circle cx="'+x(n)+'" cy="'+y(r[j])+'" r="4.5" fill="'+color+'" stroke="white" stroke-width="1.5"/>';
 }
 graph.innerHTML=s+'</svg>';
 graph.onclick=e=>selectHour(Math.round(1+35*(e.clientX-graph.getBoundingClientRect().left-39)/(right-39))*2);
}
el('compare').onchange=el('alternative').onchange=render;
h.oninput=render;obj.onchange=render;el('minus').onclick=()=>selectHour(+h.value-2);el('plus').onclick=()=>selectHour(+h.value+2);

window.addEventListener('resize',render);initialise();
