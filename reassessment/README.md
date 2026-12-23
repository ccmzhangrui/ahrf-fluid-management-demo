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

Use an authorised, secure environment. Supply two prepared landmark tables as documented in [the schema](analysis/schema.md). No database extracts, fitted trees, individual scores or linkage keys are distributed. These scripts start after cohort assembly, time alignment and outcome classification. They do not extract hospital records or repeat the earlier feature selection. Access requires separate permission from [PhysioNet](https://physionet.org/content/mimiciv/3.1/) and [AmsterdamUMCdb](https://amsterdammedicaldatascience.nl/amsterdamumcdb/).

Run from this directory. Keep data and all fitted files outside the repository.

~~~sh
python -m pip install -r analysis/requirements.txt
python analysis/fit.py /secure/prepared
python analysis/evaluate.py /secure/prepared /secure/estimates
python analysis/examples.py /secure/prepared > /secure/examples.js
~~~

The fit uses five patient groups for internal assessment. The full MIMIC-IV fit scores AmsterdamUMCdb unchanged. The model estimates four mutually exclusive probabilities and sums the first two. Preserve the original landmark order, numeric identifiers and precision for exact replication. Open index.html locally to use the examples without fitting anything. Each example row holds hour, 12- and six-predictor probabilities and the 12 values in the order of F in fit.py. Predictor histories are illustrative, not a physiological simulator.

## Reading the output

The scripts write aggregate results to the private output directory. Sets compares complete outcomes with all classifiable assessments. Models and Paired report the AUROC, Brier score and exploratory review measures. Hours are relative to TP. First, lag and 6h carry forward the hour 2 score, the preceding score, or the score from hours 2, 8, 14 and 20. Each comparison uses the current 24-hour outcome. A carried score originally targeted an earlier window.

Intervals use 2000 paired patient bootstrap draws within each database, conditional on the scores. Predictor count and frequency comparisons were exploratory. The additional analyses of source timestamps need the original hospital event histories and are outside the scope of these scripts.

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
