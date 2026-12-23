/* Run offline under Node with the private study export. No patient records are needed. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const engine = require('./score.js');
const raw = fs.readFileSync(process.argv[2]);
const digest = require('node:crypto').createHash('sha256').update(raw).digest('hex');
const app = fs.readFileSync(path.join(__dirname, 'app.js'), 'utf8');
assert.ok(app.includes(digest), 'The study export differs from the one in the viewer.');
const model = JSON.parse(raw);
const src = fs.readFileSync(path.join(__dirname, '..', 'cases.js'), 'utf8');
const rows = JSON.parse(src.split(' = ')[1].split(';')[0]).flat();
assert.equal(rows.length, 216);
let maxError = 0;
for (const [,target, , ...input] of rows) {
  const p = engine(model, input);
  maxError = Math.max(maxError, Math.abs(p - target));
  assert.equal((100*p).toFixed(1), (100*target).toFixed(1));
}
assert.ok(maxError < 1e-6);
console.log('All 216 synthetic probabilities match. Maximum absolute error',maxError);
