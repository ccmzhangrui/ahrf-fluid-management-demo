"""Assess the effect of historical selection on the same archived assessment keys.

Run after isolate_selection.py. Use the manuscript environment (XGBoost 3.0.5).
Only aggregate results are written. Patient resampling conditions on fitted scores.
"""

import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
import xgboost as xgb
from fit import F, SIX, ONE, train, score
from timing import get_folds
from diagnostics import performance, bootstrap
from cluster import ci, auclist


def overlap(history, dev):
    keys = ["patient_id", "stay_id", "t"]
    assert history[keys].notna().all().all() and dev[keys].notna().all().all()
    assert history.patient_id.isin(dev.patient_id).any()
    assert not history.duplicated(keys).any()
    assert not dev.duplicated(keys).any()
    records = []
    for name, mask in [
        ("all_including_hour_zero", dev.elapsed.ge(0)),
        ("fitting", dev.orig_known.eq(1)),
        ("post_stability", dev.elapsed.gt(0)),
        ("classifiable", dev.elapsed.gt(0) & dev.orig_known.eq(1)),
        ("complete", dev.elapsed.gt(0) & dev.orig_c.eq(1)),
        ("successful", dev.elapsed.gt(0) & dev.orig_y.eq(1)),
    ]:
        m = dev[mask]
        h = m[m.patient_id.isin(history.patient_id)]
        identical = m.merge(
            history[keys + ["orig_label"]],
            on=keys,
            validate="one_to_one",
            suffixes=("", "_previous"),
        )
        records.append(
            dict(
                subset=name,
                patients=m.patient_id.nunique(),
                shared_patients=h.patient_id.nunique(),
                assessments=len(m),
                assessments_from_shared_patients=len(h),
                same_assessment=len(identical),
                same_class=int(
                    (
                        (identical.orig_label == identical.orig_label_previous)
                        & identical.orig_known.eq(1)
                    ).sum()
                ),
                successes=m.orig_y.sum(),
                successes_from_shared_patients=h.orig_y.sum(),
                same_assessment_successes=identical.orig_y.sum(),
            )
        )
    return pd.DataFrame(records)


def estimate(history, dev, external, specs):
    assert xgb.__version__ == "3.0.5"
    for t in [dev, external]:
        assert (
            t.patient_id.notna().all()
            and not t.duplicated(["stay_id", "elapsed"]).any()
        )
        assert t.orig_known.isin([0, 1]).all() and t.orig_c.isin([0, 1]).all()
        assert t.loc[t.orig_known.eq(1), "orig_label"].isin(range(4)).all()
        t["orig_y"] = t.orig_known.eq(1) & t.orig_label.isin([0, 1])
        assert (t.orig_y <= t.orig_c).all() and (t.orig_c <= t.orig_known).all()
    info = overlap(history, dev)
    dfold = get_folds(dev)
    selection = {(r["strategy"], r["fold"]): r["selected"] for r in specs}
    assert len(selection) == 12 and all(r["overlap_after"] == 0 for r in specs)
    assert len(specs) == 12 and all(len(set(v)) == len(v) == 12 for v in selection.values())
    for r in specs:
        j = r["fold"]
        if r["strategy"] == "current_nested":
            selected_from = dev[dev.orig_known.eq(1) & dfold.ne(j)]
        else:
            removed = dev.patient_id if j == -1 else dev.patient_id[dfold.eq(j)]
            selected_from = history[~history.patient_id.isin(removed)]
            assert not set(selected_from.patient_id).intersection(removed)
        assert len(selected_from) == r["n_screen"]
        assert selected_from.patient_id.nunique() == r["people_screen"]
        assert not set(selected_from.patient_id).intersection(dev.patient_id[dfold.eq(j)])
    flags = []
    dev["held_fold"] = dfold
    labels = dev.orig_label.to_numpy()
    for j in range(6):
        known = dev.orig_known.eq(1)
        tr = known & dfold.ne(j)
        ev = dev if j < 5 else external
        ix = dfold.eq(j) if j < 5 else np.ones(len(ev), dtype=bool)
        held = ev.loc[ix]
        if j < 5:
            assert not set(dev.patient_id[tr]).intersection(held.patient_id)
            earlier = history[~history.patient_id.isin(held.patient_id)]
            item = next(
                r for r in specs if r["strategy"] == "exclude_fold" and r["fold"] == j
            )
            assert len(earlier) == item["n_screen"] and not set(
                earlier.patient_id
            ).intersection(held.patient_id)
        panel = {
            "original": F,
            "six": SIX,
            "balance": ONE,
            "historical_only": selection["historical_only", -1],
            "current_nested": selection["current_nested", j],
        }
        if j < 5:
            panel["exclude_fold"] = selection["exclude_fold", j]
        else:
            # The full two-stage fit uses all historical MIMIC-IV rows.
            # AmsterdamUMCdb never contributes to selection or fitting.
            panel["exclude_fold"] = F
        cache = {}
        for key, cols in panel.items():
            assert len(cols) == len(set(cols))
            if tuple(cols) not in cache or key in (
                "exclude_fold",
                "historical_only",
                "current_nested",
            ):
                model = train(dev.loc[tr, cols].to_numpy(float), labels[tr].astype(int))
                cache[tuple(cols)] = score(model, held[cols].to_numpy(float))
            ev.loc[ix, key] = cache[tuple(cols)]
        if j < 5:
            z = ev.loc[ix & ev.orig_c.eq(1) & ev.elapsed.gt(0)]
            flags.append(
                dict(
                    fold=j + 1,
                    validation_patients=held.patient_id.nunique(),
                    fitting_patients=dev.loc[tr, "patient_id"].nunique(),
                    complete_patients=z.patient_id.nunique(),
                    with_selection_history=z.loc[
                        z.patient_id.isin(history.patient_id), "patient_id"
                    ].nunique(),
                    n=len(z),
                    events=int(z.orig_y.sum()),
                    changed=int((z.original != z.exclude_fold).sum()),
                    original_auc=performance(z.orig_y, z.original)["auc"],
                    isolated_auc=performance(z.orig_y, z.exclude_fold)["auc"],
                )
            )
    return info, pd.DataFrame(flags)


def attach(d, key, draws):
    d[key], d[key + "_lo"], d[key + "_hi"] = ci(draws)


def assess(db, t):
    q = t[t.elapsed.gt(0)].sort_values(["stay_id", "elapsed"]).reset_index(drop=True)
    assert q.groupby("stay_id").elapsed.min().eq(2).all()
    assert q.groupby("stay_id").elapsed.diff().dropna().eq(2).all()
    assert q.groupby("stay_id").patient_id.nunique().eq(1).all()
    pid = q.patient_id.to_numpy()
    idx, w = bootstrap(pid)
    y = q.orig_y.to_numpy(int)
    results = []
    for name, group in [
        ("complete", q.orig_c.eq(1)),
        ("classifiable", q.orig_known.eq(1)),
        ("reassessment_day1", q.orig_c.eq(1) & q.elapsed.between(4, 24)),
    ]:
        use = group.to_numpy()
        den = np.bincount(idx[use], minlength=w.shape[1])
        wt = np.vstack([np.ones(w.shape[1]), w])
        ns = wt @ den
        ys = y[use]

        def avg(v):
            return (wt @ np.bincount(idx[use], weights=v, minlength=len(den))) / ns

        def auc(p):
            return auclist(pid, p, y, use)

        better = np.maximum(0, avg(ys - (1 - ys) / 9) * 100)
        by_model = {}
        for key in [
            "original",
            "six",
            "balance",
            "exclude_fold",
            "historical_only",
            "current_nested",
        ]:
            pred = q[key].to_numpy(float)
            p = pred[use]
            assert np.isfinite(p).all()
            data = dict(
                database=db,
                subset=name,
                model=key,
                patients=q.patient_id[group].nunique(),
                **performance(ys, p),
                changed_vs_original=int((p != q.original[use].to_numpy()).sum()),
                mean_absolute_probability_change=np.mean(
                    abs(p - q.original[use].to_numpy())
                )
            )
            draws = dict(
                auc=auc(pred),
                brier=avg((p - ys) ** 2),
                net10=avg((p >= 0.1) * (ys - (1 - ys) / 9)) * 100,
            )
            draws["gain_over_default"] = draws["net10"] - better
            if name != "classifiable":
                # Carry before restricting. Earlier scores targeted earlier windows.
                first = q.groupby("stay_id")[key].transform("first").to_numpy()
                six = (
                    q[key]
                    .where((q.elapsed - 2) % 6 == 0)
                    .groupby(q.stay_id)
                    .ffill()
                    .to_numpy()
                )
                draws.update(initial_auc=auc(first), six_hour_auc=auc(six))
                draws["gain_initial"] = draws["auc"] - draws["initial_auc"]
                draws["gain_six_hour"] = draws["auc"] - draws["six_hour_auc"]
            by_model[key] = draws
            for metric, r in draws.items():
                attach(data, metric, r)
                attach(data, "delta_" + metric, r - by_model["original"][metric])
                if key not in ("original", "six", "balance") and metric in (
                    "auc",
                    "brier",
                    "net10",
                ):
                    attach(data, metric + "_minus_six", r - by_model["six"][metric])
                    attach(
                        data, metric + "_minus_balance", r - by_model["balance"][metric]
                    )
            results.append(data)
    return results


def run(history, dev, external, selected, out):
    out.mkdir(exist_ok=True, parents=True)
    info, folds = estimate(history, dev, external, selected)
    info.to_csv(out / "Overlap.csv", index=False)
    folds.to_csv(out / "Fold_checks.csv", index=False)
    scores = assess("MIMIC-IV", dev) + assess("AmsterdamUMCdb", external)
    pd.DataFrame(scores).to_csv(out / "Performance.csv", index=False)
    return dev, external


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("history", "development", "external", "selection_json", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()

    def read(path):
        return pd.read_csv(
            path,
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )

    run(
        read(args.history),
        read(args.development),
        read(args.external),
        json.loads(args.selection_json.read_text()),
        args.output,
    )
