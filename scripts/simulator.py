"""Pretend to be smart meters: publish the held-back readings over MQTT."""
import argparse
import json
import time

import pandas as pd
import paho.mqtt.client as mqtt

from backend.app import config, db


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=2.0, help="seconds per simulated hour")
    ap.add_argument("--spike-every", type=int, default=0,
                    help="multiply every Nth hour by 1.6 to demonstrate alerts (0 = off)")
    args = ap.parse_args()
    df = pd.read_csv(config.DATA_CSV, parse_dates=["timestamp"])
    starts = {b: db.latest(b) for b in df["building_id"].unique()}
    if any(v is None for v in starts.values()):
        raise SystemExit("Run `python -m scripts.seed` first.")
    df = df[df["timestamp"] > df["building_id"].map(starts)].sort_values("timestamp")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(config.MQTT_HOST, config.MQTT_PORT)
    client.loop_start()
    for n, (ts, hour) in enumerate(df.groupby("timestamp"), 1):
        spike = args.spike_every and n % args.spike_every == 0
        for r in hour.itertuples():
            msg = {"timestamp": ts.isoformat(), "kwh": r.kwh * (1.6 if spike else 1),
                   "temperature": None if pd.isna(r.temperature) else r.temperature}
            client.publish(config.MQTT_TOPIC.format(building=r.building_id),
                           json.dumps(msg), qos=1).wait_for_publish(timeout=10)
        print(ts, "SPIKE injected" if spike else "")
        time.sleep(args.interval)
    client.loop_stop()
    client.disconnect()


if __name__ == "__main__":
    main()
