# Fluid balance after circulatory stabilisation

**[Explore the six synthetic cases](https://ccmzhangrui.github.io/ahrf-fluid-management-demo/reassessment/)**

AHRF Fluid Balance Study Group

Dynamic prediction of negative fluid balance without adverse events in acute hypoxaemic respiratory failure: the effects of reassessment and outcome ascertainment

This directory accompanies the analysis of repeated 24-hour forecasts in acute hypoxaemic respiratory failure. It is separate from the earlier demonstration at the repository root. The six cases were constructed for teaching. They contain no patient records. The page displays precomputed probabilities from the original full development fits, accepts no patient input and makes no treatment recommendation.

## What was compared

Starting two hours after the first qualifying time of circulatory stability (TP), each assessment predicts survival over the next 24 hours with a net fluid balance of −1000 mL or lower, without repeated hypotension, renal deterioration or new renal replacement therapy, lactate rise, or escalation of vasoactive support. The last assessment is at hour 72. Its outcome window ends at hour 96.

The comparator uses 24-hour and 2-hour net balance, last mean arterial pressure, number of vasoactive drugs, creatinine and lactate. The 12-predictor model adds six measures. The balance-only model uses the preceding 24 hours. All three use the same labels and tree settings.

Complete outcome records require survival and continued intensive care for 24 hours with monitoring of all components. Adding failures documented despite incomplete monitoring changes the mix of outcomes. Unknown outcomes are excluded. Follow-up completeness cannot be known at the time of prediction. Archived summaries can cross the intended cutoff. Observations under usual care cannot establish a treatment effect.

## Reproducing the analysis

Use an authorised, secure environment. Supply two prepared landmark tables as documented in [the schema](analysis/schema.md). No database extracts, fitted trees, individual scores or linkage keys are distributed. These scripts start after cohort assembly, time alignment and outcome classification. They do not extract hospital records. A separate script audits historical selection. Access requires separate permission from [PhysioNet](https://physionet.org/content/mimiciv/3.1/) and [AmsterdamUMCdb](https://amsterdammedicaldatascience.nl/amsterdamumcdb/).

Run from this directory. Keep data and all fitted files outside the repository.

~~~sh
python -m pip install -r analysis/requirements.txt
python analysis/fit.py /secure/prepared
python analysis/evaluate.py /secure/prepared /secure/estimates
python analysis/examples.py /secure/prepared > /secure/examples.js
~~~

The fit uses five patient groups for internal assessment. The full MIMIC-IV fit scores AmsterdamUMCdb unchanged. The model estimates four mutually exclusive probabilities and sums the first two. Preserve the original landmark order, identifier strings and precision for exact replication. Open index.html locally to use the examples without fitting anything. Each example row holds hour, 12- and six-predictor probabilities and the 12 values in the order of F in fit.py. Predictor histories are illustrative, not a physiological simulator.

## Reading the output

The scripts write aggregate results to the private output directory. Sets compares complete outcomes with all classifiable assessments. Models and Paired report the AUROC, Brier score and exploratory review measures. Hours are relative to TP. First, lag and 6h carry forward the hour 2 score, the preceding score, or the score from hours 2, 8, 14 and 20. Each comparison uses the current 24-hour outcome. A carried score originally targeted an earlier window.

Intervals use 2000 paired patient bootstrap draws within each database, conditional on the scores. Predictor count and frequency comparisons were exploratory. The timestamp comparisons require prepared screened inputs. The scripts do not reconstruct event histories from the raw tables.

## Timing sensitivity analysis

Run `python analysis/timing.py /secure/prepared` on the extended [input schema](analysis/schema.md). For a synthetic demonstration of the original and alternative fits, run `python analysis/examples.py /secure/prepared` after both fitting steps. The same synthetic histories are used in both arms of the viewer.

The script retains the original folds. Patients with no originally classifiable outcome are allocated cyclically by sorted ID for the additional fits. Only development patients contribute to fitting. For all comparisons, the assessment cohort is defined separately from the training rule.

| Key | Fitting inputs | Training outcomes |
|---|---|---|
| old | Archived | All classifiable |
| clock | Time screened | All classifiable |
| complete | Time screened | Complete follow-up, original labels |
| mask | Time screened, paired masking | Complete follow-up, original labels |
| exact | Time screened | Complete follow-up, reconstructed labels |
| exactmask | Time screened, paired masking | Complete follow-up, reconstructed labels |

For paired masking, each training example appears once with its recorded features and once with its lactate features suppressed, with half weight on each copy. At prediction time the model sees one row with whatever values the time rule permits. The optional fallback in the demonstration uses exactmask only at assessments without a valid lactate concentration in the preceding 12 hours. All other predictions stay unchanged. The same rule is applied anew at each earlier assessment before carrying its forecast forward. A missing paired change alone does not trigger fallback. Select case 05 at hour 24 to see the difference. The candidate was developed after examining performance in the two databases. It has no independent prospective validation. Complete follow-up selects survivors who remained in intensive care and cannot be determined prospectively.

### Reassessment through 72 hours, model diagnostics and fluid balance trajectory phenotypes

Run the following commands in order on prepared tables, in a private directory. The [input definitions](analysis/schema.md) describe how to keep both group membership and score timing independent of outcome completeness. All key columns must retain their original text representation.

~~~sh
python analysis/diagnostics.py /secure/prepared /secure/results
python analysis/reassessment_72h.py /secure/results/private_scores /secure/results/schedules
python analysis/phenotypes.py /secure/prepared /secure/results/private_scores /secure/results/phenotypes
~~~

* **Diagnostics** refits the fixed 12 predictors with observed class labels. It reports training variance inflation factors, mean absolute contributions on the four raw margins, decile calibration and paired changes under the timestamp rules. The fold estimates condition on the historical predictor list. Some patients also contributed to its selection. Keep the entire output directory private, including `private_scores`.
* **Schedules** builds 2-hourly, 6-hourly and initial-only predictions before restricting to complete outcomes. The initial score was issued at hour 2 and the 6-hourly updates start at hour 2. Neither resets at midnight. Every comparison uses the same subsequent 24 hours at a given assessment. An older score originally targeted an earlier window.
* **Phenotypes** derives two clusters from four consecutive 6-hour net balances ending at circulatory stabilisation in MIMIC-IV. It applies the same limits and centres in AmsterdamUMCdb. Assignment is by stay. Rates, discrimination and contrasts use the same 2000 patient-level resamples, conditional on scores and assigned clusters. These exploratory groups cannot identify a treatment effect or establish the best update frequency.

### Earlier predictor selection

Run this step only to audit the earlier selection cohort (Tables S3 and S6). In a **separate environment**, install the versions in analysis/requirements.txt with xgboost **3.4.1** in place of 3.0.5. Run the command below.

~~~sh
python analysis/historical_selection.py /secure/historical.csv /secure/earlier_selection.csv
~~~

The input is the earlier MIMIC-IV training sample of 147,701 classifiable rows, with patient_id, orig_label and the ordered 104 candidate fields in MODEL_CANDIDATES. Supply the original order and precision. The six unresolved source variables and seven duplicate or audit terms were excluded before this step. The code repeats the three inner patient folds in the full sample and in each of five training folds. The one full-sample list was fixed for the later analyses. Do not repeat selection on the evaluation cohorts.

### Patient overlap between historical selection and current validation

This post hoc audit (Tables S7 and S9) needs authorised, linked assessment tables. Keep all inputs and patient-level output private. The historical file above must additionally contain stay_id and t. Use the same patient and stay keys in the two MIMIC-IV tables. In both tables t is the exact assessment time in hours from the same ICU admission, before rounding. Preserve original row order and precision. Identifiers are strings. The development and external files require patient_id, stay_id, t, elapsed, orig_label, orig_known, orig_c and the 104 archived candidate columns (including elapsed, once). Use the four classes in Table S5, with A, B, C and D encoded as 0, 1, 2 and 3. orig_known and orig_c are binary indicators for classifiable and complete outcomes. Include time zero and all later scores, including rows with unknown outcomes. Do not substitute screened measurements. The analysis starts from prepared tables and cannot validate source clocks.

1. Run the historical selection environment (XGBoost 3.4.1).

~~~sh
python analysis/isolate_selection.py /secure/historical.csv /secure/development.csv /secure/audit
~~~

2. Run the evaluation environment (XGBoost 3.0.5) on the same files.

~~~sh
python analysis/overlap_audit.py /secure/historical.csv /secure/development.csv /secure/external.csv /secure/audit/selection.json /secure/audit
~~~

In selection.json, folds 0 through 4 correspond to validation folds 1 through 5 in Fold_checks.csv. The value −1 denotes a single disjoint historical screen and 5 denotes current-cohort selection on all eligible MIMIC-IV rows for the external fit. The 109 people without classifiable outcomes are assigned cyclically for exclusion only and supply no outcome labels. The fitted models and the roll-forward schedules are evaluated at matching assessment keys.

* **exclude_fold** removes every held-out patient before all historical screening steps. The external fit has no Dutch selection rows by design, so its reference is unchanged.
* **historical_only** removes all current patients from the earlier selection pool in one pass. The current cohort still supplies the final fitting rows.
* **current_nested** drops the historical data source entirely and repeats selection within current training folds. This is a different development strategy. Its performance difference does not estimate the bias from patient overlap.

Overlap.csv counts matched patients and assessments. Performance.csv reports point estimates, paired differences versus the original model and pointwise percentile intervals from 2000 patient draws with fixed predictions. The net-benefit columns use an exploratory review threshold of 0.10 per 100 assessments. The day-one contrast starts at hour 4 to exclude the common initial score. Keep the original folds, seed, class definitions and feature budget fixed. These checks cannot undo earlier design decisions or establish real-time performance.
