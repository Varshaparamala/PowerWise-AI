"""Train one model per building and report honest test scores.

Split by time: train | validation (90 days, sets anomaly thresholds) | test (90 days).
"""
import json

import numpy as np
import pandas as pd

from backend.app import config, model as M


def scores(y, p):
    ok = y.notna() & p.notna()
    y, p = y[ok], p[ok]
    return {"mae_kwh": round(float((y - p).abs().mean()), 2),
            "wape_pct": round(float((y - p).abs().sum() / y.sum() * 100), 2)}


def train_building(df: pd.DataFrame):
    df = M.hourly(df)
    x, y = M.features(df), df["kwh"]
    test_start = df.index.max() - pd.Timedelta(days=90)
    val_start = test_start - pd.Timedelta(days=90)
    usable = y.notna() & x["lag_168"].notna()
    tr = usable & (df.index < val_start)
    va = usable & (df.index >= val_start) & (df.index < test_start)
    te = usable & (df.index >= test_start)
    m = M.new_model().fit(x[tr], y[tr])
    resid = y[va] - m.predict(x[va])
    med = float(resid.median())
    sigma = float(1.4826 * (resid - med).abs().median())
    pred = pd.Series(m.predict(x[te]), index=x[te].index)
    meta = {"trained_until": str(val_start), "test_from": str(test_start),
            "resid_median": med, "resid_sigma": max(sigma, 1e-6),
            "metrics": {"model": scores(y[te], pred),
                        "baseline_same_hour_last_week": scores(y[te], x.loc[te, "lag_168"])}}
    return m, meta


def main():
    data = pd.read_csv(config.DATA_CSV, parse_dates=["timestamp"])
    config.MODEL_DIR.mkdir(exist_ok=True)
    for building, g in data.groupby("building_id"):
        m, meta = train_building(g.set_index("timestamp")[["kwh", "temperature"]])
        model_path, meta_path = M.paths(building)
        m.save_model(model_path)
        meta_path.write_text(json.dumps(meta, indent=2))
        print(building, json.dumps(meta["metrics"]))


if __name__ == "__main__":
    main()
