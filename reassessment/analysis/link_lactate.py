"""Link AmsterdamUMCdb lactate to the source clock fields on the locked complete set.

Inputs are local restricted tables. No individual records are exported.
"""

import argparse
from pathlib import Path
import gzip
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as ac


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("prepared", type=Path)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    src = args.source
    a = (
        pd.read_csv(src / "01_cohort_anchors.csv.gz")
        .set_index("admissionid")
        .admittedat
    )
    assert a.index.is_unique
    keys = ["stay_id", "elapsed"]
    t = pd.read_csv(
        args.prepared / "amsterdam_timing.csv", float_precision="round_trip"
    )
    labels = pd.read_csv(
        args.prepared / "assessment_times.csv", float_precision="round_trip"
    )
    assert not labels.duplicated(keys).any() and not t.duplicated(keys).any()
    t = t.merge(labels[keys + ["t"]], on=keys, how="left", validate="1:1")
    assert t.t.notna().all() and t.stay_id.isin(a.index).all()
    assert t.orig_c.isin([0, 1]).all()
    t["orig_c"] = t.orig_c.astype(bool)
    ids = pa.array(t.stay_id.unique(), type=pa.int64())
    c = {
        x: pa.int64()
        for x in ["admissionid", "itemid", "measuredat", "registeredat", "updatedat"]
    }
    c.update(value=pa.float64(), unit=pa.string())
    q = []
    with gzip.open(src / "03_numeric_state.csv.gz", "rb") as f:
        for chunk in ac.open_csv(
            f,
            read_options=ac.ReadOptions(block_size=16 * 1024**2),
            convert_options=ac.ConvertOptions(include_columns=list(c), column_types=c),
        ):
            b = chunk.filter(pc.equal(chunk["itemid"], 10053))
            if len(b):
                b = b.filter(pc.is_in(b["admissionid"], value_set=ids))
                if len(b):
                    q.append(b)
    x = pa.Table.from_batches(q).to_pandas()
    x = x[x.value.between(0.1, 30)]
    assert x.unit.str.lower().eq("mmol/l").all()
    g = {
        k: u.sort_values("measuredat")[
            ["measuredat", "registeredat", "updatedat", "value"]
        ].to_numpy()
        for k, u in x.groupby("admissionid")
    }
    H = 3600000
    t["s"] = np.rint(t.t * H) + t.stay_id.map(a)

    def pair(v, s):
        if len(v) == 0 or v[-1, 0] <= s - 12 * H:
            return (np.nan, np.nan)
        last = v[-1]
        if np.ptp(v[v[:, 0] == last[0], 3]) > 1e-7:
            return (np.nan, np.nan)
        prev = v[v[:, 0] <= last[0] - H]
        if not len(prev) or np.ptp(prev[prev[:, 0] == prev[-1, 0], 3]) > 1e-7:
            return (last[-1], np.nan)
        return last[-1], last[-1] - prev[-1, 3]

    data = []
    for z in t[t.orig_c & t.elapsed.gt(0)].itertuples():
        v = g[z.stay_id]
        s = z.s
        v = v[(v[:, 0] > s - 24 * H) & (v[:, 0] <= s)]
        reg = v[v[:, 1] <= s]
        sc = v[
            ((v[:, 1] <= s) | np.isnan(v[:, 1]))
            & ((v[:, 2] <= s) | np.isnan(v[:, 2]))
            & ~(np.isnan(v[:, 1]) & np.isnan(v[:, 2]))
        ]
        for prefix, ar in [("measurement", v), ("registered_", reg), ("screen_", sc)]:
            lv, dl = pair(ar, s)
            ref = "" if prefix == "measurement" else prefix
            data.append(
                [
                    prefix,
                    z.stay_id,
                    z.elapsed,
                    z.orig_label <= 1,
                    np.isclose(lv, getattr(z, ref + "lactate"), equal_nan=True),
                    np.isclose(dl, getattr(z, ref + "lactate_delta24"), equal_nan=True),
                    np.isnan(lv),
                    len(reg) > 0 and reg[-1, 0] == reg[-1, 1],
                    len(reg) > 0 and reg[-1, 2] > s,
                    reg[-1, 0] if len(reg) else 0,
                    (reg[-1, 2] - s) / H if len(reg) else np.nan,
                    len(reg) > 0 and np.isclose(reg[-1, 3], z.lactate),
                ]
            )
    out = pd.DataFrame(
        data,
        columns="rule stay h pos levelmatch pairmatch missing tied later meas lag same".split(),
    )

    rows = []
    for lo, hi in [(4, 24), (2, 72)]:
        v = out[out.h.between(lo, hi)]
        q = v[(v.rule == "screen_") & v.missing]
        a1 = v[v.rule == "measurement"]
        assert v.loc[v.rule != "measurement", ["levelmatch", "pairmatch"]].all().all()
        rows.append(
            [
                lo,
                hi,
                len(a1),
                a1.levelmatch.sum(),
                a1.pairmatch.sum(),
                len(q),
                q.stay.nunique(),
                q.pos.sum(),
                q.tied.sum(),
                q.later.sum(),
                q.same.sum(),
                len(q.drop_duplicates(["stay", "meas"])),
                *q.lag.quantile([0.25, 0.5, 0.75]).to_list(),
            ]
        )
    cols = "start end complete level_matches change_matches missing_screen stays successes registration_at_measurement updated_later matches_archive specimens lag_q1_h lag_median_h lag_q3_h".split()
    pd.DataFrame(rows, columns=cols).to_csv(
        args.out / "lactate_linkage.csv", index=False, float_format="%.6f"
    )


if __name__ == "__main__":
    main()
