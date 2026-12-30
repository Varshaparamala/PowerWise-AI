"""Convert the UCI household power file into this project's CSV format.

Usage: python -m scripts.prepare_uci household_power_consumption.txt data/uci.csv
Then set DATA_CSV=data/uci.csv and run train and seed again.
"""
import sys

import pandas as pd


def convert(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, sep=";", na_values="?", low_memory=False,
                     usecols=["Date", "Time", "Global_active_power"])
    ts = pd.to_datetime(df["Date"] + " " + df["Time"], format="%d/%m/%Y %H:%M:%S")
    power = pd.Series(df["Global_active_power"].values, index=ts)  # kW, one per minute
    hourly = power.resample("h").mean()  # average kW over an hour equals kWh
    hourly = hourly[power.resample("h").count() >= 45]  # drop mostly-missing hours
    return pd.DataFrame({"timestamp": hourly.index, "building_id": "UCI_household",
                         "kwh": hourly.values, "temperature": float("nan")})


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    convert(sys.argv[1]).to_csv(sys.argv[2], index=False)
    print("Wrote", sys.argv[2])
