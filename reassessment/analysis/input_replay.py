"""Trace paired scores on prepared histories. Run only on approved local data.

For each experiment the fit and outcomes are unchanged. Substitute a whole
group of inputs at both forecasts. These changes are descriptive, not additive.
Only aggregate results leave memory.
"""

from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from fit import F, S, train, score
from timing import get_folds

GROUPS = {
    "Lactate": ["lactate", "lactate_delta24"],
    "Fluid balance": ["net_pre24", "ts_net_b6"],
    "Circulation": ["map_recent", "map_min6", "stable", "n_pressors"],
    "Kidney": ["creatinine", "creatinine_delta24", "aki_stage_pre"],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    md, ad = [
        pd.read_csv(
            args.prepared / (s + "_timing.csv"),
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )
        for s in S
    ]
    fold = get_folds(md)
    for j in range(6):
        tr = md.loc[md.orig_known.eq(1) & fold.ne(j)]
        t = ad if j == 5 else md
        ev = ad if j == 5 else md.loc[fold.eq(j)]
        if j < 5:
            assert set(tr.patient_id).isdisjoint(ev.patient_id)
        model = train(tr[F].to_numpy(float), tr.orig_label.to_numpy(int))
        if j == 5:
            # The original release used the full fit for MIMIC-IV patients
            # with no training labels. They never supply an evaluation endpoint.
            unlabelled = ~md.patient_id.isin(tr.patient_id)
            if unlabelled.any():
                md.loc[unlabelled, "Archive"] = score(
                    model, md.loc[unlabelled, F].to_numpy(float)
                )

        def apply(name, cols, prefix="screen_", background=""):
            x = ev[[background + k for k in F]].set_axis(F, axis=1).copy()
            for v in cols:
                x[v] = ev[prefix + v]
            t.loc[ev.index, name] = score(model, x.to_numpy(float))

        apply("Archive", [])
        for name, cols in GROUPS.items():
            apply(name, cols)
        apply("Screen", F)
        if j == 5:
            apply("Registration", GROUPS["Lactate"], "registered_", "screen_")
    metrics = []
    features = []
    status = []
    for db, t in zip(["MIMIC-IV", "AmsterdamUMCdb"], [md, ad]):
        assert not t.duplicated(["stay_id", "elapsed"]).any()
        assert (
            t.orig_c.isin([0, 1]).all()
            and t.loc[t.orig_c.eq(1), "orig_known"].eq(1).all()
        )
        initial = t.loc[t.elapsed.eq(2)].set_index("stay_id")
        rules = {"Archive": "", "Screen": "screen_"}
        if db == "AmsterdamUMCdb":
            rules["Registration"] = "registered_"
        for lo, hi in [(4, 24), (2, 72)]:
            z = t.loc[t.elapsed.between(lo, hi) & t.orig_c.eq(1)].copy()
            init = initial.loc[z.stay_id].set_axis(z.index)
            assert (init.patient_id == z.patient_id).all()
            y = z.orig_label.isin([0, 1])
            for k in F:
                a = z[k].to_numpy(float)
                b = z["screen_" + k].to_numpy(float)
                features.append(
                    [
                        db,
                        lo,
                        hi,
                        len(z),
                        k,
                        np.isnan(a).sum(),
                        np.isnan(b).sum(),
                        (~np.isclose(a, b, atol=1e-7, rtol=0, equal_nan=True)).sum(),
                    ]
                )
            for name in [*rules, *GROUPS]:
                v = z[name].to_numpy(float)
                u = init[name].to_numpy(float)
                a = roc_auc_score(y, v)
                b = roc_auc_score(y, u)
                metrics.append(
                    [
                        db,
                        lo,
                        hi,
                        len(z),
                        y.sum(),
                        name,
                        a,
                        b,
                        a - b,
                        ((v - y) ** 2).mean(),
                        float(v.mean()),
                    ]
                )
            for name, prefix in rules.items():
                c = z[prefix + "lactate"].notna()
                f = init[prefix + "lactate"].notna()
                for u in [True, False]:
                    for v in [True, False]:
                        k = f.eq(u) & c.eq(v)
                        status.append(
                            [db, lo, hi, name, int(u), int(v), k.sum(), y[k].sum()]
                        )
    for filename, col, rows in [
        (
            "substitutions",
            "n positives substitution current_auc initial_auc gain brier mean_probability",
            metrics,
        ),
        (
            "availability",
            "rule initial_available current_available n positives",
            status,
        ),
        (
            "input_changes",
            "n predictor archived_missing screened_missing differing",
            features,
        ),
    ]:
        pd.DataFrame(rows, columns=("database start end " + col).split()).to_csv(
            args.out / (filename + ".csv"), index=False, float_format="%.8f"
        )


if __name__ == "__main__":
    main()
