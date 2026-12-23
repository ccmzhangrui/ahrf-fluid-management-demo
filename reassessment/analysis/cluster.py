"""Compare AUROCs for overlapping outcome sets using the same patient draws."""

import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score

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
