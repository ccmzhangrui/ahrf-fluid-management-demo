"""Analyse the fixed predictor list. Only run in an authorised private workspace."""

from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import xgboost as xgb
from scipy.special import expit, logit
from scipy.optimize import brentq
from sklearn.metrics import average_precision_score, roc_auc_score
from fit import F, S, SEED, train, score
from cluster import ci, auclist, N
from timing import extract, get_folds


def vif(x):
    """Median substitution is limited to this design-matrix diagnostic."""
    a = x.to_numpy(float)
    a = np.where(np.isfinite(a), a, np.nanmedian(a, axis=0))
    a = (a - a.mean(axis=0)) / a.std(axis=0)
    out = []
    for i in range(a.shape[1]):
        y = a[:, i]
        z = np.delete(a, i, axis=1)
        resid = y - z @ np.linalg.lstsq(z, y, rcond=None)[0]
        out.append(1 / max(np.mean(resid**2), 1e-12))
    return np.array(out)


def performance(y, p):
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    x = logit(np.clip(p, 1e-7, 1 - 1e-7))

    def offset(t):
        return brentq(lambda a: expit(t + a).mean() - y.mean(), -1200, 1200)

    def derivative(b):
        t = b * x
        return (x * (y - expit(t + offset(t)))).mean()

    return dict(
        n=len(y),
        pos=int(sum(y)),
        obs=y.mean(),
        pred=p.mean(),
        auc=roc_auc_score(y, p),
        brier=np.mean((y - p) ** 2),
        citl=offset(x),
        slope=brentq(derivative, -100.0, 100.0),
        ap=average_precision_score(y, p),
    )


def bootstrap(patient):
    idx, levels = pd.factorize(patient, sort=True)
    n = len(levels)
    rng = np.random.default_rng(SEED)
    w = np.array(
        [np.bincount(rng.integers(n, size=n), minlength=n) for _ in range(N)], np.int32
    )
    return idx, w


def calibration(db, patient, score_values, y, complete):
    ids, draws = bootstrap(patient)
    n = draws.shape[1]
    bins = pd.qcut(score_values[complete], 10, labels=False, duplicates="raise")
    for b in range(10):
        sel = np.flatnonzero(complete)[bins == b]
        ys = y[sel]
        ps = score_values[sel]
        counts = draws @ np.bincount(ids[sel], minlength=n)
        events = draws @ np.bincount(ids[sel], weights=ys, minlength=n)
        assert counts.min() > 0
        lo, hi = np.quantile(events / counts, [0.025, 0.975])
        yield dict(
            database=db,
            decile=b + 1,
            n=len(sel),
            patients=len(np.unique(ids[sel])),
            events=sum(ys),
            predicted=ps.mean(),
            observed=ys.mean(),
            lo=lo,
            hi=hi,
            min_score=ps.min(),
            max_score=ps.max(),
        )


def run(root, out):
    out.mkdir(parents=True, exist_ok=True)
    private = out / "private_scores"
    private.mkdir(exist_ok=True, mode=0o700)
    dev, ext = [
        pd.read_csv(
            root / (site + "_timing.csv"),
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )
        for site in S
    ]
    for t in (dev, ext):
        assert not t.duplicated(["stay_id", "elapsed"]).any()
        assert t[["patient_id", "stay_id", "elapsed"]].notna().all().all()
        assert t.orig_known.isin([0, 1]).all() and t.orig_c.isin([0, 1]).all()
        assert t.loc[t.orig_known.eq(1), "orig_label"].isin(range(4)).all()
        t["orig_y"] = t.orig_label.isin([0, 1]) & t.orig_known.eq(1)
        assert (t.orig_y <= t.orig_c).all() and (t.orig_c <= t.orig_known).all()
    folds = get_folds(dev)
    known_patient = dev.patient_id.isin(dev.loc[dev.orig_known.eq(1), "patient_id"])
    vf = []
    vals = [np.full((len(t), len(F)), np.nan) for t in (dev, ext)]
    for j in range(6):
        internal = j < 5
        mask = dev.orig_known.eq(1) & (folds.ne(j) if internal else True)
        x = dev.loc[mask, F]
        vf.append(vif(x))
        m = train(x.to_numpy(float), dev.orig_label[mask].to_numpy(int))
        t = dev if internal else ext
        held = folds.eq(j) if internal else np.ones(len(t), bool)
        if internal:
            assert not set(dev.patient_id[mask]) & set(t.patient_id[held])
        arch_held = (held & known_patient) if internal else held
        t.loc[arch_held, "archive"] = score(m, t.loc[arch_held, F].to_numpy(float))
        if not internal and (~known_patient).any():
            dev.loc[~known_patient, "archive"] = score(
                m, dev.loc[~known_patient, F].to_numpy(float)
            )
        screen = extract(t.loc[held], F, "screen_")
        t.loc[held, "old12"] = score(m, screen.to_numpy(float))
        if not internal:
            for col in ("lactate", "lactate_delta24"):
                screen[col] = t.loc[held, "registered_" + col]
            t.loc[held, "regold12"] = score(m, screen.to_numpy(float))
        eligible = held & t.orig_known.eq(1) & t.elapsed.gt(0)
        dm = xgb.DMatrix(t.loc[eligible, F].to_numpy(float), nthread=2)
        shap = m.predict(dm, pred_contribs=True)
        np.testing.assert_allclose(
            shap.sum(axis=-1), m.predict(dm, output_margin=True), atol=3e-5, rtol=0
        )
        vals[int(not internal)][eligible] = np.abs(shap[:, :, :-1].astype(float)).mean(
            axis=1
        )
    result = pd.DataFrame(
        dict(
            feature=F,
            Refit_VIF=vf[-1],
            Training_folds_VIF_min=np.min(vf[:-1], axis=0),
            Training_folds_VIF_max=np.max(vf[:-1], axis=0),
        )
    )
    cal, checks = [], []
    for site, db, t, sv in zip(S, ["MIMIC-IV", "AmsterdamUMCdb"], [dev, ext], vals):
        for label, field in [("Complete", "orig_c"), ("Classifiable", "orig_known")]:
            chosen = t[field].eq(1) & t.elapsed.gt(0)
            assert np.isfinite(sv[chosen]).all()
            result[db + "_" + label + "_SHAP"] = sv[chosen].mean(axis=0)
        rules = {"Archive": "archive", "Screen": "old12"}
        if site == S[1]:
            rules["Registration"] = "regold12"
        b = t.loc[t.elapsed.gt(0)].sort_values(["stay_id", "elapsed"])
        b[
            ["patient_id", "stay_id", "elapsed", "orig_c", "orig_y", *rules.values()]
        ].to_csv(private / (site + ".csv"), index=False)
        c = b.orig_c.to_numpy(bool)
        pid = b.patient_id.to_numpy()
        y = b.orig_y.to_numpy(int)
        for name, column in rules.items():
            p = b[column].to_numpy(float)
            a = auclist(pid, p, y, c)
            if name == "Archive":
                ref = a
                cal.extend(calibration(db, pid, p, y, c))
            dif, lo, hi = ci(a - ref)
            checks.append(
                dict(
                    database=db,
                    rule=name,
                    **performance(y[c], p[c]),
                    lo=ci(a)[1],
                    hi=ci(a)[2],
                    change=dif,
                    change_lo=lo,
                    change_hi=hi
                )
            )
    for name, rows in [
        ("SHAP_VIF", result),
        ("Calibration", cal),
        ("Robustness", checks),
    ]:
        pd.DataFrame(rows).to_csv(out / (name + ".csv"), index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    run(args.input, args.output)
