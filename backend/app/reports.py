import html

import pandas as pd

from . import anomaly, insights


def build(model, meta, history: pd.DataFrame, building: str, period: str, date) -> dict:
    day = pd.Timestamp(date).normalize()
    if period == "daily":
        start, end = day, day + pd.Timedelta(hours=23)
    else:
        start = day.replace(day=1)
        end = start + pd.offsets.MonthBegin(1) - pd.Timedelta(hours=1)
    part = history.loc[start:end]
    if part.empty:
        raise ValueError("No readings in this period")
    scored = anomaly.detect(model, meta, history.loc[:end]).loc[start:end]
    unusual = scored[scored["is_anomaly"]]
    report = {"building": building, "period": period, "summary": insights.summarize(part),
              "unusual_hours": [{"time": str(t), "kind": r["kind"], "actual": round(float(r["kwh"]), 1),
                                 "expected": round(float(r["expected"]), 1)}
                                for t, r in unusual.iterrows()],
              "peak_hours": insights.peaks(part)["peak_hours"]}
    previous_start = start - (pd.Timedelta(days=1) if period == "daily" else pd.offsets.MonthBegin(1))
    prev = history.loc[previous_start: start - pd.Timedelta(hours=1)]["kwh"]
    if prev.count() and prev.mean():
        # Compare hourly averages, so partial or unequal-length periods stay fair
        report["change_vs_previous_pct"] = round(float((part["kwh"].mean() / prev.mean() - 1) * 100), 1)
    return report


def to_html(report: dict) -> str:
    esc = lambda v: html.escape(str(v))
    rows = "".join(f"<tr><th>{esc(k.replace('_', ' '))}</th><td>{esc(v)}</td></tr>"
                   for k, v in report["summary"].items())
    if "change_vs_previous_pct" in report:
        rows += f"<tr><th>change vs previous (hourly average)</th><td>{report['change_vs_previous_pct']}%</td></tr>"
    unusual = "".join(f"<tr><td>{esc(u['time'])}</td><td>{esc(u['kind'])}</td><td>{u['actual']}</td>"
                      f"<td>{u['expected']}</td></tr>" for u in report["unusual_hours"])
    return f"""<!doctype html><meta charset="utf-8"><title>PowerWise report</title>
<style>body{{font-family:system-ui;margin:32px;max-width:760px}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:6px 10px;text-align:left}}</style>
<h1>PowerWise AI: {esc(report['period'])} report</h1><p>{esc(report['building'])}</p>
<table>{rows}</table><h2>Unusual hours ({len(report['unusual_hours'])})</h2>
<table><tr><th>Time</th><th>Kind</th><th>Actual kWh</th><th>Expected kWh</th></tr>{unusual}</table>"""
