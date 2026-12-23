"""Change only the final boosting seed, holding the lists and evaluation rows fixed."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import xgboost
from sklearn.metrics import roc_auc_score
from fit import CONFIG, SEED, score, train
from timing import get_folds
from panel_stability import read


def run(dev, external, out, repeats=10):
    assert xgboost.__version__ == '3.0.5'
    folds = get_folds(dev)
    panels = pd.read_csv(out / 'Panel_definitions.csv', dtype={'fold': str})
    models = ['original', 'reselected', 'swap_haemodynamics', 'coverage_exception_00', 'six']
    rows = []
    previous = CONFIG['seed']
    try:
        for seed in range(SEED, SEED + repeats):
            CONFIG['seed'] = seed
            print('Refit seed', seed, flush=True)
            for name in models:
                results = [np.full(len(df), np.nan) for df in (dev, external)]
                for j in range(6):
                    idx = int(j == 5)
                    df = (dev, external)[idx]
                    held = folds.eq(j).to_numpy() if not idx else np.ones(len(df), dtype=bool)
                    tr = dev[dev.orig_known.eq(1) & folds.ne(j)]
                    key = str(j + 1) if not idx else 'full'
                    sel = panels.analysis.eq(name) & panels.fold.eq(key)
                    cols = panels.loc[sel, 'predictors'].item().split()
                    est = train(tr[cols].to_numpy(float), tr.orig_label.to_numpy(int))
                    results[idx][held] = score(est, df.loc[held, cols].to_numpy(float))
                for db, df, pred in zip(['MIMIC-IV', 'AmsterdamUMCdb'], (dev, external), results):
                    assert np.isfinite(pred).all()
                    mask = df.orig_c.eq(1) & df.elapsed.gt(0)
                    y = df.loc[mask, 'orig_label'].isin([0, 1]).to_numpy(int)
                    p = pred[mask]
                    rows.append(dict(database=db, seed=seed, analysis=name,
                                     auc=roc_auc_score(y, p), brier=((y - p) ** 2).mean()))
    finally:
        CONFIG['seed'] = previous
    frame = pd.DataFrame(rows)
    reference = pd.read_csv(out / 'Panel_metrics.csv')
    joined = frame[frame.seed.eq(SEED)].merge(reference, on=['analysis', 'database'])
    assert len(joined) == 2 * len(models)
    np.testing.assert_allclose(joined.auc_x, joined.auc_y)
    frame.to_csv(out / 'Refit_seeds.csv', index=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('development', 'external', 'out'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    run(read(args.development), read(args.external), args.out)
