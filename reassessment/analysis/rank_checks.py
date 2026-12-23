"""Post hoc ranking analyses for Tables S15a and S15b and Fig. 1J.

Run locally on diagnostics.py private_scores. Only aggregate results are written.
Intervals are conditional on the existing scores, with paired patient resampling.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 48027
REPLICATES = 2000
WINDOWS = [(2, 72), (4, 24), (4, 72)]


def read_scores(path, rules):
    d = pd.read_csv(path, float_precision="round_trip")
    required = ["patient_id", "stay_id", "elapsed", "orig_c", "orig_y", *rules]
    if d[required].isna().any().any() or d.duplicated(["stay_id", "elapsed"]).any():
        raise ValueError("Check keys, outcomes and predictions for missing or duplicate rows.")
    for col in ["orig_c", "orig_y"]:
        if not d[col].isin([0, 1]).all():
            raise ValueError("Use binary outcome flags from diagnostics.py.")
        d[col] = d[col].astype(bool)
    if (d.orig_y & ~d.orig_c).any() or not d[rules].apply(lambda v: v.between(0, 1)).all().all():
        raise ValueError("Check complete outcomes and predicted probabilities.")
    d = d.sort_values(["stay_id", "elapsed"]).reset_index(drop=True)
    stay = d.groupby("stay_id")
    if not (stay.patient_id.nunique().eq(1).all() and stay.elapsed.min().eq(2).all()
            and stay.elapsed.diff().dropna().eq(2).all() and d.elapsed.max() <= 72):
        raise ValueError("Expected consecutive two-hourly scores beginning at hour 2.")
    d["pid"] = pd.factorize(d.patient_id, sort=True)[0]
    return d


def schedule(d, column):
    """Carry scores within stays before restricting to verifiable outcomes."""
    d = d.copy()
    d["current"] = d[column]
    d["initial"] = d.groupby("stay_id").current.transform("first")
    d["previous"] = d.groupby("stay_id").current.shift().fillna(d.current)
    refresh = (d.elapsed - 2) % 6 == 0
    d["six"] = d.current.where(refresh).groupby(d.stay_id).ffill()
    return d.loc[d.orig_c]


def concordance(pos, neg, col):
    a, b = pos[col].to_numpy()[:, None], neg[col].to_numpy()[None, :]
    return (a > b).astype(float) + 0.5 * (a == b)


def intervals(values):
    if not np.isfinite(values).all():
        raise ValueError("Undefined comparison in a bootstrap draw.")
    return np.quantile(values, [0.025, 0.975])


def same_hour(data, weights, site, rule):
    """Sum concordant and available pairs within each elapsed hour.

    Exclude pairs of stays from the same person. Cluster multiplicities are
    multiplied for each pair, with identical weights for all four scores.
    """
    stats = np.zeros((36, len(weights), 5))
    for hour, frame in data.groupby("elapsed"):
        case, control = frame.loc[frame.orig_y], frame.loc[~frame.orig_y]
        if case.empty or control.empty:
            continue
        left, right = case.pid.to_numpy(), control.pid.to_numpy()
        valid = left[:, None] != right[None, :]
        pieces = [valid.astype(float)]
        for col in ["current", "six", "initial", "previous"]:
            pieces.append(valid * concordance(case, control, col))
        stats[int(hour) // 2 - 1] = np.einsum(
            "di,kiu,du->dk", weights[:, left].astype(float), np.stack(pieces),
            weights[:, right].astype(float), optimize=True
        )
    for lo, hi in WINDOWS:
        sums = stats[lo // 2 - 1:hi // 2].sum(axis=0)
        if (sums[:, 0] == 0).any():
            raise ValueError("Insufficient same-hour pairs for this window.")
        auc = sums[:, 1:] / sums[:, :1]
        part = data.loc[data.elapsed.between(lo, hi)]
        for i, comparator in [(2, "Initial"), (1, "Every 6 h"), (3, "Previous 2 h")]:
            delta = auc[:, 0] - auc[:, i]
            yield [site, rule, lo, hi, comparator, len(part), part.patient_id.nunique(),
                   int(part.orig_y.sum()), int(sums[0, 0]), auc[0, 0], auc[0, i],
                   delta[0], *intervals(delta[1:])]


def within_stay(data, site, rule):
    """Weight patients equally after averaging eligible stay-level AUROCs."""
    for lo, hi in WINDOWS[:2]:
        summaries = []
        for _, frame in data.loc[data.elapsed.between(lo, hi)].groupby("stay_id"):
            case, control = frame.loc[frame.orig_y], frame.loc[~frame.orig_y]
            if case.empty or control.empty:
                continue
            scores = [concordance(case, control, k).mean() for k in ("current", "six")]
            summaries.append([frame.pid.iloc[0], len(frame), len(case), *scores])
        if not summaries:
            raise ValueError("No stay with both outcome classes.")
        stays = pd.DataFrame(summaries, columns=["id", "n", "events", "two", "six"])
        x = stays.groupby("id")[["two", "six"]].mean().to_numpy()
        # Reset for the common patient order under each rule in this window.
        rng = np.random.default_rng(SEED)
        boot = x[rng.integers(len(x), size=(REPLICATES, len(x)))].mean(axis=1)
        row = [site, rule, lo, hi, len(x), len(stays), stays.n.sum(), stays.events.sum()]
        for est, draw in [(x[:, 0], boot[:, 0]), (x[:, 1], boot[:, 1]),
                          (x[:, 0] - x[:, 1], boot[:, 0] - boot[:, 1])]:
            row.extend([est.mean(), *intervals(draw)])
        yield row


def run(folder, out):
    between, within = [], []
    for db, site in [("mimic-iv", "MIMIC-IV"), ("amsterdam", "AmsterdamUMCdb")]:
        rules = {"archive": "Archive", "old12": "Screen"}
        if db == "amsterdam":
            rules["regold12"] = "Registration"
        d = read_scores(folder / (db + ".csv"), list(rules))
        count = d.pid.nunique()
        rng = np.random.default_rng(SEED)
        draws = np.vstack([np.ones(count, dtype=np.int32)] + [
            np.bincount(rng.integers(count, size=count), minlength=count).astype(np.int32)
            for _ in range(REPLICATES)
        ])
        for col, rule in rules.items():
            complete = schedule(d, col)
            between.extend(same_hour(complete, draws, site, rule))
            within.extend(within_stay(complete, site, rule))
    out.mkdir(parents=True, exist_ok=True)
    fields = "Database timing start end comparator assessments patients successes pairs AUC_2h AUC_ref dAUC L95 U95"
    pd.DataFrame(between, columns=fields.split()).to_csv(
        out / "same_hour.csv", index=False, float_format="%.7f"
    )
    fields = "database rule start end patients stays n positive auc2 lo2 hi2 auc6 lo6 hi6 diff lo hi"
    pd.DataFrame(within, columns=fields.split()).to_csv(
        out / "within_stay.csv", index=False, float_format="%.7f"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_scores", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.private_scores, args.output)
