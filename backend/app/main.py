from contextlib import asynccontextmanager
from datetime import date
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, anomaly, config, db, insights, model, mqtt_ingest, reports


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    client = mqtt_ingest.start() if config.MQTT_ENABLED else None
    yield
    if client:
        client.loop_stop()
        client.disconnect()


app = FastAPI(title="PowerWise AI", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"],
                   allow_methods=["*"], allow_headers=["*"])


def history(building: str, days: int = 90) -> pd.DataFrame:
    end = db.latest(building)
    if end is None:
        raise HTTPException(404, "Unknown building")
    return db.load(building, start=pd.Timestamp(end) - pd.Timedelta(days=days))


def trained(building: str):
    try:
        return model.load(building)
    except FileNotFoundError as exc:
        raise HTTPException(409, str(exc))


def records(df: pd.DataFrame) -> list[dict]:
    df = df.reset_index(names="timestamp")
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%S")
    return df.astype(object).where(df.notna(), None).to_dict("records")


@app.get("/api/buildings")
def get_buildings():
    return db.buildings()


@app.get("/api/{building}/live")
def live(building: str, hours: int = Query(72, ge=24, le=720)):
    df = history(building, days=hours // 24 + 15)
    m, meta = trained(building)
    scored = anomaly.detect(m, meta, df).tail(hours)
    last24 = df["kwh"].loc[df.index[-1] - pd.Timedelta(hours=23):]
    return {"latest_time": df.index[-1].isoformat(), "latest_kwh": round(float(df["kwh"].iloc[-1]), 1),
            "last_24h_kwh": round(float(last24.sum()), 1),
            "last_24h_cost": round(float(last24.sum()) * config.TARIFF, 2),
            "series": records(scored[["kwh", "expected", "is_anomaly", "kind"]].astype({"expected": float}).round(2))}


@app.get("/api/{building}/forecast")
def forecast(building: str, hours: int = Query(24, ge=1, le=24)):
    m, meta = trained(building)
    out = model.forecast_next(m, history(building, 15), hours)
    return {"series": records(out.astype(float).round(2)), "test_metrics": meta["metrics"]}


@app.get("/api/{building}/peaks")
def get_peaks(building: str, days: int = Query(30, ge=7, le=365)):
    return insights.peaks(history(building, days))


@app.get("/api/{building}/dates")
def dates(building: str):
    """Latest date, used as the default in the dashboard."""
    end = db.latest(building)
    if end is None:
        raise HTTPException(404, "Unknown building")
    return {"latest": end.date().isoformat()}


class Question(BaseModel):
    date: date
    question: str = Field("", max_length=500)


@app.post("/api/{building}/explain")
def explain(building: str, body: Question):
    m, meta = trained(building)
    day = pd.Timestamp(body.date)
    df = db.load(building, start=day - pd.Timedelta(days=45), end=day + pd.Timedelta(hours=23))
    if df.empty:
        raise HTTPException(404, "No readings for that date")
    try:
        facts = insights.explain_day(m, meta, df, day)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    actions = insights.recommendations(facts)
    return {"facts": facts, "recommendations": actions, **agent.explain(facts, actions, body.question)}


@app.get("/api/{building}/report")
def report(building: str, date: date, period: Literal["daily", "monthly"] = "daily",
           format: Literal["json", "html"] = "json"):
    m, meta = trained(building)
    day = pd.Timestamp(date)
    df = db.load(building, start=day.replace(day=1) - pd.Timedelta(days=45),
                 end=day + pd.Timedelta(days=32))
    try:
        data = reports.build(m, meta, df, building, period, day)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    return HTMLResponse(reports.to_html(data)) if format == "html" else data


# In deployment, FastAPI also serves the built dashboard. Keep this after all API routes.
DIST = config.ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="dashboard")
