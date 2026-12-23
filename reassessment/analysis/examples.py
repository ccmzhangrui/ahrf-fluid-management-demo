"""Generate six fictional time courses and score them with locally fitted trees."""

from pathlib import Path
import math, json, sys
import numpy as np
import pandas as pd
import xgboost as xgb
from fit import F, SIX, score


def scenario(i):
    """Two-hour volume increments include one day of synthetic prehistory."""

    def step(t):
        return 5 * round(
            (
                [
                    90 - 225 / (1 + math.exp(-(t - 11) / 4)),
                    55 + 30 * math.cos(t / 7),
                    -140 + 67 * math.sin(t / 9),
                    -110 + 240 / (1 + math.exp(-(t - 17) / 3)),
                    15 - 88 * math.sin(t / 7),
                    80 - 145 / (1 + math.exp(-(t - 31) / 6)),
                ][i]
                + 12 * math.sin(t / 3)
            )
            / 5
        )

    def pressure(t):
        return round(
            [
                74 + 4 * math.sin(t / 6),
                79 + 3 * math.cos(t / 3),
                83 - 5 * math.sin(t / 7),
                74 - 11 * math.exp(-(((t - 22) / 9) ** 2)),
                72 + 6 * math.cos(t / 8),
                78 - 4 * math.cos(t / 4),
            ][i]
        )

    def lact(t):
        return round(
            [
                1.2 + 0.7 * math.exp(-max(t, 0) / 12),
                1.7 + 0.2 * math.sin(t / 9),
                1.1 + 0.1 * math.sin(t / 6),
                1.5 + 1.7 * math.exp(-(((t - 24) / 9) ** 2)),
                1.6 + 0.2 * math.cos(t / 6),
                1.8 - 0.45 * math.sin(t / 7),
            ][i],
            2,
        )

    def creat(t):
        return round(
            [
                0.94,
                1.15,
                0.78,
                1.12 + 0.65 * math.exp(-(((t - 31) / 12) ** 2)),
                1.4,
                1.72 - 0.01 * max(t, 0),
            ][i]
            + 0.04 * math.sin(t / 8),
            2,
        )

    rows = []
    for t in range(2, 73, 2):
        u = t // 6 * 6
        r = t // 12 * 12
        p = pressure(t)
        low = min(pressure(j) for j in (t - 4, t - 2, t))
        pressor = int((i == 3 and 18 <= t <= 34) or (i == 5 and t < 16))
        stable = int(low >= 65 and not (i == 3 and 18 <= t <= 22))
        lc = None if i == 4 and 16 <= t <= 32 else lact(u)
        cd = None if i == 1 else round(creat(r) - creat(r - 12), 2)
        cr = creat(r) if i != 1 else creat(t // 24 * 24)
        ld = (
            None if lc is None or i == 4 and 8 < t <= 40 else round(lc - lact(u - 6), 2)
        )
        rows.append(
            [
                [52, 72, 51, 66, 84, 57][i],
                p,
                low,
                int((i == 3 and 24 <= t <= 48) or i == 5),
                cr,
                cd,
                lc,
                ld,
                sum(step(j) for j in range(t - 22, t + 1, 2)),
                stable,
                pressor,
                step(t),
            ]
        )
    return rows


def example(i, models):
    rows = scenario(i)
    x = pd.DataFrame(rows, columns=F)
    return [
        [2 * (j + 1), round(a, 7), round(b, 7), *row]
        for j, (row, a, b) in enumerate(
            zip(rows, *[score(m, x[cols].to_numpy(float)) for m, cols in models])
        )
    ]


if __name__ == "__main__":
    for variable, weights in [
        ("cases", ("archive", "six_archive")),
        ("candidate", ("exactmask12", "exactmask6")),
    ]:
        models = []
        for name, cols in zip(weights, [F, SIX]):
            m = xgb.Booster()
            m.load_model(Path(sys.argv[1]) / (name + ".ubj"))
            m.set_param({"nthread": 2})
            models.append((m, cols))
        print(
            "const "
            + variable
            + " = "
            + json.dumps([example(i, models) for i in range(6)], allow_nan=False)
            + ";"
        )
