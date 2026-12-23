"""Reproduce Table S15 and the schedule ROC curves from prepared predictions.

Usage: python reassessment_72h.py INPUT_DIRECTORY OUTPUT_DIRECTORY
The two files mimic-iv.csv and amsterdam.csv each contain all consecutive
post-stabilisation scores (including those with incomplete outcomes), with
one row per stay_id and elapsed hour. Use distinct patient_id and stay_id
fields and elapsed in hours (2, 4, ..., at most 72). orig_c is the complete
outcome flag (0/1), orig_y the success indicator (1 for a confirmed success
and 0 otherwise). Only complete outcomes enter performance calculations.
archive is the probability from the locked 12-predictor model. old12 is its
time-screened probability and regold12 (AmsterdamUMCdb only) the alternative
under registration. See Tables S2 and S18. Use patient-held-out scores for
MIMIC-IV and frozen scores for AmsterdamUMCdb. Do not reset at midnight.
No patient-level data are included. Requires numpy, pandas and scikit-learn.
"""

import argparse
import json
from pathlib import Path
import pandas as pd
import numpy as np
from sklearn.metrics import roc_auc_score, roc_curve, auc

N = 2000
SEED = 20261122


def auclist(patient, score, outcome, mask, n=N):
    i, pids = pd.factorize(patient, sort=True)
    assert i.min() == 0
    P = len(pids)
    sub = np.flatnonzero(mask)
    ix = sub[np.argsort(score[sub], kind="stable")]
    a = score[ix]
    sp = np.r_[0, 1 + np.flatnonzero(a[1:] != a[:-1])]
    t = outcome[ix].astype(int)
    u = i[ix]
    assert set(np.unique(t)) == {0, 1}

    def f(w):
        w = w[u]
        pos = np.add.reduceat(w * t, sp)
        neg = np.add.reduceat(w * (1 - t), sp)
        d = pos.sum() * neg.sum()
        return pos @ (np.cumsum(neg) - 0.5 * neg) / d if d else np.nan

    r = np.random.default_rng(SEED)
    au = f(np.ones(P))
    assert np.isclose(au, roc_auc_score(outcome[sub], score[sub]), atol=1e-12)
    v = np.array([f(np.bincount(r.integers(P, size=P), minlength=P)) for k in range(n)])
    return np.r_[au, v]


def ci(v):
    assert np.isfinite(v).all()
    return [v[0], *np.quantile(v[1:], [0.025, 0.975])]


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input_dir", type=Path)
parser.add_argument("output_dir", type=Path)
args = parser.parse_args()
Q = T = args.output_dir
Q.mkdir(parents=True, exist_ok=True)
windows = {
    "2-72": (2, 72),
    "4-72": (4, 72),
    "2-24": (2, 24),
    "4-24": (4, 24),
    "26-48": (26, 48),
    "50-72": (50, 72),
}
rows = []
pairs = []
curves = {}
coverage = []
for db, site in [("MIMIC-IV", "mimic-iv"), ("AmsterdamUMCdb", "amsterdam")]:

    a = pd.read_csv(
        args.input_dir / (site + ".csv"),
        dtype={"patient_id": str, "stay_id": str},
        float_precision="round_trip",
    )
    assert a[["patient_id", "stay_id", "elapsed"]].notna().all().all()
    assert not a.duplicated(["stay_id", "elapsed"]).any()
    a = a.sort_values(["stay_id", "elapsed"]).reset_index(drop=True)
    assert a.orig_c.isin([0, 1]).all() and a.orig_y.isin([0, 1]).all()
    b = a
    assert a.groupby("stay_id").elapsed.min().eq(2).all()
    assert a.groupby("stay_id").elapsed.diff().dropna().eq(2).all()
    assert a.groupby("stay_id").patient_id.nunique().eq(1).all()
    assert a.elapsed.max() == 72
    p = a.patient_id.to_numpy()
    h = a.elapsed.to_numpy().astype(int)
    y = a.orig_y.to_numpy(int)
    c = a.orig_c.to_numpy(bool)
    assert np.all(y <= c)
    pid, names = pd.factorize(p, sort=True)
    P = len(names)
    rand = np.random.default_rng(SEED)
    boot = np.vstack(
        [np.ones(P)]
        + [np.bincount(rand.integers(P, size=P), minlength=P) for _ in range(N)]
    )
    current = (h - 2) % 6 == 0
    assert all(
        c.sum()
        == sum(
            (c & (h >= l) & (h <= u)).sum() for l, u in [(2, 24), (26, 48), (50, 72)]
        )
        for _ in range(1)
    )
    curves[db] = {}
    for clock, score in [("Archive", a.archive), ("Screen", b.old12)] + (
        [("Registration", b.regold12)] if site == "amsterdam" else []
    ):
        full = score.to_numpy(float)
        assert np.isfinite(full).all() and full.max() <= 1 and full.min() >= 0
        po = {
            "Every 2 h": full,
            "Every 6 h": score.where(current)
            .groupby(a.stay_id)
            .ffill()
            .to_numpy(float),
            "Hour 2 only": score.groupby(a.stay_id).transform("first").to_numpy(float),
        }
        lookup = pd.Series(
            full, index=pd.MultiIndex.from_frame(a[["stay_id", "elapsed"]])
        )
        for name, rh in zip(po, [h, h - (h - 2) % 6, np.full(len(h), 2)]):
            actual = lookup.reindex(
                pd.MultiIndex.from_arrays([a.stay_id, rh])
            ).to_numpy()
            np.testing.assert_array_equal(actual, po[name])
            assert (rh <= h).all()
        for w, (lo, hi) in windows.items():
            if clock != "Archive" and w not in ["2-72", "4-72", "4-24"]:
                continue
            m = c & (h >= lo) & (h <= hi)
            sc = (h >= lo) & (h <= hi)
            if clock == "Archive":
                curves[db][w] = {}
            n = int(m.sum())
            successful = int(y[m].sum())
            base = dict(
                database=db,
                timing=clock,
                hours=w,
                assessments=n,
                successes=successful,
                patients=len(set(p[m])),
                stays=a[m].stay_id.nunique(),
                all_scored=int(sc.sum()),
                at_6h_refresh=int((m & current).sum()),
            )
            estimates = {}
            den = boot @ np.bincount(pid[m], minlength=P)
            for name, prob in po.items():
                A = auclist(p, prob, y, m)
                bs = (
                    boot @ np.bincount(pid[m], (prob[m] - y[m]) ** 2, minlength=P)
                ) / den
                estimates[name] = (A, bs)
                f, t, _ = roc_curve(y[m], prob[m])
                assert abs(auc(f, t) - A[0]) < 1e-12
                if clock == "Archive":
                    curves[db][w][name] = dict(
                        roc=list(zip(f, t)), auc=ci(A), bs=ci(bs)
                    )
                rows.append(
                    dict(
                        **base,
                        policy=name,
                        **dict(
                            zip(
                                [
                                    "auroc",
                                    "auroc_l95",
                                    "auroc_u95",
                                    "brier",
                                    "brier_l95",
                                    "brier_u95",
                                ],
                                ci(A) + ci(bs),
                            )
                        )
                    )
                )
            for first, second in [
                ("Every 2 h", "Every 6 h"),
                ("Every 2 h", "Hour 2 only"),
                ("Every 6 h", "Hour 2 only"),
            ]:
                av, bv = estimates[first]
                aw, bw = estimates[second]
                da = ci(av - aw)
                dbs = ci(bv - bw)
                pairs.append(
                    dict(
                        **base,
                        policy=first,
                        comparator=second,
                        **dict(
                            zip(
                                [
                                    "delta_auroc",
                                    "delta_auroc_l95",
                                    "delta_auroc_u95",
                                    "delta_brier",
                                    "delta_brier_l95",
                                    "delta_brier_u95",
                                ],
                                da + dbs,
                            )
                        )
                    )
                )
            print(
                db,
                clock,
                w,
                n,
                successful,
                base["patients"],
                *(round(v[0][0], 4) for v in estimates.values()),
                "2-6",
                np.round(ci(estimates["Every 2 h"][0] - estimates["Every 6 h"][0]), 4),
                "2-first",
                np.round(
                    ci(estimates["Every 2 h"][0] - estimates["Hour 2 only"][0]), 4
                ),
                flush=True
            )
pd.DataFrame(rows).to_csv(
    Q / "Schedule_performance.csv", index=False, float_format="%.10f"
)
pd.DataFrame(pairs).to_csv(
    Q / "Paired_differences.csv", index=False, float_format="%.10f"
)
(T / "curve.json").write_text(json.dumps(curves))
