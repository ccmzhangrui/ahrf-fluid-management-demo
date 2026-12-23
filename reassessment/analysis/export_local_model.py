"""Export the original four-class study model for offline use by authorised users.

Use a path in access-controlled storage outside this repository. Never commit the
export or a page containing weights. The export requires XGBoost 3.0.5.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import numpy as np
import xgboost as xgb


def export(source, destination):
    if xgb.__version__ != '3.0.5':
        raise ValueError('Load the study model in the XGBoost 3.0.5 environment.')
    if Path(__file__).resolve().parents[2] in destination.resolve().parents:
        raise ValueError('Write the export outside the repository.')
    model = xgb.Booster()
    model.load_model(source)
    info = json.loads(model.save_raw(raw_format='json'))['learner']
    hp = info['learner_model_param']
    assert int(hp['num_feature']) == 12 and int(hp['num_class']) == 4
    assert float(hp['base_score']) == .5
    assert info['objective']['name'] == 'multi:softprob'
    ensemble = info['gradient_booster']['model']
    assert ensemble['tree_info'] == list(range(4)) * 130
    compact = []
    for tree in ensemble['trees']:
        assert not any(tree['split_type'])
        nodes=[]
        for left,right,index,where,cut in zip(*[tree[k] for k in (
                'left_children','right_children','split_indices','default_left','split_conditions')]):
            c=float(np.float32(cut))
            nodes.append([index,c,left,right,left if where else right] if left >= 0 else [c])
        compact.append(nodes)
    payload=json.dumps(compact,separators=(',',':'),allow_nan=False).encode('ascii')
    data=destination.resolve()
    os.umask(0o077)
    with data.open('xb') as fh:
        fh.write(payload)
    print('Local model checksum',hashlib.sha256(payload).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model',type=Path)
    parser.add_argument('export',type=Path)
    args=parser.parse_args()
    export(args.model,args.export)
