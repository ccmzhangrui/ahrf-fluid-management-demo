"""Selection experiments with fixed outer folds and no external labels. XGBoost 3.4.1."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
import xgboost
import historical_selection as hs
from fit import F, SEED
from timing import get_folds

BASE_SCREEN = hs.screen


def allow_change(frame):
    """One diagnostic exception to the coverage rule. Retain the paired change term."""
    kept, reasons = BASE_SCREEN(frame)
    lag = 'lactate_delta24'
    if reasons.get(lag) == 'coverage below 30%':
        assert frame[lag].nunique() > 1
        kept = [k for k in hs.MODEL_CANDIDATES if k in kept or k == lag]
        del reasons[lag]
    return kept, reasons


def read(path):
    if path.suffix == '.pkl':
        raise ValueError('Use locally prepared CSV inputs.')
    return pd.read_csv(path, dtype={'patient_id': str, 'stay_id': str}, float_precision='round_trip')


def run(history, dev, out, jobs, repeats=10):
    assert xgboost.__version__ == '3.4.1'
    out.mkdir(parents=True, exist_ok=True)
    f = get_folds(dev)
    assert dev.patient_id.notna().all() and history.patient_id.notna().all()
    assert history.orig_label.isin([0, 1, 2, 3]).all()
    h = history[~history.patient_id.isin(dev.patient_id)]
    assert len(h) < len(history)
    ids = h.patient_id.unique()
    all_dev = dev[dev.orig_known.eq(1)]
    n = all_dev.patient_id.nunique()
    assert n < len(ids)
    for scenario in jobs:
        total = repeats if scenario in ('matched_history', 'reshuffle') else 1
        for rep in range(total):
            dest = out / f'{scenario}_{rep:02d}.json'
            if dest.exists():
                assert len(json.loads(dest.read_text())) == 6
                continue
            sample = np.random.default_rng(SEED + rep + 1000).permutation(ids)[:n]
            fake_group = dict(zip(sample, np.arange(n) % 5))
            # Assign counts to match the same-size patient folds in the current sample.
            hf = h.patient_id.map(fake_group)
            rows = []
            for j in range(6):
                train = dev[dev.orig_known.eq(1) & f.ne(j)]
                hs.SEED = SEED + (rep + 11 if scenario == 'reshuffle' else 0)
                hs.screen = allow_change if scenario == 'coverage_exception' else BASE_SCREEN
                chosen = train
                if scenario == 'matched_history':
                    chosen = h[hf.notna() & hf.ne(j)]
                    assert chosen.patient_id.nunique() == train.patient_id.nunique()
                elif scenario == 'same_people_history':
                    chosen = history[history.patient_id.isin(train.patient_id)]
                elif scenario == 'same_people_current':
                    chosen = train[train.patient_id.isin(history.patient_id)]
                elif scenario == 'complete_screen':
                    chosen = train[train.orig_c.eq(1)]
                elif scenario not in ('coverage_exception', 'reshuffle', 'reproduce'):
                    raise ValueError(scenario)
                assert not set(chosen.patient_id).intersection(dev.patient_id[f.eq(j)])
                y = chosen.orig_label.to_numpy(int)
                names, wide, rank, vif = hs.rank_teacher(chosen, y)
                assert len(set(names)) == 12
                row = dict(scenario=scenario, replicate=rep, fold=j,
                           rows=len(chosen), patients=chosen.patient_id.nunique(),
                           events=int((y < 2).sum()), event_patients=chosen[y < 2].patient_id.nunique(),
                           coverage=float(chosen.lactate_delta24.notna().mean()),
                           terms=names, shared=len(set(names).intersection(F)),
                           eligible=len(wide), top_vif=float(max(vif.values())),
                           rank={k: i + 1 for i,k in enumerate(rank.loc[wide].sort_values(ascending=False, kind='stable').index)})
                rows.append(row)
                print(scenario, rep, j, row['shared'], row['rows'], flush=True)
            tmp = dest.with_suffix('.tmp')
            tmp.write_text(json.dumps(rows, indent=2))
            tmp.replace(dest)
    hs.SEED = SEED
    hs.screen = BASE_SCREEN


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ['history', 'development', 'out']:
        parser.add_argument(key, type=Path)
    parser.add_argument('--jobs', nargs='+', default=['reproduce','same_people_history','same_people_current','coverage_exception','complete_screen','matched_history','reshuffle'])
    parser.add_argument('--repeats', type=int, default=10)
    args = parser.parse_args()
    run(read(args.history),read(args.development),args.out,args.jobs,args.repeats)
