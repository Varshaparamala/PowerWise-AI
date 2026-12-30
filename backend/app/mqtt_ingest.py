"""Subscribes to smart meter messages and stores them."""
import json
import logging
import math

import pandas as pd
import paho.mqtt.client as mqtt

from . import config, db

log = logging.getLogger("powerwise.mqtt")


def parse(topic: str, payload: bytes) -> dict:
    """Validate one message. Raises ValueError for bad input."""
    parts = topic.split("/")
    if len(parts) != 3 or not parts[1]:
        raise ValueError("bad topic")
    d = json.loads(payload)
    kwh = float(d["kwh"])
    if not math.isfinite(kwh) or kwh < 0:
        raise ValueError("kwh must be a non-negative number")
    ts = pd.Timestamp(d["timestamp"])
    if pd.isna(ts):
        raise ValueError("bad timestamp")
    temp = d.get("temperature")
    return {"building_id": parts[1][:80],
            "timestamp": ts.tz_localize(None).floor("h").to_pydatetime(),
            "kwh": kwh, "temperature": None if temp is None else float(temp)}


def start() -> mqtt.Client:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(c, userdata, flags, reason, props):
        c.subscribe(config.MQTT_TOPIC.format(building="+"), qos=1)

    def on_message(c, userdata, msg):
        try:
            db.upsert([parse(msg.topic, msg.payload)])
        except Exception as exc:
            log.warning("Ignored message on %s: %s", msg.topic, exc)

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect_async(config.MQTT_HOST, config.MQTT_PORT)
    client.loop_start()
    return client
