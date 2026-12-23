'use strict';
// The array order matches the original fit. An absent measurement must be null.
function fieldIssue(v) {
  if (!Array.isArray(v) || v.length !== 12) return [0, 'Provide all 12 input slots.'];
  for (let i = 0; i < v.length; i++) {
    if (v[i] !== null && (!Number.isFinite(v[i]) || !Number.isFinite(Math.fround(v[i])))) {
      return [i, 'Enter a finite number or leave a missing value blank.'];
    }
  }
  if (v[0] === null || v[0] < 0) return [0, 'Enter the hours from ICU admission to T0*.'];
  if (v.slice(1).every(x => x === null)) return [8, 'Enter at least one measurement.'];
  for (const i of [1, 2, 4, 6]) {
    if (v[i] !== null && v[i] <= 0) return [i, 'A measured value must be positive.'];
  }
  if (![null, 0, 1, 2, 3].includes(v[3])) return [3, 'Choose KDIGO stage 0 to 3 or Missing.'];
  if (![null, 0, 1].includes(v[9])) return [9, 'Choose Yes, No or Missing.'];
  if (v[10] !== null && (!Number.isSafeInteger(v[10]) || v[10] < 0)) return [10, 'Enter a non-negative whole number.'];
  if (v[1] !== null && v[2] !== null && v[1] < v[2]) return [2, 'Lowest MAP in 6 h cannot exceed last MAP in 2 h.'];
  if (v[9] === 1 && (v[1] === null || v[2] === null || v[10] === null || v[1]<65 || v[10]>=2)) {
    return [9, 'Check stability against MAP coverage, the last MAP and the number of active drugs.'];
  }
  for (const i of [5, 7]) {
    if (v[i] !== null && (v[i-1] === null || v[i] >= v[i-1])) return [i, 'Check the last value, change and units. The earlier value must be positive.'];
  }
  return null;
}
if (typeof module !== 'undefined') module.exports = fieldIssue;
