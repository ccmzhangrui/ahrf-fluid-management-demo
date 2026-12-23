"""Reproduce historical selection only. Run separately using XGBoost 3.4.1."""

from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.model_selection import GroupKFold
from fit import SEED, train

TIME = "icu_to_operational_t0_hours"
PAIRS = [
    ("creatinine", "creatinine_delta24"),
    ("lactate", "lactate_delta24"),
    ("ne", "ne_delta6"),
]
MODEL_CANDIDATES = [
    "icu_to_operational_t0_hours",
    "t0_to_tp_hours",
    "age",
    "male",
    "map_recent",
    "map_min6",
    "map_delta6",
    "ne",
    "ne_delta6",
    "aki_stage_pre",
    "sofa24",
    "rrt_recorded_prior",
    "diuretic_recorded_24",
    "hr_recent",
    "sbp_recent",
    "dbp_recent",
    "spo2_recent",
    "rr_recent",
    "temp_recent",
    "glucose_recent",
    "aki_stage_delta6",
    "potassium",
    "ph",
    "base_excess",
    "sodium",
    "pao2",
    "paco2",
    "chloride",
    "hematocrit",
    "bicarbonate",
    "pf_ratio",
    "creatinine",
    "creatinine_delta24",
    "bun",
    "magnesium",
    "hemoglobin",
    "calcium",
    "platelets",
    "wbc",
    "lactate",
    "lactate_delta24",
    "aptt",
    "inr",
    "ast",
    "bilirubin",
    "alt",
    "albumin",
    "lymphocytes_pct",
    "neutrophils_pct",
    "lymphocytes_abs",
    "neutrophils_abs",
    "troponin_t",
    "nt_probnp",
    "peep_set",
    "pplat",
    "vt_expired",
    "fio2",
    "net_pre24",
    "input_pre24",
    "urine_pre24",
    "rrt_fluid_pre24",
    "net_pre48",
    "input_pre48",
    "urine_pre48",
    "rrt_fluid_pre48",
    "elapsed",
    "stable",
    "n_pressors",
    "ts_map_b1",
    "ts_hr_b1",
    "ts_net_b1",
    "ts_urine_b1",
    "ts_cr_b1",
    "ts_lac_b1",
    "ts_map_b2",
    "ts_hr_b2",
    "ts_net_b2",
    "ts_urine_b2",
    "ts_cr_b2",
    "ts_lac_b2",
    "ts_map_b3",
    "ts_hr_b3",
    "ts_net_b3",
    "ts_urine_b3",
    "ts_cr_b3",
    "ts_lac_b3",
    "ts_map_b4",
    "ts_hr_b4",
    "ts_net_b4",
    "ts_urine_b4",
    "ts_cr_b4",
    "ts_lac_b4",
    "ts_map_b5",
    "ts_hr_b5",
    "ts_net_b5",
    "ts_urine_b5",
    "ts_cr_b5",
    "ts_lac_b5",
    "ts_map_b6",
    "ts_hr_b6",
    "ts_net_b6",
    "ts_urine_b6",
    "ts_cr_b6",
    "ts_lac_b6",
]


def dmatrix(frame, names):
    return xgb.DMatrix(frame[names].to_numpy(dtype=float), nthread=2)


def shap_stats(booster, dm, values, classes):
    shap = booster.predict(dm, pred_contribs=True)
    margin = booster.predict(dm, output_margin=True)
    assert np.max(np.abs(shap.sum(axis=-1) - margin)) < 0.002
    core = shap[..., :-1]
    matrix = np.abs(core).reshape(-1, len(values))
    if classes > 2:
        return matrix.mean(axis=0), core.mean(axis=0).T
    return matrix.mean(axis=0), core.mean(axis=0)[:, None]


def screen(frame):
    x = frame[MODEL_CANDIDATES]
    frac = x.notna().mean()
    var = x.nunique(dropna=True)
    why = {}
    for f in MODEL_CANDIDATES:
        if f == TIME:
            continue
        if frac[f] < 0.30:
            why[f] = "coverage below 30%"
        elif var[f] <= 1:
            why[f] = "constant"
    possible = [f for f in MODEL_CANDIDATES if f not in why]
    # Coverage and variability use the entire training partition. Estimate
    # pairwise ranks on a fixed random sample from that partition for tractability.
    sample = x[possible].sample(n=min(len(x), 5000), random_state=SEED)
    corr = sample.corr(method="spearman", min_periods=max(30, int(len(sample) * 0.15)))
    expected = {
        TIME,
        "elapsed",
        "age",
        "pf_ratio",
        "map_recent",
        "net_pre24",
        "urine_pre24",
        "ne",
        "ne_delta6",
        "creatinine",
        "creatinine_delta24",
        "lactate",
        "lactate_delta24",
    }
    kept = []
    for f in sorted(
        possible, key=lambda k: (k != TIME, k not in expected, -frac[k], k)
    ):
        high = [k for k in kept if abs(corr.at[f, k]) >= 0.90]
        if high:
            main = max(high, key=lambda k: abs(corr.at[f, k]))
            why[f] = f"Spearman redundancy with {main} ({corr.at[f,main]:.3f})"
        else:
            kept.append(f)
    return [f for f in MODEL_CANDIDATES if f in kept], why


def vifs(frame, cols):
    x = frame[cols].to_numpy(dtype=float)
    x = np.where(np.isfinite(x), x, np.nanmedian(x, axis=0))
    x = (x - x.mean(axis=0)) / x.std(axis=0)
    ans = {}
    for i, c in enumerate(cols):
        y = x[:, i]
        fit = x[:, np.arange(len(cols)) != i]
        beta = np.linalg.lstsq(fit, y, rcond=None)[0]
        residual = np.mean((y - fit @ beta) ** 2)
        ans[c] = 1 / max(residual, 1e-12)
    return ans


def rank_teacher(frame, y, classes=4):
    fold = GroupKFold(3, shuffle=True, random_state=SEED + 1)
    soft = np.full((len(frame), classes) if classes > 2 else len(frame), np.nan)
    ranking = pd.Series(0.0, index=MODEL_CANDIDATES)
    for i, (tr, te) in enumerate(fold.split(frame, y, frame.patient_id)):
        assert not set(frame.iloc[tr].patient_id) & set(frame.iloc[te].patient_id)
        keep, _ = screen(frame.iloc[tr])
        teacher = train(frame.iloc[tr][keep].to_numpy(dtype=float), y[tr])
        soft[te] = teacher.predict(dmatrix(frame.iloc[te], keep))
        sample = np.random.default_rng(SEED + 117 + i).choice(
            te, size=min(512, len(te)), replace=False
        )
        stat, _ = shap_stats(teacher, dmatrix(frame.iloc[sample], keep), keep, classes)
        ranking.loc[keep] += stat * len(te) / len(frame)
    assert np.isfinite(soft).all()
    keep, why = screen(frame)
    order = (
        ranking.loc[keep].sort_values(ascending=False, kind="stable").index.to_list()
    )
    blocked = {}
    while True:
        accepted = set(keep) - set(blocked)
        selected = {TIME}
        for m in order:
            if m in blocked:
                continue
            group = next((accepted & set(pair) for pair in PAIRS if m in pair), {m})
            if len(selected | group) <= 12:
                selected |= group
        s = [m for m in keep if m in selected]
        assert len(s) == 12
        collinear = vifs(frame, s)
        bad = [k for k, v in collinear.items() if v > 10 and k != TIME]
        if not bad:
            if collinear[TIME] <= 10:
                break
            bad = [max((k for k in s if k != TIME), key=lambda k: collinear[k])]
        remove = min(bad, key=lambda k: ranking[k])
        blocked[remove] = collinear[remove]

    return s, keep, ranking, collinear


def run(df):
    if xgb.__version__ != "3.4.1":
        raise RuntimeError(
            "Use the historical selection environment with XGBoost 3.4.1."
        )
    assert df.patient_id.notna().all() and df.orig_label.isin(range(4)).all()
    y = df.orig_label.to_numpy(int)
    result = pd.DataFrame(index=MODEL_CANDIDATES)
    selected, wide, importance, checks = rank_teacher(df, y)
    result["locked"] = result.index.isin(selected).astype(int)
    result["mean_absolute_shap"] = importance.loc[wide]
    result["earlier_rank"] = result.mean_absolute_shap.rank(
        method="first", ascending=False
    )
    result["vif"] = pd.Series(checks)
    cv = GroupKFold(5, shuffle=True, random_state=SEED)
    for k, (idx, _) in enumerate(cv.split(df, y, df.patient_id), start=1):
        subset, _, _, _ = rank_teacher(df.iloc[idx], y[idx])
        result[f"selected_fold{k}"] = result.index.isin(subset).astype(int)
    result["times_selected"] = result.filter(regex="^selected_fold").sum(axis=1)
    result.index.name = "candidate"
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("historical", type=Path)
    ap.add_argument("results", type=Path)
    args = ap.parse_args()
    frame = pd.read_csv(
        args.historical, dtype={"patient_id": str}, float_precision="round_trip"
    )
    run(frame).to_csv(args.results)
