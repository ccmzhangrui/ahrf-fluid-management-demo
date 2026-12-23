from pathlib import Path
import numpy as np, pandas as pd, sys, os
import cluster as assess
import argparse
from sklearn.metrics import roc_curve

parser = argparse.ArgumentParser(
    description="Paired comparisons from private scored tables."
)
parser.add_argument("source", type=Path)
parser.add_argument("out", type=Path)
args = parser.parse_args()
D = args.source
OUT = args.out
OUT.mkdir(parents=True, exist_ok=True)
curves = []
coverage = []
rows = []
dr = []
dca = []
cxs = []
burden = []
for k, db in [("mimic-iv", "MIMIC-IV"), ("amsterdam", "AmsterdamUMCdb")]:
    d = pd.read_csv(
        D / (k + "_scores.csv"),
        dtype={"patient_id": str, "stay_id": str},
        float_precision="round_trip",
    )
    d = d.loc[d.elapsed.gt(0)].copy().reset_index(drop=True)
    assert (d.groupby("stay_id", sort=False).elapsed.diff().dropna() == 2).all()
    assert d.groupby("stay_id").elapsed.min().eq(2).all()
    y = d.orig_y.astype(int).to_numpy()
    c = d.orig_c.to_numpy(bool)
    a = d.elapsed.to_numpy()
    pid = d.patient_id.to_numpy()
    i, ids = pd.factorize(pid, sort=True)
    P = len(ids)
    rand = np.random.default_rng(assess.SEED)
    boot = np.vstack(
        [np.ones(P)]
        + [np.bincount(rand.integers(P, size=P), minlength=P) for b in range(assess.N)]
    )

    def avg(x, m):
        return (boot @ np.bincount(i[m], x[m], minlength=P)) / (
            boot @ np.bincount(i[m], minlength=P)
        )

    probs = {}
    for mod, f in [("12", "archive"), ("6", "six_archive"), ("1", "one_archive")]:
        p = d[f].to_numpy()
        assert np.isfinite(p).all() and p.min() >= 0 and p.max() <= 1
        probs[mod] = p
        if mod != "1":
            probs[mod + "_lag"] = d.groupby("stay_id")[f].shift().to_numpy()
            probs[mod + "_first"] = (
                d.groupby("stay_id")[f].transform("first").to_numpy()
            )
            probs[mod + "_6h"] = (
                d[f].where((a - 2) % 6 == 0).groupby(d.stay_id).ffill().to_numpy()
            )
    for label, mask in [("Complete", c), ("Classifiable", d.orig_known.to_numpy(bool))]:
        fpr, tpr, _ = roc_curve(y[mask], probs["12"][mask])
        curves.extend([db, label, x, y1] for x, y1 in zip(fpr, tpr))
        coverage.append(
            [
                db,
                label,
                mask.sum(),
                y[mask].sum(),
                *assess.ci(assess.auclist(pid, probs["12"], y, mask)),
            ]
        )
    for day, m in [
        ("2-72", c),
        ("2-24", c & (a <= 24)),
        ("4-24", c & (a >= 4) & (a <= 24)),
    ]:
        out = {}
        keys = ["12", "6", "1"] if day != "4-24" else list(probs)
        basics = [
            db,
            day,
            m.sum(),
            len(np.unique(pid[m])),
            y[m].sum(),
            len(np.unique(pid[m & (y == 1)])),
        ]
        for tag in keys:
            p = probs[tag]
            assert np.isfinite(p[m]).all()
            auc = assess.auclist(pid, p, y, m)
            bs = avg((p - y) ** 2, m)
            trigger = p >= 0.1
            rate = avg(trigger.astype(float), m)
            tp = avg(trigger * y, m)
            nb = 100 * (tp - (rate - tp) / 9)
            out[tag] = np.vstack([auc, bs, nb, 100 * rate])
            rows.append(basics + [tag] + sum([assess.ci(v) for v in out[tag]], []))
            if day in ["2-72", "2-24"]:
                dca.append(
                    basics
                    + [
                        tag,
                        sum(trigger[m]),
                        int(np.dot(1 * y[m], trigger[m])),
                        100 * rate[0],
                        100 * tp[0] / rate[0],
                        100 * tp[0] / y[m].mean(),
                        nb[0],
                        100 * (y[m].mean() - (1 - y[m].mean()) / 9),
                    ]
                )
                z1 = np.ones(len(m), bool) if day == "2-72" else a <= 24
                burden.append(
                    [
                        db,
                        day,
                        tag,
                        z1.sum(),
                        trigger[z1].sum(),
                        100 * trigger[z1].mean(),
                        (z1 & trigger & m).sum(),
                        (z1 & trigger & ~m & d.orig_known.to_numpy(bool)).sum(),
                        (z1 & trigger & ~d.orig_known.to_numpy(bool)).sum(),
                    ]
                )
        specs = {
            "12 vs 6": out["12"] - out["6"],
            "12 vs 1": out["12"] - out["1"],
            "6 vs 1": out["6"] - out["1"],
        }
        if day == "4-24":
            for op in ["lag", "first", "6h"]:
                for mod in ["12", "6"]:
                    specs[mod + " current vs " + op] = out[mod] - out[mod + "_" + op]
                specs["12 vs 6 in gain over " + op] = (
                    specs["12 current vs " + op] - specs["6 current vs " + op]
                )
        for tag, q in specs.items():
            dr.append(basics + [tag] + sum([assess.ci(v) for v in q], []))
        if day != "4-24":
            f = probs["12"] >= 0.1
            g = probs["6"] >= 0.1
            for tag, flag in [
                ("both", f & g),
                ("12_only", f & ~g),
                ("6_only", ~f & g),
                ("neither", ~f & ~g),
            ]:
                h = flag & m
                cxs.append(basics + [tag, h.sum(), y[h].sum(), 100 * y[h].mean()])
st = "database hours n patients successes patients_with_success".split()
for name, rr, cols in [("Models", rows, ["model"]), ("Paired", dr, ["contrast"])]:
    keys = (
        st
        + cols
        + [
            mm + tail
            for mm in ["AUROC", "Brier", "NB_10_per100", "review_rate_percentage"]
            for tail in ["", "_lo", "_hi"]
        ]
    )
    pd.DataFrame(rr, columns=keys).to_csv(
        OUT / (name + ".csv"), index=False, float_format="%.9g"
    )
pd.DataFrame(
    dca,
    columns=st
    + "model reviewed selected_success review_pct PPV_pct sensitivity_pct NB_per100 NB_all_per100".split(),
).to_csv(OUT / "Review_10pct.csv", index=False, float_format="%.9g")
pd.DataFrame(
    cxs, columns=st + "decision flagged successes_in_group rate_pct".split()
).to_csv(OUT / "Change_in_review.csv", index=False, float_format="%.9g")
pd.DataFrame(
    burden,
    columns="database hours model all_assessments reviewed review_pct complete_among_reviewed known_partial_among_reviewed unknown_among_reviewed".split(),
).to_csv(OUT / "Workload.csv", index=False, float_format="%.9g")
print("Audit complete")

pd.DataFrame(curves, columns=["database", "sample", "FPR", "TPR"]).to_csv(
    OUT / "ROC.csv", index=False
)
pd.DataFrame(
    coverage, columns=["database", "sample", "n", "events", "AUROC", "lo", "hi"]
).to_csv(OUT / "Sets.csv", index=False)
