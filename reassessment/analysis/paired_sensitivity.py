"""Post hoc audit for the original 12-variable fit, run locally on approved data.
Recreate the fixed model and compare update schedules across timestamp rules.
No patient data, keys, or fitted weights are exported.
"""

from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from fit import S, F, SEED, score, train
from timing import get_folds
from diagnostics import performance


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "prepared", type=Path, help="directory of authorised *_timing.csv files"
    )
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    root = args.out
    root.mkdir(parents=True, exist_ok=True)
    md, ad = [
        pd.read_csv(
            args.prepared / (db + "_timing.csv"),
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )
        for db in S
    ]
    for t in (md, ad):
        assert t.patient_id.notna().all() and t.stay_id.notna().all()
        assert not t.duplicated(["stay_id", "elapsed"]).any()
        assert t.groupby("stay_id").patient_id.nunique().eq(1).all()
        assert (
            t.groupby("stay_id").elapsed.min().eq(0).all()
            and t.groupby("stay_id").elapsed.diff().dropna().eq(2).all()
        )
        assert t.loc[t.orig_known.eq(1), "orig_label"].isin(range(4)).all()
        assert t.orig_c.isin([0, 1]).all()
        assert t.loc[t.orig_c.eq(1), "orig_known"].eq(1).all()
        t["orig_c"] = t.orig_c.astype(bool)
    fold = get_folds(md)
    for j in range(6):
        tr = md.loc[md.orig_known.eq(1) & fold.ne(j)]
        b = md if j < 5 else ad
        ev = md.loc[fold.eq(j)] if j < 5 else ad
        if j < 5:
            assert not set(ev.patient_id) & set(tr.patient_id)
        model = train(tr[F].to_numpy(float), tr.orig_label.to_numpy(int))
        if j == 5:
            # The original release used the full fit for MIMIC-IV patients
            # with no training labels. They never supply an evaluation endpoint.
            unlabelled = ~md.patient_id.isin(tr.patient_id)
            if unlabelled.any():
                md.loc[unlabelled, "Archive"] = score(
                    model, md.loc[unlabelled, F].to_numpy(float)
                )
        b.loc[ev.index, "Archive"] = score(model, ev[F].to_numpy(float))
        m = ev[["screen_" + k for k in F]].copy()
        b.loc[ev.index, "Screen"] = score(model, m.to_numpy(float))
        if j == 5:
            for k in ("lactate", "lactate_delta24"):
                m["screen_" + k] = ev["registered_" + k]
            b.loc[ev.index, "Registration"] = score(model, m.to_numpy(float))
    stats = []
    checks = []
    eff = {}
    diffs = []
    for site, b in zip(["MIMIC-IV", "AmsterdamUMCdb"], [md, ad]):
        z = (
            b[b.elapsed.gt(0)]
            .sort_values(["stay_id", "elapsed"])
            .reset_index(drop=True)
        )
        ids, pids = pd.factorize(z.patient_id, sort=True)
        P = len(pids)
        rng = np.random.default_rng(SEED)
        draws = np.vstack(
            [np.ones(P, dtype=np.int32)]
            + [
                np.bincount(rng.integers(0, P, size=P), minlength=P)
                for _ in range(2000)
            ]
        )
        y = z.orig_label.isin([0, 1]).to_numpy(int)
        c = z.orig_c.to_numpy(bool)

        def curve(p, keep):
            # joint bootstrap for every comparison, accumulate by distinct scores
            uniq, ix = np.unique(p[keep], return_inverse=True)
            tar = y[keep]
            groups = ids[keep]

            def auc(w):
                v = w[groups]
                pos = np.bincount(ix, weights=v * tar, minlength=len(uniq))
                neg = np.bincount(ix, weights=v * (1 - tar), minlength=len(uniq))
                den = pos.sum() * neg.sum()
                return (
                    np.dot(pos, np.cumsum(neg) - neg / 2) / den if den > 0 else np.nan
                )

            m = np.array([auc(w) for w in draws])
            assert abs(m[0] - roc_auc_score(tar, p[keep])) < 1e-10
            return m

        def avail(key):
            return z[key].notna()

        rule = {"Archive": "lactate", "Screen": "screen_lactate"}
        if site == "AmsterdamUMCdb":
            rule["Registration"] = "registered_lactate"

        def first(v):
            return v.groupby(z.stay_id).transform("first")

        def carried(v):
            return v.where((z.elapsed - 2) % 6 == 0).groupby(z.stay_id).ffill()

        common = np.logical_and.reduce(
            [
                avail(col) & first(avail(col)) & carried(avail(col))
                for col in rule.values()
            ]
        )
        for nm, col in rule.items():
            cur = z[nm]
            within = avail(col) & first(avail(col))
            measure = performance(y[c], cur[c])
            print(
                site,
                nm,
                {n: round(measure[n], 5) for n in ["auc", "pred", "brier", "slope"]},
                flush=True,
            )
            checks.append(dict(database=site, clock=nm, **measure))
            for low, high in [(2, 72), (4, 24), (4, 72)]:
                for subgroup, h in [
                    ("Complete", True),
                    ("Both_available", within),
                    ("All_three_scores_all_clocks", common),
                ]:
                    if low == 2 and subgroup != "Complete":
                        continue
                    include = (z.elapsed.between(low, high) & z.orig_c & h).to_numpy()
                    methods = {"current": cur, "hour2": first(cur)}
                    if subgroup != "Both_available":
                        methods["six_hourly"] = carried(cur)
                    res = {k: curve(v.to_numpy(), include) for k, v in methods.items()}
                    for k in ["hour2", "six_hourly"]:
                        if k not in res:
                            continue
                        gain = res["current"] - res[k]
                        valid = np.isfinite(gain).sum() - 1
                        lo, hi = np.nanquantile(gain[1:], [0.025, 0.975])
                        if subgroup != "Both_available":
                            delta_id = (site, low, high, subgroup, k)
                            eff[delta_id, nm] = gain
                            for other in ["Archive", "Screen"]:
                                if nm == other or (delta_id, other) not in eff:
                                    continue
                                diff = gain - eff[delta_id, other]
                                l1, h1 = np.nanquantile(diff[1:], [0.025, 0.975])
                                diffs.append(
                                    [
                                        site,
                                        nm,
                                        other,
                                        low,
                                        high,
                                        subgroup,
                                        k,
                                        int(include.sum()),
                                        diff[0],
                                        l1,
                                        h1,
                                    ]
                                )
                        stats.append(
                            dict(
                                database=site,
                                clock=nm,
                                hours=f"{low}-{high}",
                                restriction=subgroup,
                                reference=k,
                                n=include.sum(),
                                patients=len(set(ids[include])),
                                successes=y[include].sum(),
                                patients_success=len(set(ids[include & (y == 1)])),
                                current=res["current"][0],
                                comparison=res[k][0],
                                delta=gain[0],
                                lo=lo,
                                hi=hi,
                                valid=valid,
                            )
                        )
                        if low == 4 and high == 24 and k == "hour2":
                            print(
                                nm,
                                subgroup,
                                include.sum(),
                                len(set(ids[include])),
                                y[include].sum(),
                                np.round(
                                    [res["current"][0], res[k][0], gain[0], lo, hi], 4
                                ),
                                valid,
                                flush=True,
                            )
    pd.DataFrame(stats).to_csv(root / "paired.csv", float_format="%.8f", index=False)
    pd.DataFrame(checks).to_csv(root / "checks.csv", float_format="%.8f", index=False)

    pd.DataFrame(
        diffs,
        columns=[
            "database",
            "clock",
            "minus",
            "start",
            "end",
            "restriction",
            "comparator",
            "n",
            "delta_gain",
            "lo",
            "hi",
        ],
    ).to_csv(root / "clock_contrasts.csv", float_format="%.8f", index=False)


if __name__ == "__main__":
    main()
