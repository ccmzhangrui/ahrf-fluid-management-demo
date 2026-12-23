'use strict';
(() => {
  const el = id => document.getElementById(id);
  const inputs = [];
  const original = new Map();
  const units = {};
  const option = (select, name, value) => select.add(new Option(name, value));
  let factor = 1;
  let job = null;
  // Synthetic case 1, hour 24. This is a form preset, not a stored prediction.
  const example = [52,71,71,0,0.95,-0.03,1.29,-0.07,-445,1,0,-115];

  function field(index, parent, title, detail, unit, options) {
    const row = document.createElement('div');
    row.className = 'field';
    const label = document.createElement('label');
    label.htmlFor = 'v'+index;
    label.textContent = title;
    const small = document.createElement('small');
    small.textContent = detail;
    label.append(small);
    const box = document.createElement('div');
    box.className = 'control';
    const input = document.createElement(options ? 'select' : 'input');
    inputs[index] = input;
    input.id = label.htmlFor;
    box.append(input);
    if (options) {
      option(input, 'Missing', '');
      options.forEach((text, n) => option(input, text, n));
    } else {
      input.type = 'number';
      if (index === 10) input.inputMode = 'numeric';
      input.step = index === 10 ? '1' : 'any';
      input.placeholder = '—';
      input.autocomplete = 'off';
      if (unit) {
        const suffix = document.createElement('span');
        units[index] = suffix;
        suffix.id = 'unit'+index;
        suffix.textContent = unit;
        input.setAttribute('aria-describedby', suffix.id);
        input.style.setProperty('--unit', unit === 'mmol/L' ? '53px' : unit.length > 2 ? '49px' : '32px');
        box.append(suffix);
      }
    }
    input.addEventListener('input', () => {
      original.delete(index);
      resetResult();
    });
    row.append(label, box);
    el(parent).append(row);
  }
  field(8,'volume','Net balance','Previous 24 h','mL');
  field(11,'volume','Net balance','Previous 2 h','mL');
  field(4,'renal','Last creatinine','Previous 24 h','mg/dL');
  field(5,'renal','Creatinine change','Paired values in 24 h','mg/dL');
  field(3,'renal','Last KDIGO stage','Previous 24 h','',['0','1','2','3']);
  field(1,'pressure','Last MAP','Previous 2 h','mm Hg');
  field(2,'pressure','Lowest MAP','Previous 6 h','mm Hg');
  field(10,'pressure','Vasoactive drugs','Number active now','');
  field(9,'pressure','Circulatory stability','Previous 6 h','',['No','Yes']);
  field(6,'lactate','Last lactate','Previous 12 h','mmol/L');
  field(7,'lactate','Lactate change','Paired values in 24 h','mmol/L');
  field(0,'timing','ICU admission to T0*','Required · fixed for the stay','h');
  inputs[0].required = true;

  function read(i) {
    if (inputs[i].value === '') return null;
    if (original.has(i)) return original.get(i);
    return Number(inputs[i].value) / ([4,5].includes(i) ? factor : 1);
  }
  function setValue(i, value) {
    if (value == null) {
      original.delete(i);
      inputs[i].value = '';
    } else {
      original.set(i, value);
      const x = [4,5].includes(i) ? value * factor : value;
      inputs[i].value = String(+x.toFixed(7));
    }
  }
  function unitChange(next) {
    if (next === factor) return;
    for (const i of [4,5]) {
      if (inputs[i].validity.badInput) return reject(i,'Check the creatinine value before changing units.',true);
    }
    const [a,b] = [read(4),read(5)];
    factor = next;
    el('mg').setAttribute('aria-pressed', String(factor === 1));
    el('um').setAttribute('aria-pressed', String(factor !== 1));
    [a,b].forEach((v,j) => {
      units[4+j].textContent = factor === 1 ? 'mg/dL' : 'µmol/L';
      setValue(j+4, v);
    });
  }

  function progress(msg) {
    const n = inputs.filter(x => x.value !== '').length;
    el('count').textContent = n + ' of 12 entered';
    el('next').textContent = msg;
  }
  function resetResult() {
    if (job) job.abort();
    job = null;
    el('calculate').disabled = false;
    el('calculate').textContent = 'Calculate probability';
    el('form').setAttribute('aria-busy','false');
    el('error').hidden = true;
    for (const x of inputs) {
      x.removeAttribute('aria-invalid');
      x.removeAttribute('aria-errormessage');
    }
    el('risk').textContent = '—';
    el('ruler').hidden = true;
    const msg = inputs[0].value === '' ? 'Enter the time from ICU admission to T0*.' : 'Select Calculate probability to update the result.';
    el('origin').textContent = msg;
    progress(msg);
  }
  function reject(i,msg) {
    const box = el('error');
    box.hidden = false;
    box.textContent = msg;
    el('origin').textContent = msg;
    progress('Check the highlighted field.');
    const field = inputs[i];
    field.closest('.field').append(box);
    field.setAttribute('aria-invalid','true');
    field.setAttribute('aria-errormessage','error');
    field.focus({preventScroll:true});
    field.closest('.field').scrollIntoView({block:'center'});
  }
  async function calculate(event) {
    event.preventDefault();
    if (job) return;
    resetResult();
    const invalid = inputs.findIndex(x=>x.validity.badInput || x.validity.stepMismatch);
    if (invalid >= 0) return reject(invalid,'Check the highlighted number.');
    const values = inputs.map((_,i)=>read(i));
    const issue = fieldIssue(values);
    if (issue) return reject(...issue);
    const task = new AbortController();
    job = task;
    const timer = setTimeout(()=>task.abort(),10000);
    el('form').setAttribute('aria-busy','true');
    el('calculate').disabled = true;
    el('calculate').textContent = 'Calculating…';
    el('origin').textContent = 'Calculating…';
    progress('Waiting for the study server…');
    try {
      const res = await fetch('/api/predict', {
        method:'POST',headers:{'Content-Type':'application/json','X-AHRF-Request':'forecast'},
        body:JSON.stringify(values),mode:'same-origin',credentials:'same-origin',
        cache:'no-store',redirect:'error',signal:task.signal
      });
      if (job !== task) return;
      if (!res.ok) {
        if (res.status===429) throw new Error('limit');
        if ([401,403].includes(res.status)) throw new Error('access');
        throw new Error('Request failed');
      }
      const {percent} = await res.json();
      if (job!==task) return;
      if (!Number.isFinite(percent) || percent<0 || percent>100) throw new Error('Invalid response');
      const missing = values.filter(v=>v===null).length;
      const value = percent.toFixed(1)+'%';
      el('risk').textContent = value;
      el('ruler').hidden = false;
      el('ruler').querySelector('i').style.width = value;
      el('origin').textContent = '12-predictor study model' + (missing ? ' · '+missing+' missing' : '') +
        (values[6]===null ? '. Without baseline lactate, the study cannot confirm success.' : '');
      progress('24 h probability · '+value);
      el('forecast').focus({preventScroll:true});
      el('forecast').scrollIntoView({block:'center'});
    } catch (e) {
      if (job!==task) return;
      const msg = e.message==='limit' ? 'Please wait a minute before retrying.' :
        e.message==='access' ? 'Research access required. Check your sign-in.' :
        'No result returned. Check the server and try again.';
      el('origin').textContent = msg;
      progress(msg);
    } finally {
      clearTimeout(timer);
      if (job===task) {
        job = null;
        el('calculate').disabled = false;
        el('calculate').textContent = 'Calculate probability';
        el('form').setAttribute('aria-busy','false');
      }
    }
  }
  el('sample').onclick = () => {
    example.forEach((v,i)=>setValue(i,v));
    resetResult();
    progress('Example filled. Edit the values or calculate.');
    el('origin').textContent = 'Synthetic example · Select Calculate probability.';
  };
  el('clear').onclick = () => {
    inputs.forEach((_,i)=>setValue(i,null));
    resetResult();
    inputs[8].focus();
  };
  el('form').onsubmit = calculate;
  el('mg').onclick = () => unitChange(1);
  el('um').onclick = () => unitChange(88.4);
  function explain(id) {
    el('description').replaceChildren(el(id).content.cloneNode(true));
    el('info').showModal();
    el('info').scrollTop = 0;
  }
  el('guide').onclick = () => explain('measures');
  el('about').onclick = () => explain('limitations');
  el('close').onclick = () => el('info').close();
  resetResult();
})();
