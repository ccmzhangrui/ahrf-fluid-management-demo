"""Repeat supervised screening with each validation patient's entire history removed."""

from pathlib import Path
import argparse
import json
import pandas as pd
import xgboost as xgb
from historical_selection import rank_teacher, MODEL_CANDIDATES
from fit import F
from timing import get_folds


def choose(history, dev, out):
    assert xgb.__version__ == "3.4.1"
    assert history.orig_label.isin(range(4)).all()
    assert dev.patient_id.notna().all() and history.patient_id.notna().all()
    assert dev.loc[dev.orig_known.eq(1), "orig_label"].isin(range(4)).all()
    assert all(set(MODEL_CANDIDATES) <= set(d) for d in [history, dev])
    out.mkdir(exist_ok=True, parents=True)
    fold = get_folds(dev)
    assert history.patient_id.isin(dev.patient_id).any()
    assert fold.notna().all()
    assert fold.groupby(dev.patient_id).nunique().eq(1).all()
    records = []
    for rule in ("exclude_fold", "historical_only", "current_nested"):
        for j in (
            range(5)
            if rule == "exclude_fold"
            else [-1] if rule == "historical_only" else range(6)
        ):
            test = dev[fold.eq(j)] if j >= 0 and j < 5 else dev.iloc[:0]
            removed = dev.patient_id if rule == "historical_only" else test.patient_id
            if rule == "current_nested":
                chosen = dev[dev.orig_known.eq(1) & fold.ne(j)]
            else:
                chosen = history[~history.patient_id.isin(removed)]
            overlap_after = len(set(chosen.patient_id).intersection(removed))
            assert overlap_after == 0
            assert not set(chosen.patient_id).intersection(test.patient_id)
            s, wide, ranks, checks = rank_teacher(
                chosen, chosen.orig_label.to_numpy(int)
            )
            assert len(s) == len(set(s)) == 12
            line = dict(
                strategy=rule,
                fold=j,
                n_screen=len(chosen),
                people_screen=chosen.patient_id.nunique(),
                validation_patients=test.patient_id.nunique(),
                earlier_overlap=test.loc[
                    test.patient_id.isin(history.patient_id), "patient_id"
                ].nunique(),
                overlap_after=overlap_after,
                n_wide=len(wide),
                shared=len(set(s) & set(F)),
                added=sorted(set(s) - set(F)),
                dropped=sorted(set(F) - set(s)),
                selected=s,
                max_vif=max(checks.values()),
                vif=checks,
                mean_absolute_shap={name: float(ranks[name]) for name in wide},
            )
            records.append(line)
            print(
                rule,
                j,
                len(chosen),
                line["shared"],
                line["added"],
                line["dropped"],
                flush=True,
            )
            (out / "selection.json").write_text(
                json.dumps(records, indent=2, default=int)
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("history", "development", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()

    def read(path):
        return pd.read_csv(
            path,
            dtype={"patient_id": str, "stay_id": str},
            float_precision="round_trip",
        )

    choose(read(args.history), read(args.development), args.output)
