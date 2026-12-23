# Prepared landmark tables

Use one file per database, mimic-iv.csv and amsterdam.csv, sorted within each intensive care stay. Keep all eligible rows including unknown outcomes. A row at hour 0 is eligible for fitting only. After it, use consecutive 2-hour assessments from hour 2 up to hour 72 while under observation.

| Column | Definition |
|---|---|
| patient_id, stay_id | Local patient and intensive care stay keys, unique within a database |
| elapsed | Hours since first qualifying stability |
| orig_known | 1 for success or established failure, 0 for unresolved |
| orig_c | 1 for complete outcome follow-up, 0 otherwise |
| orig_label | 0 for success at ≤−1500 mL, 1 for success above −1500 through −1000 mL, 2 above −1000 through −500 mL, 3 for failure at all targets. Blank if unresolved |
| icu_to_operational_t0_hours | Hours from ICU admission to qualifying respiratory entry |
| map_recent, map_min6 | Last valid MAP in 2 hours and minimum in 6 hours, mm Hg |
| aki_stage_pre | Last recorded KDIGO stage in 24 hours |
| creatinine, creatinine_delta24 | Last creatinine in 24 hours and difference from last qualifying earlier test within that period, mg/dL |
| lactate, lactate_delta24 | Last lactate in 12 hours and difference from last qualifying earlier test within 24 hours, mmol/L |
| net_pre24, ts_net_b6 | Intake minus output over 24 and 2 hours, mL |
| stable | Six-hour stability flag, 1 if met and 0 if failed |
| n_pressors | Number of active vasoactive drugs with positive rates |

Forecast time s belongs to the history. Outcomes are assigned to (s, s + 24 h]. Laboratory pairs must be at least one hour apart. Keep unavailable values blank. Do not deliberately backfill measurements from the future. The archived hourly bins sometimes crossed the intended cutoffs. The study supplement, Tables S1–S5 and S18–S20, gives operational rules and the timestamp audit.

An observed death or a confirmed adverse event establishes failure even if follow-up is incomplete. A balance above target by itself establishes failure only with complete monitoring. All successes require complete outcome records. Selection by complete outcome records is retrospective and does not require complete predictors.

## Timing analysis

For timing.py and diagnostics.py, append _timing to each input filename before .csv. Add twelve columns with the same names prefixed by screen_ and two columns named exact_complete and exact_label. The screen columns are the predictor values after applying the timestamp restrictions in supplementary Tables S18 and S19. The exact fields use reconstructed outcomes and the same coding as orig_c and orig_label. Include registered_lactate and registered_lactate_delta24 in the external table. These use measurement and registration by scoring, disregarding the last update time. The data preparation step must establish the mapping from event histories before fitting. The two rules represent alternative interpretations of recorded timestamps. They do not recover the actual first display time.

## Diagnostics and trajectory inputs

The diagnostics script uses the two timing tables above. It requires the original data columns, all screen_ columns and the two AmsterdamUMCdb registered_ fields. The exact outcome columns used by timing.py are optional for diagnostics. For screened MIMIC-IV lactate, use eligible ICU chart results in addition to same-admission hospital laboratory records as in Table S18. Use the same sources when computing the paired change. Do not backfill values stored after scoring. Keep patient_id and stay_id as strings. Stable lexicographic ordering matters when reproducing resampling intervals.

The private score files from diagnostics contain consecutive observations from hour 2 onwards. Archive uses the original fit and inputs. The old12 column applies the timestamp screen to the same trees. The regold12 column relaxes the screen only for the two AmsterdamUMCdb lactate fields. Patients without any classifiable outcomes are excluded from model fitting. Their archived scores use the full development fit. Their screened scores use the additional allocation in timing.py. They contribute no eligible endpoints.

For the phenotype analysis add mimic-iv_history.csv and amsterdam_history.csv to the prepared directory. Include every eligible stay exactly once and retain the original derivation row order. Columns are patient_id, stay_id, s0, s1, s2 and s3. The four numeric fields are intake minus output (mL) over (−24, −18], (−18, −12], (−12, −6] and (−6, 0] hours relative to stabilisation. Apply the source timestamp screen at hour 0. Leave a value blank if intake or output is missing. Optional columns e0 to e3 repeat the intervals using only event times to evaluate reclassification. No measurement after stabilisation or subsequent outcome is used to assign a cluster. Never put these source files, individual score tables, fitted trees or linkage keys in version control.

## Optional AmsterdamUMCdb source check

Keep `amsterdam_timing.csv` and `assessment_times.csv` in the prepared directory. The latter has one row per stay_id (numeric admissionid) and elapsed hour, with t equal to the assessment time in fractional hours since that admission. Do not derive t by rounding a clock to the nearest hour. In the restricted source directory provide `01_cohort_anchors.csv.gz` with unique admissionid and admittedat, and `03_numeric_state.csv.gz` with admissionid, itemid, unit, value, measuredat, registeredat and updatedat. All four source times share one origin and use milliseconds. The optional module checks item 10053, concentrations in mmol/L from 0.1 to 30, and windows open on the left. The screening rule uses measurement and the latest available recording timestamp. Exclude records without either recording timestamp. Registration requires measurement and registration by assessment, regardless of a later update. The audit counts distinct admission and measurement time pairs. It cannot distinguish multiple specimens taken at exactly the same time.

## Fixed reference convention for the archived evaluation

For an assessment at s, an observation at s belongs to the history. Use (s − L, s] for L = 2, 6, 12 or 24 hours. Assign subsequent events to (s, s + 24 hours]. At hour 72 the last window ends at hour 96. A drug active at s is baseline exposure. Use the last MAP within 2 hours and minimum within 6 hours by original observation time. Use the archived drug history for stability and active agents. Do not replace the archived 2-hour and 24-hour net balances with newly apportioned infusions in the reference data. Use the last valid archived lactate in 12 hours and creatinine in 24 hours. The signed change subtracts the latest eligible preceding result within 24 hours, at least 1 hour before the last measurement. Conflicting values at the latest time invalidate the level and change. Conflicting values at the comparison time invalidate the change.

Use the same archived labels, folds and histories for all reference schedules. The time-screened and registration histories are distinct, post hoc stress tests. They must never be spliced into the archived estimates according to observed performance. Rows for patients with no classifiable training outcomes use the full development fit for archived scores and contribute no endpoints. This convention reconstructs retrospective records, including the limitations of upstream binning. It is not a live-data specification.
