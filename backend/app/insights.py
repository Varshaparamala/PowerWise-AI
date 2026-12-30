"""Turns readings into facts. All numbers shown by the app are computed here."""
import pandas as pd

from . import anomaly, config

WORK_HOURS = range(8, 18)


def _off_hours(index: pd.DatetimeIndex):
    return ~(index.hour.isin(WORK_HOURS) & (index.dayofweek < 5))


def peaks(df: pd.DataFrame) -> dict:
    by_hour = df.groupby(df.index.hour)["kwh"].mean()
    by_day = df.groupby(df.index.day_name())["kwh"].mean()
    order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return {
        "by_hour": [{"hour": int(h), "kwh": round(v, 2)} for h, v in by_hour.items()],
        "by_weekday": [{"day": d, "kwh": round(by_day[d], 2)} for d in order if d in by_day],
        "peak_hours": [int(h) for h in by_hour.nlargest(3).index],
    }


def explain_day(model, meta: dict, history: pd.DataFrame, day) -> dict:
    """Compare one day with the model's expectation and with a week earlier."""
    day = pd.Timestamp(day).normalize()
    scored = anomaly.detect(model, meta, history)
    today = scored[scored.index.normalize() == day]
    if today.empty:
        raise ValueError(f"No readings for {day.date()}")
    hours = today.index
    before = scored.reindex(hours - pd.Timedelta(days=7))
    matched = before["kwh"].notna().values
    actual = float(today["kwh"].sum())
    expected = float(today["expected"].sum())
    facts = {
        "date": str(day.date()),
        "weekday": day.day_name(),
        "hours_of_data": int(len(today)),
        "actual_kwh": round(actual, 1),
        "expected_kwh": round(expected, 1),
        "vs_expected_pct": round((actual - expected) / expected * 100, 1) if expected else None,
    }
    if matched.any():
        last = float(before["kwh"].sum())
        same = float(today["kwh"][matched].sum())
        facts["same_day_last_week_kwh"] = round(last, 1)
        facts["vs_last_week_pct"] = round((same - last) / last * 100, 1) if last else None
        off = _off_hours(hours) & matched
        work = ~_off_hours(hours) & matched
        diff = today["kwh"].values - before["kwh"].values
        facts["change_in_work_hours_kwh"] = round(float(diff[work].sum()), 1)
        facts["change_outside_work_hours_kwh"] = round(float(diff[off].sum()), 1)
        both = today["temperature"].notna().values & before["temperature"].notna().values
        if both.any():
            facts["avg_temperature_c"] = round(float(today["temperature"][both].mean()), 1)
            facts["temperature_last_week_c"] = round(float(before["temperature"][both].mean()), 1)
    excess = today["kwh"] - today["expected"]
    facts["top_excess_hours"] = [
        {"hour": int(t.hour), "extra_kwh": round(float(v), 1)}
        for t, v in excess[excess > 0].nlargest(3).items()]
    facts["unusual_hours"] = [
        {"hour": int(t.hour), "kind": r["kind"], "actual": round(float(r["kwh"]), 1),
         "expected": round(float(r["expected"]), 1)}
        for t, r in today[today["is_anomaly"]].iterrows()]
    month = history.loc[day - pd.Timedelta(days=28): day + pd.Timedelta(hours=23)]
    off_mean = month["kwh"][_off_hours(month.index)].mean()
    work_mean = month["kwh"][~_off_hours(month.index)].mean()
    if work_mean:
        facts["off_hours_load_as_pct_of_work_hours"] = round(float(off_mean / work_mean * 100))
    return facts


def recommendations(facts: dict) -> list[str]:
    """Rule-based actions, each tied to a computed fact."""
    out = []
    ratio = facts.get("off_hours_load_as_pct_of_work_hours")
    if ratio and ratio > 50:
        out.append(f"Over the last four weeks, off-hours load averaged {ratio}% of work-hours load. "
                   "Check what stays on at night and on weekends: HVAC, lighting, idle computers.")
    if facts.get("change_outside_work_hours_kwh", 0) > 0.03 * facts["actual_kwh"]:
        out.append(f"Use outside work hours rose by {facts['change_outside_work_hours_kwh']} kWh "
                   "on last week. Check equipment schedules and any late events.")
    high = [u["hour"] for u in facts["unusual_hours"] if u["kind"] == "high"]
    if high:
        times = ", ".join(f"{h:02d}:00" for h in high)
        out.append(f"Unusually high use at {times}. Ask facilities what was running then.")
    low = [u for u in facts["unusual_hours"] if u["kind"] == "low"]
    if low:
        out.append("Some hours were unusually low. Confirm the meter is healthy "
                   "and check for a shutdown or holiday.")
    t, p = facts.get("avg_temperature_c"), facts.get("temperature_last_week_c")
    if t is not None and p is not None and abs(t - p) >= 3:
        out.append(f"Average temperature changed from {p} C to {t} C. Review heating or cooling setpoints.")
    return out or ["No action needed: use was in the normal range for this day."]


def summarize(df: pd.DataFrame) -> dict:
    daily = df["kwh"].resample("D").sum(min_count=1).dropna()
    total = float(df["kwh"].sum())
    peak = df["kwh"].idxmax()
    return {
        "from": str(df.index.min()), "to": str(df.index.max()),
        "hours_of_data": int(df["kwh"].count()),
        "total_kwh": round(total, 1),
        "estimated_cost": round(total * config.TARIFF, 2),
        "average_daily_kwh": round(float(daily.mean()), 1),
        "peak_kwh": round(float(df["kwh"].max()), 1),
        "peak_time": str(peak),
        "off_hours_share_pct": round(float(df["kwh"][_off_hours(df.index)].sum() / total * 100), 1) if total else 0,
    }
