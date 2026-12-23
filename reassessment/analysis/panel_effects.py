"""Compare reselected lists on the same outcomes, using XGBoost 3.0.5."""
import argparse
from pathlib import Path
from math import comb
from itertools import combinations
import json
import numpy as np
import pandas as pd
import xgboost
from sklearn.metrics import roc_auc_score
from fit import F, ONE, SIX, train, score
from historical_selection import MODEL_CANDIDATES
from timing import get_folds
from diagnostics import performance
from cluster import auclist, ci
from panel_stability import read

GROUPS = {
    'haemodynamics': ['map_recent', 'map_min6', 'stable', 'n_pressors'],
    'kidney': ['aki_stage_pre', 'creatinine', 'creatinine_delta24'],
    'lactate_change': ['lactate_delta24'],
    'balance_24h': ['net_pre24'],
    'remove_alternatives': [],
}


def schedules(spec, extra):
    names = spec['terms']
    assert len(names) == 12
    assert set(F).intersection(names) in (set([F[0], F[6], F[11]]),set([F[0], F[6], F[8], F[11]]))
    yield 'original', F
    yield 'six', SIX
    yield 'balance', ONE
    yield 'reselected', names
    yield 'original_minus_lactate_change', [k for k in F if k != 'lactate_delta24']
    yield 'original_minus_haemodynamics', [k for k in F if k not in GROUPS['haemodynamics']]
    yield 'original_minus_kidney', [k for k in F if k not in GROUPS['kidney']]
    order = lambda z: [k for k in MODEL_CANDIDATES if k in z]
    for mask in range(32):
        wanted = set(names if mask < 16 else set(names) & set(F))
        for b, g in enumerate(GROUPS.values()):
            if (1 << b) & mask:
                wanted.update(g)
        yield f'factor_{mask}', order(wanted)
    for k, g in GROUPS.items():
        if not g:
            continue
        required = set(g) | (set(names) & set(F))
        other = sorted(set(names)-required, key=lambda i: spec['rank'][i])
        final = order(required | set(other[:12-len(required)]))
        assert len(final)==12
        yield 'swap_'+k,final
    for key,store in extra.items():
        yield key,store[spec['fold']]['terms']


def run(dev,external,folder,out):
    assert xgboost.__version__ == '3.0.5'
    out.mkdir(parents=True,exist_ok=True)
    base=json.loads((folder/'reproduce_00.json').read_text())
    alternatives={p.stem:json.loads(p.read_text()) for p in sorted(folder.glob('*.json')) if p.stem!='reproduce_00'}
    assert len(base)==6 and all(len(v)==6 for v in alternatives.values())
    fold=get_folds(dev)
    databases=['MIMIC-IV','AmsterdamUMCdb']
    frames=[dev,external]
    for frame in frames:
        frame['outcome']=frame.orig_label.isin([0,1]) & frame.orig_known.eq(1)
        assert (frame.outcome<=frame.orig_c).all()
    scores={s:{} for s in databases}
    counts=[]
    for j,r in enumerate(base):
        assert j==r['fold']
        db=databases[int(j==5)]
        tr=dev.loc[dev.orig_known.eq(1) & fold.ne(j)]
        eval_frame=external if j==5 else dev
        held=np.ones(len(external),dtype=bool) if j==5 else fold.eq(j).to_numpy()
        if j<5:
            assert not set(tr.patient_id).intersection(dev.patient_id[held])
        cache={}
        for name,features in schedules(r,alternatives):
            cols=tuple(features)
            if cols not in cache:
                tree=train(tr[features].to_numpy(float),tr.orig_label.to_numpy(int))
                cache[cols]=score(tree,eval_frame.loc[held,features].to_numpy(float))
            if name not in scores[db]:
                scores[db][name]=np.full(len(eval_frame),np.nan)
            scores[db][name][held]=cache[cols]
            counts.append(dict(analysis=name,fold=j+1 if j<5 else 'full',size=len(cols),predictors=' '.join(cols)))
        print('Fold',j,'unique fits',len(cache),flush=True)
    rows=[];blocks=[];within=[]
    for db,df in zip(databases,frames):
        pred=scores[db]
        assert np.array_equal(pred['original'],pred['factor_31'])
        assert np.array_equal(pred['reselected'],pred['factor_0'])
        complete=(df.orig_c.eq(1)&df.elapsed.gt(0)).to_numpy()
        y=df.outcome.to_numpy(int)
        pid=df.patient_id.to_numpy()
        baseline=auclist(pid,pred['original'],y,complete)
        full=auclist(pid,pred['reselected'],y,complete)
        aucs={}
        for name,p in pred.items():
            assert np.isfinite(p).all()
            r=performance(y[complete],p[complete])
            if name.startswith('factor_'):
                mask=int(name[7:])
                aucs[mask]=(r['auc'],r['brier'])
            data=dict(database=db,analysis=name,**r)
            if not name.startswith(('factor_','matched_history_','reshuffle_')):
                arr=auclist(pid,p,y,complete)
                for k,q in [('auc',arr),('vs_original',arr-baseline),('vs_reselected',arr-full)]:
                    data[k],data[k+'_lo'],data[k+'_hi']=ci(q)
            data['auc_classifiable']=roc_auc_score(y[df.orig_known.eq(1)&df.elapsed.gt(0)],p[df.orig_known.eq(1)&df.elapsed.gt(0)])
            rows.append(data)
        for k in range(5) if db=='MIMIC-IV' else [5]:
            idx=complete&(fold.eq(k).to_numpy() if k<5 else True)
            within.append(dict(database=db,fold=k+1 if k<5 else 'full',assessments=idx.sum(),events=y[idx].sum(),**{name:roc_auc_score(y[idx],pred[name][idx]) for name in ('original','reselected','six','balance')}))
        total=np.zeros(2)
        for j,block in enumerate(GROUPS):
            v=np.zeros(2)
            for m in range(32):
                if not m & (1<<j):
                    v+=(np.array(aucs[m|(1<<j)])-aucs[m])/(5*comb(4,m.bit_count()))
            blocks.append(dict(database=db,block=block,mean_change_auc=v[0],mean_change_brier=v[1]))
            total+=v
        np.testing.assert_allclose(total,np.array(aucs[31])-aucs[0])
    fr=pd.DataFrame(rows)
    fr.to_csv(out/'Panel_metrics.csv',index=False)
    pd.DataFrame(blocks).to_csv(out/'Order_averaged_differences.csv',index=False)
    pd.DataFrame(within).to_csv(out/'Performance_by_fold.csv',index=False)
    pd.DataFrame(counts).to_csv(out/'Panel_definitions.csv',index=False)
    print(fr[fr.analysis.isin(['original','reselected','six'])][['database','analysis','auc','brier']].to_string(index=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ['development','external','choices','out']:
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    run(read(args.development),read(args.external),args.choices,args.out)
