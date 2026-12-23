"""Post hoc fluid balance trajectory phenotypes and paired schedule comparisons."""

from pathlib import Path
import argparse
import json
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from cluster import auclist, ci
from diagnostics import bootstrap, performance
from fit import S


def derive(values):
    limits = np.quantile(values, [0.01, 0.99])
    z = np.clip(values, *limits)
    solutions = []
    for k in (2, 3, 4):
        obj = KMeans(n_clusters=k, random_state=2033, n_init=40).fit(z)
        counts = np.bincount(obj.labels_)
        solutions.append(
            dict(
                k=k, counts=counts.tolist(), silhouette=silhouette_score(z, obj.labels_)
            )
        )
        if k == 2:
            centres = obj.cluster_centers_[
                np.argsort(obj.cluster_centers_.mean(axis=1))
            ]
    eligible = [item for item in solutions if min(item["counts"]) >= 0.10 * len(z)]
    if not eligible or max(eligible, key=lambda item: item["silhouette"])["k"] != 2:
        raise ValueError(
            "The original development solution was not recovered. Check the derivation cohort."
        )
    return limits, centres, solutions


def interval(row, key, replicates):
    row[key], row[key + "_lo"], row[key + "_hi"] = ci(replicates)


def run(source, scores, out):
    out.mkdir(parents=True, exist_ok=True)
    history, performance_rows, contrasts = [], [], []
    for site, db in zip(S, ["MIMIC-IV", "AmsterdamUMCdb"]):
        a = pd.read_csv(
            source / (site + "_history.csv"),
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )
        b = pd.read_csv(
            scores / (site + ".csv"),
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )
        b = b.sort_values(["stay_id", "elapsed"]).reset_index(drop=True)
        keys = ["patient_id", "stay_id"]
        assert a[keys].notna().all().all() and a.stay_id.is_unique
        assert set(a.stay_id) == set(b.stay_id)
        assert b.groupby("stay_id").elapsed.min().eq(2).all()
        assert b.groupby("stay_id").elapsed.diff().dropna().eq(2).all()
        assert b.elapsed.max() <= 72
        assert b.orig_c.isin([0, 1]).all() and b.orig_y.isin([0, 1]).all()
        assert (b.orig_y <= b.orig_c).all()
        x = a[["s0", "s1", "s2", "s3"]].to_numpy(float)
        ok = np.isfinite(x).all(axis=1)
        if site == S[0]:
            limits, centres, solutions = derive(x[ok])
            (out / "centres.json").write_text(
                json.dumps(
                    dict(
                        limits=limits.tolist(),
                        centres=centres.tolist(),
                        solutions=solutions,
                    ),
                    indent=2,
                )
            )

        def classify(mat):
            return 1 + np.argmin(cdist(np.clip(mat, *limits), centres), axis=1)

        a["group"] = 0
        a.loc[ok, "group"] = classify(x[ok])
        a["total_agreement"] = False
        a.loc[ok, "total_agreement"] = (
            1 + np.argmin(abs(x[ok].sum(axis=1)[:, None] - centres.sum(axis=1)), axis=1)
        ) == a.loc[ok, "group"]
        if "e0" in a:
            e = a[["e0", "e1", "e2", "e3"]].to_numpy(float)
            assert np.isfinite(e[ok]).all()
            a["changed"] = False
            a.loc[ok, "changed"] = classify(e[ok]) != a.loc[ok, "group"]
        b = b.merge(a[keys + ["group"]], on=keys, how="left", validate="many_to_one")
        assert b.group.notna().all()
        patient = b.patient_id.to_numpy()
        ids, weights = bootstrap(patient)
        y = b.orig_y.to_numpy(int)
        complete = b.orig_c.to_numpy(bool)
        rules = {"Archive": "archive", "Screen": "old12"}
        if site == S[1]:
            rules["Registration"] = "regold12"
        for code, name in enumerate(["Unclassified", "Near neutral", "More positive"]):
            g = a.group.eq(code)
            if not g.any():
                continue
            h = b.group.eq(code).to_numpy()
            sel = h & complete
            counts = dict(
                database=db,
                group=name,
                stays=int(g.sum()),
                patients=a.patient_id[g].nunique(),
                assessments=int(h.sum()),
                complete=int(sel.sum()),
                successes=int(y[sel].sum()),
                patients_evaluable=b.patient_id[sel].nunique(),
                patients_positive=b.patient_id[sel & (y == 1)].nunique(),
            )
            if code:
                counts.update(
                    dict(
                        median_total=np.median(x[g].sum(axis=1)),
                        agree_total=a.total_agreement[g].sum(),
                    )
                )
                if "changed" in a:
                    counts["changed"] = a.changed[g].sum()
                for j in range(4):
                    counts["median_interval_" + str(j + 1)] = np.median(x[g, j])
                den = np.bincount(ids[sel], minlength=weights.shape[1])
                num = np.bincount(ids[sel], weights=y[sel], minlength=weights.shape[1])
                for key, v, w in [("rate", num, den), ("ever", num > 0, den > 0)]:
                    interval(
                        counts,
                        key,
                        np.r_[v.sum() / w.sum(), (weights @ v) / (weights @ w)],
                    )
            history.append(counts)
        for label, col in rules.items():
            # Carry forward before restricting to complete outcomes.
            q2 = b[col].to_numpy(float)
            assert np.isfinite(q2).all() and ((q2 >= 0) & (q2 <= 1)).all()
            every6 = b[col].where((b.elapsed - 2) % 6 == 0).groupby(b.stay_id).ffill()
            first = b.groupby("stay_id")[col].transform("first")
            schedules = {
                "current": q2,
                "six_hour": every6.to_numpy(),
                "first": first.to_numpy(),
            }
            groups = []
            for code, name in enumerate(["Near neutral", "More positive"], start=1):
                sel = b.group.eq(code).to_numpy() & complete
                row = dict(
                    database=db,
                    group=name,
                    timing=label,
                    **performance(y[sel], q2[sel])
                )
                draws = {k: auclist(patient, p, y, sel) for k, p in schedules.items()}
                for k in ("six_hour", "first"):
                    draws["gain_" + k] = draws["current"] - draws[k]
                for k, v in draws.items():
                    interval(row, k, v)
                groups.append(draws)
                performance_rows.append(row)
            for k in ("current", "gain_six_hour", "gain_first"):
                item = dict(database=db, timing=label, metric=k)
                interval(
                    item,
                    "more_positive_minus_near_neutral",
                    groups[1][k] - groups[0][k],
                )
                contrasts.append(item)
    for name, rows in [
        ("Coverage", history),
        ("Schedules", performance_rows),
        ("Contrasts", contrasts),
    ]:
        pd.DataFrame(rows).to_csv(out / (name + ".csv"), index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("history", "scores", "output"):
        ap.add_argument(name, type=Path)
    args = ap.parse_args()
    run(args.history, args.scores, args.output)
