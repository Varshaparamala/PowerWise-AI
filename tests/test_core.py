import numpy as np
import pandas as pd
import pytest

from backend.app import agent, anomaly, insights, model as M, mqtt_ingest
from scripts.prepare_uci import convert
from scripts.train import train_building


@pytest.fixture(scope="module")
def trained():
    idx = pd.date_range("2024-01-01", periods=24 * 420, freq="h")
    rng = np.random.default_rng(0)
    work = (idx.hour >= 8) & (idx.hour < 18) & (idx.dayofweek < 5)
    df = pd.DataFrame({"kwh": 40 + 60 * work + rng.normal(0, 3, len(idx)), "temperature": 20.0}, index=idx)
    m, meta = train_building(df)
    return m, meta, df


def test_features_never_use_the_last_24_hours(trained):
    _, _, df = trained
    changed = df.copy()
    changed.iloc[-24:, 0] = 9999
    cols = ["lag_24", "lag_48", "lag_168", "same_hour_week_mean"]
    pd.testing.assert_frame_equal(M.features(df)[cols], M.features(changed)[cols])


def test_forecast_covers_next_day(trained):
    m, _, df = trained
    out = M.forecast_next(m, df.tail(24 * 15))
    assert len(out) == 24
    assert out.index[0] == df.index[-1] + pd.Timedelta(hours=1)
    assert out["forecast_kwh"].notna().all()


def test_spike_is_flagged_and_explained(trained):
    m, meta, df = trained
    bad = df.tail(24 * 45).copy()
    when = bad.index[-12]
    bad.loc[when, "kwh"] *= 2
    scored = anomaly.detect(m, meta, bad)
    assert scored.loc[when, "is_anomaly"] and scored.loc[when, "kind"] == "high"
    facts = insights.explain_day(m, meta, bad, when)
    assert when.hour in [u["hour"] for u in facts["unusual_hours"]]
    assert insights.recommendations(facts)
    assert agent.explain(facts, insights.recommendations(facts))["answer"]


@pytest.mark.parametrize("payload", [b"nonsense", b'{"kwh": -1, "timestamp": "2024-01-01"}',
                                     b'{"kwh": NaN, "timestamp": "2024-01-01"}', b'{"kwh": 1}'])
def test_bad_mqtt_messages_are_rejected(payload):
    with pytest.raises((ValueError, KeyError)):
        mqtt_ingest.parse("powerwise/b1/reading", payload)


def test_uci_conversion(tmp_path):
    times = pd.date_range("2007-01-01", periods=120, freq="min")
    lines = ["Date;Time;Global_active_power"] + [
        f"{t.day}/{t.month}/{t.year};{t:%H:%M:%S};{'?' if i == 0 else 2.0}" for i, t in enumerate(times)]
    path = tmp_path / "u.txt"
    path.write_text("\n".join(lines))
    assert convert(path)["kwh"].tolist() == [2.0, 2.0]
