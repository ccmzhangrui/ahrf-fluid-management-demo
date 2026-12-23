"""Reproduce Fig. S11 on complete outcomes using the archived 12-predictor score."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def decision_curve(frame, database):
    """Net benefit per 100 assessments. Each flag represents hypothetical review."""
    data = frame.loc[frame.elapsed.between(2, 72) & frame.orig_c.eq(1)]
    if data.empty or data.duplicated(["stay_id", "elapsed"]).any():
        raise ValueError("Expected one record per stay and assessment time")
    if not data.orig_y.isin([0, 1]).all() or not data.archive.between(0, 1).all():
        raise ValueError("Expected recorded outcomes and probabilities in [0, 1]")
    n = len(data)
    y = data.orig_y.to_numpy(bool)
    score = data.archive.to_numpy(float)
    for step in range(301):
        pt = step / 1000
        odds = pt / (1 - pt)
        flag = score >= pt
        tp = np.sum(flag & y)
        fp = np.sum(flag & ~y)
        yield dict(
            database=database, threshold_pct=step / 10, assessments=n,
            successes=y.sum(), flagged=flag.sum(), tp=tp, fp=fp,
            model=100 * (tp - fp * odds) / n,
            review_all=100 * (y.sum() - (~y).sum() * odds) / n,
            review_none=0.0,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = []
    for stem, name in [("mimic-iv", "MIMIC-IV"), ("amsterdam", "AmsterdamUMCdb")]:
        df = pd.read_csv(args.source / (stem + "_scores.csv"),
                         dtype={"stay_id": str}, float_precision="round_trip")
        rows.extend(decision_curve(df, name))
    pd.DataFrame(rows).to_csv(args.output, index=False)
