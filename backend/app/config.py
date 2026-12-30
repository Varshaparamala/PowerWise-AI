import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{ROOT / 'powerwise.db'}"
DATA_CSV = Path(os.getenv("DATA_CSV") or ROOT / "data" / "readings.csv")
MODEL_DIR = Path(os.getenv("MODEL_DIR") or ROOT / "models")
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_ENABLED = os.getenv("MQTT_ENABLED", "0") == "1"
MQTT_TOPIC = "powerwise/{building}/reading"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
TARIFF = float(os.getenv("TARIFF_PER_KWH", "8.0"))
