"""Readings table. Works on PostgreSQL and SQLite."""
import pandas as pd
from sqlalchemy import (Column, DateTime, Float, MetaData, String, Table,
                        create_engine, delete, func, select)

from . import config

engine = create_engine(config.DATABASE_URL, future=True)
metadata = MetaData()
readings = Table(
    "readings", metadata,
    Column("building_id", String(80), primary_key=True),
    Column("timestamp", DateTime, primary_key=True),
    Column("kwh", Float, nullable=False),
    Column("temperature", Float),
)


def init_db():
    metadata.create_all(engine)


def _insert():
    if engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    return insert(readings)


def upsert(rows: list[dict]):
    """Insert readings; a repeated (building, hour) replaces the old value."""
    if not rows:
        return
    stmt = _insert()
    stmt = stmt.on_conflict_do_update(
        index_elements=["building_id", "timestamp"],
        set_={"kwh": stmt.excluded.kwh, "temperature": stmt.excluded.temperature},
    )
    with engine.begin() as conn:
        for i in range(0, len(rows), 5000):
            conn.execute(stmt, rows[i:i + 5000])


def clear():
    with engine.begin() as conn:
        conn.execute(delete(readings))


def buildings() -> list[str]:
    with engine.connect() as conn:
        return list(conn.scalars(select(readings.c.building_id).distinct()
                                 .order_by(readings.c.building_id)))


def latest(building: str):
    with engine.connect() as conn:
        return conn.scalar(select(func.max(readings.c.timestamp))
                           .where(readings.c.building_id == building))


def load(building: str, start=None, end=None) -> pd.DataFrame:
    """Hourly frame indexed by timestamp, with columns kwh and temperature."""
    q = select(readings.c.timestamp, readings.c.kwh, readings.c.temperature).where(
        readings.c.building_id == building)
    if start is not None:
        q = q.where(readings.c.timestamp >= pd.Timestamp(start).to_pydatetime())
    if end is not None:
        q = q.where(readings.c.timestamp <= pd.Timestamp(end).to_pydatetime())
    with engine.connect() as conn:
        rows = conn.execute(q.order_by(readings.c.timestamp)).all()
    df = pd.DataFrame(rows, columns=["timestamp", "kwh", "temperature"])
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df.set_index("timestamp").astype(float)
