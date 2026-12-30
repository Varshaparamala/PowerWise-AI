"""An hour is unusual when actual use is far from what the model expected."""
import numpy as np
import pandas as pd

from . import model as M


def detect(model, meta: dict, df: pd.DataFrame, z: float = 3.0) -> pd.DataFrame:
    """Return every hour with expected use, deviation score and an anomaly flag.

    The typical error (bias and spread) comes from validation data the model
    was not trained on.
    """
    out = M.hourly(df).copy()
    out["expected"] = M.predict(model, df)
    resid = out["kwh"] - out["expected"]
    out["score"] = (resid - meta["resid_median"]) / meta["resid_sigma"]
    # Also require a 10% gap, so tiny differences are never reported
    big = resid.abs() > 0.10 * out["expected"].clip(lower=1)
    out["is_anomaly"] = (out["score"].abs() > z) & big
    out["kind"] = np.where(~out["is_anomaly"], "", np.where(resid > 0, "high", "low"))
    return out.dropna(subset=["kwh"])
