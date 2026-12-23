"""Fit the fixed feature sets on prepared assessment tables. Keep outputs private."""

from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.model_selection import GroupKFold

SEED = 20261122
S = ("mimic-iv", "amsterdam")
F = [
    "icu_to_operational_t0_hours",
    "map_recent",
    "map_min6",
    "aki_stage_pre",
    "creatinine",
    "creatinine_delta24",
    "lactate",
    "lactate_delta24",
    "net_pre24",
    "stable",
    "n_pressors",
    "ts_net_b6",
]
SIX = ["net_pre24", "ts_net_b6", "map_recent", "n_pressors", "creatinine", "lactate"]
ONE = ["net_pre24"]
CONFIG = dict(
    max_depth=3,
    eta=0.045,
    min_child_weight=12,
    subsample=0.8,
    colsample_bytree=0.9,
    reg_lambda=7,
    tree_method="hist",
    nthread=2,
    seed=SEED,
    objective="multi:softprob",
    num_class=4,
)


def train(x, y):
    return xgb.train(CONFIG, xgb.DMatrix(x, label=y, nthread=2), num_boost_round=130)


def score(model, x):
    return model.predict(xgb.DMatrix(x, nthread=2))[:, :2].sum(axis=1).astype(float)


def estimate(dev, external, model_dir=None):
    train_mask = dev.orig_known.to_numpy(bool)
    y = dev.orig_label.to_numpy()
    ids = dev.patient_id
    folds = GroupKFold(5, shuffle=True, random_state=SEED)
    fold_by_id = {}
    for fold, (_, test) in enumerate(
        folds.split(dev[train_mask], y[train_mask], ids[train_mask])
    ):
        fold_by_id.update({v: fold for v in ids[train_mask].iloc[test]})
    allocation = ids.map(fold_by_id)
    for name, fields in [("archive", F), ("six_archive", SIX), ("one_archive", ONE)]:
        for fold in range(6):
            # Patients with no classifiable outcomes never contribute to training.
            used = train_mask & (allocation.ne(fold) if fold < 5 else True)
            held = allocation.eq(fold) if fold < 5 else allocation.isna()
            model = train(dev.loc[used, fields].to_numpy(float), y[used].astype(int))
            if held.any():
                dev.loc[held, name] = score(
                    model, dev.loc[held, fields].to_numpy(float)
                )
            if fold == 5:
                external[name] = score(model, external[fields].to_numpy(float))
                if model_dir is not None:
                    model.save_model(model_dir / (name + ".ubj"))
    return dev, external


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_directory", type=Path)
    root = parser.parse_args().private_directory
    tables = []
    for site in S:
        source = pd.read_csv(
            root / (site + ".csv"),
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )
        assert source.patient_id.notna().all()
        assert not source.duplicated(["stay_id", "elapsed"]).any()
        assert source.orig_known.isin([0, 1]).all()
        assert source.orig_c.isin([0, 1]).all()
        assert (
            source.loc[source.orig_known.eq(1), "orig_label"].isin([0, 1, 2, 3]).all()
        )
        source["orig_y"] = source.orig_known.eq(1) & source.orig_label.isin([0, 1])
        assert not (source.orig_y & source.orig_c.eq(0)).any()
        tables.append(source)
    for site, scored in zip(S, estimate(*tables, model_dir=root)):
        scored[
            [
                "patient_id",
                "stay_id",
                "elapsed",
                "orig_known",
                "orig_c",
                "orig_y",
                "archive",
                "six_archive",
                "one_archive",
            ]
        ].to_csv(root / (site + "_scores.csv"), index=False)
