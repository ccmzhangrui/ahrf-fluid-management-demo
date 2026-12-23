"""Apply a conditional fallback to outputs of the timing analysis.
Use the original fit if and only if a valid lactate is available within 12 hours.
This exploratory rule does not change the archive analysis.
"""

import numpy as np


def apply_fallback(d, external):
    for rule in (["", "reg"] if external else [""]):
        level = d["registered_lactate" if rule else "screen_lactate"]
        for size in ["12", "6"]:
            original = d[rule + "old" + size]
            backup = d[rule + "exactmask" + size]
            output = original.where(level.notna(), backup)
            np.testing.assert_array_equal(
                output[level.notna()], original[level.notna()]
            )
            np.testing.assert_array_equal(output[level.isna()], backup[level.isna()])
            d[rule + "fallback" + size] = output
    return d
