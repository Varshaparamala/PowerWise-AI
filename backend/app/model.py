"""Day-ahead hourly forecasting with XGBoost.

Every usage feature is at least 24 hours old, so the model can forecast the
whole next day without using values it would not have yet.
"""
import json

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from . import config

FEATURES = ["hour", "dayofweek", "month", "is_weekend", "temperature",
            "lag_24", "lag_48", "lag_168", "same_hour_week_mean"]


def hourly(df: pd.DataFrame) -> pd.DataFrame:
    """Regular hourly index, so that a shift of 24 rows means 24 hours."""
    return df.resample("h").mean()


def features(df: pd.DataFrame) -> pd.DataFrame:
    df = hourly(df)
    k = df["kwh"]
    x = pd.DataFrame(index=df.index)
    x["hour"] = df.index.hour
    x["dayofweek"] = df.index.dayofweek
    x["month"] = df.index.month
    x["is_weekend"] = (df.index.dayofweek >= 5).astype(int)
    x["temperature"] = df["temperature"]
    for lag in (24, 48, 168):
        x[f"lag_{lag}"] = k.shift(lag)
    x["same_hour_week_mean"] = sum(k.shift(24 * d) for d in range(1, 8)) / 7
    return x[FEATURES]


def new_model() -> XGBRegressor:
    return XGBRegressor(n_estimators=400, learning_rate=0.03, max_depth=5,
                        subsample=0.8, colsample_bytree=0.8,
                        objective="reg:absoluteerror", random_state=42)


def paths(building: str):
    return (config.MODEL_DIR / f"{building}.json",
            config.MODEL_DIR / f"{building}.meta.json")


def load(building: str):
    model_path, meta_path = paths(building)
    if not model_path.exists():
        raise FileNotFoundError(f"No model for {building}. Run: python -m scripts.train")
    m = XGBRegressor()
    m.load_model(model_path)
    return m, json.loads(meta_path.read_text())


def predict(model, df: pd.DataFrame) -> pd.Series:
    x = features(df)
    return pd.Series(np.clip(model.predict(x), 0, None), index=x.index)


def forecast_next(model, history: pd.DataFrame, hours: int = 24) -> pd.DataFrame:
    """Forecast the hours after the last reading (at most 24).

    Future temperature is taken from the same hour one day earlier. A live
    deployment should pass in a weather forecast instead.
    """
    hours = min(hours, 24)
    history = hourly(history)
    future = pd.date_range(history.index[-1] + pd.Timedelta(hours=1),
                           periods=hours, freq="h")
    temp = history["temperature"].reindex(future - pd.Timedelta(hours=24)).values
    ext = pd.concat([history, pd.DataFrame({"kwh": np.nan, "temperature": temp}, index=future)])
    pred = predict(model, ext).loc[future]
    return pd.DataFrame({"forecast_kwh": pred})
