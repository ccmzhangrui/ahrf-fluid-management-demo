# Fluid balance after circulatory stabilisation

**[Explore the six synthetic cases](https://ccmzhangrui.github.io/ahrf-fluid-management-demo/reassessment/)**

**[Open the 12-predictor calculator](https://ccmzhangrui.github.io/ahrf-fluid-management-demo/reassessment/calculator/)**

AHRF Fluid Balance Study Group

Outcome ascertainment and the value of repeated predictions of negative fluid balance without adverse events in acute hypoxaemic respiratory failure

This directory accompanies the analysis of repeated 24-hour forecasts in acute hypoxaemic respiratory failure. It is separate from the earlier demonstration at the repository root. The six cases were constructed for teaching. They contain no patient records. The page displays precomputed probabilities from the original full development fits, accepts no patient input and makes no treatment recommendation.

## Research calculator access

For a synthetic demonstration, open **Example cases** in the calculator. The standard manual form runs locally with an authorised model export. For an invited demonstration without an export, open the complete private link supplied by the host. Only the host has the fitted weights. A bare live page has no access to a session.

An invitation is valid for up to four hours and 240 calculations across all visitors. It ends if the study host disconnects permanently. Use synthetic values only. The invitation implementation uses an outbound secure WebSocket connection to the EMQX public test broker. The browser and study host encrypt the requests and responses before sending them. The broker can observe IP addresses, message sizes, timings and routing information. Anyone with the full link can submit requests during the session. Never post an invitation in this repository. This trial does not support clinical use, patient data or continuous availability. For ongoing access use an approved, authenticated service on a dedicated host.

The [service source](service/) contains the application and verification scripts. The fitted model is excluded. No web server runs on GitHub Pages.

## Predictor selection and final training

The original panel came from 117 candidates. Source and redundancy checks left 104, minimum 30% observed coverage left 83, and pairwise screening left 79. Patient-grouped teacher fits ranked predictors by held-out mean absolute contributions. A mandatory time variable, paired levels and changes, and a collinearity check determined the 12 terms. An early exploratory fit used equal weights for the observed class and teacher probabilities. The released analysis reproduces selection and the observed-outcome model only. The exploratory fit supplied no predictions to the calculator or validation results. See [selection](analysis/historical_selection.py), [fitting](analysis/fit.py), [SHAP and VIF](analysis/diagnostics.py) and [held-out patient exclusion](analysis/isolate_selection.py).

## What was compared

Starting two hours after the first qualifying time of circulatory stability (TP), each assessment predicts survival over the next 24 hours with a net fluid balance of −1000 mL or lower, without repeated hypotension, renal deterioration or new renal replacement therapy, lactate rise, or escalation of vasoactive support. The last assessment is at hour 72. Its outcome window ends at hour 96.

The study evaluated repeated forecasts from the original 12-predictor model. A post hoc comparison used six of its predictors in a separate fit. These were net balance over 24 and 2 hours, the last mean arterial pressure within 2 hours, the number of active vasoactive drugs, the last creatinine within 24 hours and the last lactate within 12 hours. The balance-only model uses the preceding 24 hours. All three use the same labels and tree settings.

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

### Calculator for synthetic assessments

The [calculator](calculator/) opens in **Manual entry** with 12 empty fields. Choose **Load local model** and select the authorised `AHRF_local.json` on your device. Alternatively fill the form first and choose **Load model & calculate**. The page checks the export before scoring the current values. All 12 fields filled in and valid trigger automatic scoring with the model loaded. For partial data, supply the required time and at least one measurement and select **Calculate probability**. After the first calculation, editing an input updates the estimate. Clearing the form resets this behaviour. No file is required to open the examples. **Example cases** gives 216 precomputed assessments. You can inspect them without changing the manual draft or explicitly copy one into the form. The [case viewer](./) displays the original model by default. Expand **Exploratory analyses** to see the post hoc comparator or the fallback for missing lactate. To calculate a new synthetic scenario, load the original study export on the authorised device. The calculator evaluates the four-class model in memory, with no alternate fit or local calibration. It does not transmit inputs, persist assessments or include model weights. Use synthetic values only. This is a retrospective research demonstration with unverified real-time availability of some measurements.

[PhysioNet guidance](https://physionet.org/news/post/mimic-derived-datasets-models/) applies to derived models. Keep model files private. The study fit must be reproduced on the approved inputs in the exact original row and feature order with XGBoost 3.0.5. The calculator checks the SHA-256 digest of the local export against the original. A different fit cannot be substituted.

~~~sh
python analysis/export_local_model.py /secure/prepared/archive.ubj /secure/AHRF_local.json
node calculator/check.cjs /secure/AHRF_local.json
~~~

Open the downloaded calculator/index.html in a browser with Web Crypto support, select **Load local model**, then choose the local JSON. Keep the relative paths to cases.js and the calculator files unchanged. Changes in the two paired laboratory values are signed differences. Creatinine unit changes apply to both fields. The hour selector loads a new example at that hour. It is not a thirteenth predictor.

### Why did reselection change the estimates?

These exploratory analyses start with the same linked tables as the overlap audit. Use a fresh, empty choices directory. Never commit intermediate data. Use the historical selection environment for step 1, then the evaluation environment for steps 2 and 3.

~~~sh
python analysis/panel_stability.py /secure/historical.csv /secure/development.csv /secure/choices
python analysis/panel_effects.py /secure/development.csv /secure/external.csv /secure/choices /secure/panels
python analysis/panel_refits.py /secure/development.csv /secure/external.csv /secure/panels
~~~

1. Vary only the source of selection data, the eligibility of the lactate change term, or the inner resampling seed. Match historical sample sizes by people, without matching event counts or numbers of visits. Exclude every current validation patient before each selection. The historical sample for the matched-size experiments excludes all current patients.
2. Refit the lists with the original settings and folds. Assess complete outcomes at hours 2–72. Paired intervals use 2000 patient-level resamples, conditional on predictions. Fixed-size substitutions restore a group and remove the lowest-ranked alternatives. A separate 32-combination analysis averages changes over all 120 orders of five operations. These include dropping new terms and restoring four clinical groups. Intermediate models vary in size. This decomposition describes differences between fitted lists, not causality or patient-level SHAP values.
3. Hold lists, folds and outcomes fixed and repeat final tree fitting with ten seeds including the original. Ranges across experiments describe sensitivity and are not confidence intervals.

The original and six-predictor fits are preserved. The new experiments explain the earlier analysis and do not select an updated model using external results.

### Paired first-day sensitivity analyses

Use the timing tables described in [the schema](analysis/schema.md). Keep the original row order, endpoint, patient groups, predictors and model settings. Run the following command locally in the evaluation environment.

~~~sh
python analysis/paired_sensitivity.py /secure/prepared /secure/paired
~~~

The script recreates the original 12-predictor fits, then changes the input histories at scoring without refitting for each timestamp rule. The first-day comparison starts at hour 4 because all schedules use the same score at hour 2. For each later assessment the reference is the initial probability or the last scheduled six-hourly probability. Both forecasts are compared with the same subsequent 24-hour outcome. Carrying an earlier forecast forward changes its target window.

* `checks.csv` provides checks on discrimination and calibration at hours 2–72.
* `paired.csv` gives each AUROC and the paired difference. Use `hours=2-72` and `restriction=Complete` for Figure 1I and Table S15B. Use `hours=4-24` for the first-day analysis in Table S21A. Table S21B separately uses reconstructed outcomes from the timing analysis. The optional availability checks in this file restrict baseline lactate at the initial and current assessments, or at all three scheduled assessments under every clock. Overlapping windows can share one test.
* `clock_contrasts.csv` subtracts the update gain under one timestamp rule from the gain under another on identical assessments. Use the columns `clock` minus `minus`. These are paired differences of differences. The comparison is omitted when the eligible set can change across rules.

Each database uses the same 2000 resamples of patients across schedules and input rules. The estimates condition on fixed predictions. Pointwise percentile intervals do not adjust for multiple comparisons. The timing checks are post hoc. They cannot reconstruct the exact historical version of a result or establish that repeating a forecast improves treatment decisions.

### Trace the archived estimates and isolate the input changes

The reference analysis used a fixed list of 12 predictors, the recorded MAP observation time, a stability indicator combining those pressures with archived drug histories, and the archived laboratory, renal and fluid summaries. It used archived outcome labels. It did not require a separate timestamp for the first display of each value. A nominal time cutoff applied to an aggregate is only as accurate as the time assigned to it. Reproduction of archived predictions does not establish prospective availability.

~~~sh
python analysis/input_replay.py /secure/prepared /secure/paired
python analysis/link_lactate.py /secure/prepared /secure/source /secure/paired
~~~

The first command uses the same prepared inputs as the paired analysis. It applies each replacement at both the current and reference times. The columns in `substitutions.csv` include each AUROC and their difference. The single-group rows alter just the indicated inputs in the archived model. They are not additive components. `availability.csv` counts paired lactate availability by rule. `input_changes.csv` counts changed or missing inputs. The registration-only relaxation on an otherwise screened background is distinct from replacing lactate alone on an archived background.

The optional second command requires PyArrow (tested with 21.0.0). Use the approved AmsterdamUMCdb source export and the locked assessment times described in [the schema](analysis/schema.md). The script verifies that the prepared lactate levels and changes match source-derived values under both alternatives at all complete assessments. It reports only grouped counts and update delays in `lactate_linkage.csv`. The historical standardised laboratory extract and the item-level export differ at some assessments. The [data dictionary](https://github.com/AmsterdamUMC/AmsterdamUMCdb/wiki/numericitems) distinguishes registration from an update. Neither field is a verified bedside release time.

### Ranking at a common hour and within the same stay

After running diagnostics, run the following command outside a public data directory.

~~~sh
python analysis/rank_checks.py /secure/results/private_scores /secure/results/ranking
~~~

Use hours 2–72 in both files for Tables S15a and S15b. Figure 1J uses the Archive rows comparing every two hours with every six hours. Earlier probabilities are carried forward before restricting the evaluation to complete outcomes. No model is refitted. The code also provides first-day estimates and additional same-hour comparisons for sensitivity checks.

* `same_hour.csv` compares a success with a failure in a different patient at the same hour after stabilisation. The numerator and denominator are summed over hours, giving more weight to hours with more eligible pairs. A tie receives half credit. Patient bootstrap draws start from all scored patients and preserve the paired comparisons.
* `within_stay.csv` compares times in the same stay. We require both a complete success and a complete failure. We average stay-specific AUROCs within a patient and give each eligible patient equal weight. The initial score is constant within a stay and is omitted. Resampling is restricted to the contributing patients.
* Both analyses use 2000 patient-level percentile bootstrap replicates (seed 48027) with predictions fixed. Confidence intervals are pointwise. Outcome windows overlap. The within-stay subset is defined by later outcomes and cannot identify a treatment window. Neither analysis validates real-time availability or a treatment rule.

### Exploratory decision curves

Run `python analysis/decision_curves.py /secure/prepared /secure/results/Decision_curves.csv` on the scored tables to reproduce the aggregate curves in Fig. S11. The output uses the original 12-predictor model at hours 2–72 on complete outcome records. A flag means hypothetical review. Thresholds run from 0% to 30% in increments of 0.1 percentage points. Net benefit is per 100 assessments. The 10% example is exploratory. No review intervention or change in treatment was evaluated.
