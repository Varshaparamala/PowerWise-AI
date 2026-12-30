"""Load data/readings.csv into the database, holding back the newest days for the live demo."""
import argparse

import pandas as pd

from backend.app import config, db


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--holdout-days", type=int, default=30,
                    help="days kept out of the database so the simulator can stream them")
    args = ap.parse_args()
    df = pd.read_csv(config.DATA_CSV, parse_dates=["timestamp"])
    cutoff = df["timestamp"].max() - pd.Timedelta(days=args.holdout_days)
    df = df[df["timestamp"] <= cutoff]
    rows = df.astype(object).where(df.notna(), None).to_dict("records")
    for r in rows:
        r["timestamp"] = r["timestamp"].to_pydatetime()
    db.init_db()
    db.clear()
    db.upsert(rows)
    print(f"Loaded {len(rows)} readings up to {cutoff}")


if __name__ == "__main__":
    main()
