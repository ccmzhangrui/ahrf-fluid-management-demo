/* Evaluate the four original XGBoost margins in the published predictor order. */
'use strict';
function jointForecast(ensemble, values) {
  if (values.length !== 12 || !values.every(v => v === null || Number.isFinite(v))) {
    throw new Error('Expected twelve numbers or explicit missing values.');
  }
  const x = values.map(v => v === null ? null : Math.fround(v));
  const raw = new Float32Array(4).fill(0.5);
  for (let t = 0; t < ensemble.length; t++) {
    const tree = ensemble[t];
    let id = 0;
    while (tree[id].length > 1) {
      const [index, cut, left, right, missing] = tree[id];
      const v = x[index];
      id = v === null ? missing : v < cut ? left : right;
    }
    raw[t % 4] += tree[id][0];
  }
  const max = Math.max(...raw);
  const weight = Array.from(raw, m => Math.fround(Math.exp(Math.fround(m - max))));
  const sum = Math.fround(weight.reduce((a, b) => a + b, 0));
  return Math.fround(Math.fround(weight[0] / sum) + Math.fround(weight[1] / sum));
}
if (typeof module !== 'undefined') module.exports = jointForecast;
