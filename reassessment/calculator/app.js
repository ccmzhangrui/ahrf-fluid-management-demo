'use strict';
(() => {
  const el = id => document.getElementById(id);
  const checksum = 'c99beb6bd1162f80dff44b24f79a1144409790e084a0a3ed713fb666a7c5950e';
  let model = globalThis.authorisedTrees || null;
  let factor = 1;
  let auto = false;
  let debounce;
  let pending = false;
  let fromSubmit = false;
  let preview = false;
  let draft = [];
  const inputs = [];
  const original = new Map();
  const units = {};
  const names = ['Falling balance', 'Positive balance', 'Negative balance', 'Falling blood pressure', 'Gap in lactate testing', 'Resolving vasopressor use'];
  const option = (select, name, value) => select.add(new Option(name, value));
  names.forEach((name, n) => option(el('case'), (n+1)+' · '+name, n));
  cases[0].forEach(([h], i) => option(el('hour'), '+'+h+' h', i));
  el('hour').value = '11';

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
      changed();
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
  function notice(text) {
    el('notice').hidden = !text;
    el('notice').textContent = text;
  }
  const filled = () => inputs.filter(input => input.value !== '').length;
  function status(message, result) {
    const count = filled();
    el('count').textContent = count + ' of 12 entered';
    el('next').textContent = message;
    el('mobileStatus').hidden = !count && !result;
    el('mobileText').textContent = result
      ? '24 h probability · ' + result
      : count + '/12 entered · ' + (model ? 'Study model ready' : 'Model needed');
    el('jump').textContent = result ? 'See result ↓' : model ? 'Review ↓' : 'Load model';
  }
  function invalidate() {
    clearTimeout(debounce);
    notice('');
    inputs.forEach(input => {
      input.removeAttribute('aria-invalid');
      input.removeAttribute('aria-errormessage');
    });
    el('error').hidden = true;
    el('risk').textContent = '—';
    el('ruler').hidden = true;
    const msg = !model
      ? 'Select AHRF_local.json on this device to calculate a new probability.'
      : inputs[0].value === '' ? 'Enter the required time from ICU admission to T0*.'
      : 'Select Calculate probability to use the available measurements.';
    el('origin').textContent = msg;
    status(msg);
  }
  function changed() {
    invalidate();
    if (preview) return;
    if ((auto || filled() === inputs.length) && model) {
      status('Checking inputs…');
      debounce = setTimeout(() => calculate(false), 300);
    } else if (filled() && !model) {
      status('Values entered. Load the study model to calculate.');
    }
  }
  function jumpToResult() {
    el('forecast').focus({preventScroll:true});
    el('forecast').scrollIntoView({block:'center'});
  }
  function reject(i, text, interactive) {
    const field = inputs[i];
    const error = el('error');
    error.hidden = false;
    error.textContent = text;
    field.closest('.field').append(error);
    field.setAttribute('aria-invalid','true');
    field.setAttribute('aria-errormessage','error');
    status(text);
    el('origin').textContent = text;
    if (interactive) {
      field.focus({preventScroll:true});
      field.closest('.field').scrollIntoView({block:'center'});
    }
  }
  function calculate(interactive) {
    if (pending || preview) return;
    invalidate();
    const fail = (i, text) => reject(i, text, interactive);
    const v = inputs.map((_, i) => read(i));
    if (v[0] == null || v[0]<0) return fail(0,'Enter the hours from ICU admission to the qualifying respiratory assessment (T0*).');
    for (let i=0; i<12; i++) {
      if (!inputs[i].validity.valid || (v[i] !== null && !Number.isFinite(Math.fround(v[i])))) return fail(i,'Check the highlighted number.');
    }

    if (v.slice(1).every(x => x == null)) return fail(8,'Enter assessment values or open Example cases.');
    for (const i of [1,2,4,6]) {
      if (v[i] !== null && v[i] <= 0) return fail(i,'Use a positive measurement or leave the field blank.');
    }
    if (v[10] !== null && (!Number.isInteger(v[10]) || v[10]<0)) return fail(10,'Enter a non-negative whole number of drugs.');
    if (v[1] !== null && v[2] !== null && v[1] < v[2]) return fail(2,'The lowest MAP in 6 h cannot exceed the last MAP in 2 h.');
    if (v[9] === 1 && (v[1] === null || v[2] === null || v[10] === null || v[1]<65 || v[10]>=2))
      return fail(9,'Check the stability rule. A Yes requires MAP coverage, last MAP ≥65 mm Hg and fewer than two active drugs.');
    for (const i of [5,7]) {
      if (v[i] !== null && (v[i-1] === null || v[i] >= v[i-1])) return fail(i,'A change requires a last measurement and a positive earlier value. Check the sign and units.');
    }
    if (!model) {
      const msg = 'Inputs checked. Select AHRF_local.json to calculate. Your entries will stay here.';
      status(msg);
      el('origin').textContent = msg;
      if (interactive) chooseFile(true);
      return;
    }
    const p = jointForecast(model, v);
    const missing = inputs.length - filled();
    showResult(p, 'Manual entry · 12-predictor model' +
      (missing ? ' · ' + missing + ' missing' : ''), v[6]);
    auto = true;
    if (interactive) jumpToResult();
  }
  function showResult(p, caption, lactate) {
    el('origin').textContent = caption + (lactate === null ? '. Without baseline lactate, the study cannot confirm success.' : '');
    el('risk').textContent = (100*p).toFixed(1)+'%';
    status(preview ? 'Precomputed example' : 'Probability updated · ' + el('risk').textContent, el('risk').textContent);
    el('ruler').hidden = false;
    el('ruler').querySelector('i').style.width = p*100+'%';
  }
  function exampleRow() {
    return cases[+el('case').value][+el('hour').value];
  }
  function displayCase() {
    invalidate();
    const row = exampleRow();
    row.slice(3).forEach((v, i) => setValue(i, v));
    showResult(row[1], 'Case '+(+el('case').value+1)+' · Hours '+row[0]+'–'+(row[0]+24)+' after stabilisation',row[9]);
  }
  function mode(example, copyValues = false) {
    if (preview === example && !copyValues) return;
    if (example) draft = inputs.map((_, i) => read(i));
    preview = example;
    auto = false;
    el('manual').setAttribute('aria-pressed', String(!preview));
    el('examples').setAttribute('aria-pressed', String(preview));
    el('form').classList.toggle('preview', preview);
    el('sheet').textContent = preview ? 'Synthetic assessment' : 'New assessment';
    el('hint').textContent = preview
      ? 'Precomputed example. Copy these values to replace the manual form and edit them.'
      : manualHint();
    el('feedback').hidden = preview;
    el('tryExample').hidden = preview || !!model;
    el('pickers').hidden = el('copy').hidden = !preview;
    el('access').hidden = el('clear').hidden = el('calculate').hidden = preview;
    inputs.forEach(input => { input.disabled = preview; });
    if (preview) return displayCase();
    (copyValues ? exampleRow().slice(3) : draft).forEach((v, i) => setValue(i, v));
    invalidate();
    if (copyValues && model) calculate(false);
    if (copyValues) inputs[8].focus();
  }
  function manualHint() {
    return model
      ? 'Use synthetic values only. Leave missing fields blank. A complete form scores automatically.'
      : 'New predictions need AHRF_local.json. No file? Select Example cases for precomputed results.';
  }
  function ready() {
    el('ready').textContent = 'Study model ready';
    el('ready').classList.add('active');
    el('load').hidden = el('tryExample').hidden = true;
    el('calculate').textContent = 'Calculate probability';
    if (!preview) el('hint').textContent = manualHint();
  }
  function chooseFile(submitted) {
    if (model || pending || preview) return;
    fromSubmit = submitted;
    el('file').click();
  }
  function fileMessage(message, scroll) {
    notice(message);
    status(message);
    el('origin').textContent = message;
    if (scroll) el('next').scrollIntoView({block:'center'});
  }
  el('load').onclick = () => chooseFile(false);
  el('tryExample').onclick = () => { mode(true); jumpToResult(); };
  el('jump').onclick = () => {
    if (preview || !el('ruler').hidden) jumpToResult();
    else if (!model) chooseFile(false);
    else el('calculate').scrollIntoView({block:'center'});
  };
  el('file').addEventListener('cancel', () => {
    if (!model && !preview) fileMessage('No file selected. Your values are still here. Choose AHRF_local.json or try Example cases.', fromSubmit);
  });
  el('file').onchange = async () => {
    const file = el('file').files[0];
    if (!file || pending) return;
    pending = true;
    const requested = fromSubmit;
    status('Verifying the model…');
    try {
      if (file.size>1000000) throw new Error();
      const bytes = await file.arrayBuffer();
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
      const hex = Array.from(digest, b => b.toString(16).padStart(2,'0')).join('');
      if (hex !== checksum) throw new Error();
      model = JSON.parse(new TextDecoder().decode(bytes));
    } catch {
      if (!preview) fileMessage('Model not loaded. Choose the original AHRF_local.json. Nothing was uploaded.',requested);
      return;
    } finally {
      pending = false;
      el('file').value = '';
    }
    ready();
    if (!preview) {
      invalidate();
      if (requested || (read(0) !== null && inputs.slice(1).some(i => i.value !== ''))) calculate(true);
    }
  };
  el('mg').onclick = () => unitChange(1);
  el('um').onclick = () => unitChange(88.4);
  el('clear').onclick = () => {
    auto = false;
    inputs.forEach((_,i) => setValue(i,null));
    invalidate();
    inputs[8].focus();
  };
  el('manual').onclick = () => mode(false);
  el('examples').onclick = () => mode(true);
  el('copy').onclick = () => mode(false, true);
  el('case').onchange = el('hour').onchange = displayCase;
  el('form').onsubmit = e => {e.preventDefault();if (!preview) calculate(true);};
  function explain(id) {
    el('description').replaceChildren(el(id).content.cloneNode(true));
    el('info').showModal();
    el('info').scrollTop = 0;
  }
  el('guide').onclick = () => explain('measures');
  el('about').onclick = () => explain('limitations');
  el('close').onclick = () => el('info').close();
  if (model) ready();
  invalidate();
})();
