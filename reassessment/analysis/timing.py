"""Timing sensitivity for prepared assessment tables. Never publish individual predictions."""

from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import xgboost as xgb
from fallback import apply_fallback
from fit import F, SIX, CONFIG, SEED, S, score, train
from cluster import auclist, ci, N
from sklearn.model_selection import GroupKFold


def fit_variant(features, y, mask):
    """The paired rows have the same outcome. Their combined training weight is one."""
    raw = features.to_numpy(float)
    if not mask:
        return train(raw, y)
    absent = features.copy()
    absent.loc[:, [c for c in absent if c in ["lactate", "lactate_delta24"]]] = np.nan
    samples = xgb.DMatrix(
        np.vstack([raw, absent.to_numpy(float)]),
        label=np.tile(y, 2),
        weight=np.full(2 * len(y), 0.5),
        nthread=2,
    )
    return xgb.train(CONFIG, samples, num_boost_round=130)


def get_folds(m):
    known = m.orig_known.eq(1)
    ids = m.patient_id
    split = GroupKFold(5, shuffle=True, random_state=SEED)
    allocation = {}
    for k, (_, te) in enumerate(split.split(m[known], m.orig_label[known], ids[known])):
        allocation.update({j: k for j in ids[known].iloc[te]})
    others = sorted(set(ids) - set(allocation))
    allocation.update({j: i % 5 for i, j in enumerate(others)})
    return ids.map(allocation)


def extract(table, columns, prefix):
    return table[[prefix + c for c in columns]].set_axis(columns, axis=1)


def refit(m, a, folder=None):
    folds = get_folds(m)
    for key in ["old", "clock", "complete", "mask", "exact", "exactmask"]:
        train_set = (
            m.orig_known.eq(1)
            if key in ("old", "clock")
            else m.exact_complete.eq(1) if key.startswith("exact") else m.orig_c.eq(1)
        )
        target = m.exact_label if key.startswith("exact") else m.orig_label
        assert target[train_set].isin([0, 1, 2, 3]).all()
        for cols in (F, SIX):
            name = key + str(len(cols))
            x = extract(m, cols, "" if key == "old" else "screen_")
            for j in range(6):
                used = train_set & (folds.ne(j) if j < 5 else True)
                model = fit_variant(
                    x.loc[used],
                    target[used].to_numpy(int),
                    key in ("mask", "exactmask"),
                )
                if j < 5:
                    held = folds.eq(j)
                    assert not set(m.patient_id[used]) & set(m.patient_id[held])
                    m.loc[held, name] = score(
                        model, extract(m.loc[held], cols, "screen_").to_numpy(float)
                    )
                else:
                    if folder is not None:
                        model.save_model(folder / (name + ".ubj"))
                    xx = extract(a, cols, "screen_")
                    a[name] = score(model, xx.to_numpy(float))
                    for col in ("lactate", "lactate_delta24"):
                        if col in cols:
                            xx[col] = a["registered_" + col]
                    a["reg" + name] = score(model, xx.to_numpy(float))
    return apply_fallback(m, False), apply_fallback(a, True)


def audit(d):
    """Compare paired forecasts on all complete first-day assessment windows with prior scores."""
    q = d.loc[d.elapsed.gt(0)].reset_index(drop=True)
    assert q.groupby("stay_id").elapsed.min().eq(2).all()
    assert q.groupby("stay_id").elapsed.diff().dropna().eq(2).all()
    pid = q.patient_id.to_numpy()
    i, ids = pd.factorize(pid, sort=True)
    rng = np.random.default_rng(SEED)
    p = len(ids)
    weights = np.vstack(
        [np.ones(p)]
        + [np.bincount(rng.integers(p, size=p), minlength=p) for _ in range(N)]
    )
    paired = []
    for group in ["orig", "exact"]:
        sub = q.elapsed.between(4, 24) & q[
            "orig_c" if group == "orig" else "exact_complete"
        ].eq(1)
        y = q[group + "_label"].isin([0, 1]).to_numpy(int)
        mask = sub.to_numpy()

        def mean(v):
            return (weights @ np.bincount(i[mask], v[mask], minlength=p)) / (
                weights @ np.bincount(i[mask], minlength=p)
            )

        previous = {}
        for mode in [
            "old",
            "clock",
            "complete",
            "mask",
            "exact",
            "exactmask",
            "fallback",
        ]:
            for size in ["12", "6"]:
                k = mode + size
                effects = []
                for version in [k, "reg" + k]:
                    if version not in q:
                        continue
                    s = q[version]
                    ref = s.groupby(q.stay_id).transform("first")
                    gain = auclist(pid, s.to_numpy(), y, mask) - auclist(
                        pid, ref.to_numpy(), y, mask
                    )
                    effects.append(gain)
                output = dict(
                    sample=group, model=k, n=int(mask.sum()), gain_screen=ci(effects[0])
                )
                if len(effects) == 2:
                    score1 = q[k].to_numpy()
                    score2 = q["reg" + k].to_numpy()
                    gap = np.abs(score1 - score2)
                    switch = (score1 >= 0.10) != (score2 >= 0.10)
                    output.update(
                        gain_registration=ci(effects[1]),
                        sensitivity=ci(effects[1] - effects[0]),
                        abs_pp=ci(100 * mean(gap)),
                        switches=int(switch[mask].sum()),
                        switch_pct=ci(100 * mean(switch.astype(int))),
                    )
                    if mode == "old":
                        previous[size] = switch
                    output.update(
                        switch_diff_pp=ci(
                            100 * mean(switch.astype(int) - previous[size].astype(int))
                        )
                    )
                paired.append(output)
    return paired


if __name__ == "__main__":
    import json

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("private_directory", type=Path)
    root = cli.parse_args().private_directory
    data = [
        pd.read_csv(
            root / (site + "_timing.csv"),
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )
        for site in S
    ]
    for site, d in zip(S, refit(*data, folder=root)):
        (root / (site + "_timing_summary.json")).write_text(
            json.dumps(audit(d), indent=2)
        )
