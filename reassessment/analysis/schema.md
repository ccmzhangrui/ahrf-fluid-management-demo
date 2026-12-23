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

Forecast time s belongs to the history. Outcomes are assigned to (s, s + 24 h]. Laboratory pairs must be at least one hour apart. Keep unavailable values blank. No feature is filled with a future result. Archived hourly bins may nevertheless extend across cutoffs. The study supplement, Tables S1–S4 and S9–S11, gives operational rules and the timestamp audit.

An observed death or a confirmed adverse event establishes failure even if follow-up is incomplete. A balance above target by itself establishes failure only with complete monitoring. All successes require complete outcome records. Selection by complete outcome records is retrospective and does not require complete predictors.
