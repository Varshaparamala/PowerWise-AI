import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart,
  ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis,
} from "recharts";
import { api } from "./api.js";

const BLUE = "#2a78d6";
const GREY = "#6b6a63";
const RED = "#d03b3b";
const short = (t) => `${t.slice(5, 10)} ${t.slice(11, 16)}`;
const label = (id) => id.replace(/_/g, " ");

export default function App() {
  const [buildings, setBuildings] = useState([]);
  const [building, setBuilding] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api("/buildings").then((b) => { setBuildings(b); setBuilding(b[0] || ""); })
      .catch((e) => setError(e.message));
  }, []);

  return (
    <main>
      <header>
        <h1>PowerWise AI</h1>
        <select aria-label="Building" value={building} onChange={(e) => setBuilding(e.target.value)}>
          {buildings.map((b) => <option key={b} value={b}>{label(b)}</option>)}
        </select>
      </header>
      {error && <p className="error">{error}</p>}
      {!error && !buildings.length && <p>No data yet. Run the seed script.</p>}
      {building && <Dashboard key={building} building={building} />}
    </main>
  );
}

function Dashboard({ building }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const refresh = () =>
      Promise.all([
        api(`/${building}/live?hours=72`),
        api(`/${building}/forecast`),
        api(`/${building}/peaks`),
      ])
        .then(([live, forecast, peaks]) => {
          if (active) { setData({ live, forecast, peaks }); setError(""); }
        })
        .catch((e) => active && setError(e.message));
    refresh();
    const timer = setInterval(refresh, 4000);
    return () => { active = false; clearInterval(timer); };
  }, [building]);

  if (error && !data) return <p className="error">{error}</p>;
  if (!data) return <p>Loading…</p>;
  const { live, forecast, peaks } = data;
  const series = live.series.map((r) => ({
    ...r, time: short(r.timestamp), unusual: r.is_anomaly ? r.kwh : null,
  }));
  const alerts = series.filter((r) => r.is_anomaly).slice(-5).reverse();
  const next = forecast.series.map((r) => ({ time: short(r.timestamp), kwh: r.forecast_kwh }));
  const nextTotal = next.reduce((s, r) => s + r.kwh, 0);
  const m = forecast.test_metrics;

  return (
    <>
      {error && <p className="error">Refresh failed: {error}</p>}
      <div className="stats">
        <Stat name="Latest hour" value={`${live.latest_kwh} kWh`} note={short(live.latest_time)} />
        <Stat name="Last 24 hours" value={`${live.last_24h_kwh} kWh`} note={`Cost ≈ ₹${live.last_24h_cost}`} />
        <Stat name="Next 24 hours" value={`${nextTotal.toFixed(0)} kWh`} note="forecast" />
        <Stat name="Model error (test)" value={`${m.model.wape_pct}%`}
          note={`last-week baseline ${m.baseline_same_hour_last_week.wape_pct}%`} />
      </div>

      <Card title="Live consumption, last 72 hours (kWh)">
        <ComposedChart data={series}>
          <CartesianGrid stroke="#e8e7e1" vertical={false} />
          <XAxis dataKey="time" minTickGap={60} />
          <YAxis width={45} />
          <Tooltip />
          <Legend />
          <Line dataKey="kwh" name="Actual" stroke={BLUE} strokeWidth={2} dot={false} isAnimationActive={false} />
          <Line dataKey="expected" name="Expected" stroke={GREY} strokeDasharray="5 4" strokeWidth={2} dot={false} isAnimationActive={false} />
          <Scatter dataKey="unusual" name="Unusual hour" fill={RED} shape="triangle" isAnimationActive={false} />
        </ComposedChart>
      </Card>

      <section className="card">
        <h2>Alerts</h2>
        {alerts.length === 0 && <p>No unusual hours in the last 72 hours.</p>}
        <ul>
          {alerts.map((a) => (
            <li key={a.timestamp}>
              <strong>⚠ {a.kind === "high" ? "High" : "Low"}</strong> at {a.time}: {a.kwh} kWh, expected {a.expected}
            </li>
          ))}
        </ul>
      </section>

      <Card title="Forecast, next 24 hours (kWh)">
        <LineChart data={next}>
          <CartesianGrid stroke="#e8e7e1" vertical={false} />
          <XAxis dataKey="time" minTickGap={60} />
          <YAxis width={45} />
          <Tooltip />
          <Line dataKey="kwh" name="Forecast" stroke={BLUE} strokeWidth={2} dot={false} isAnimationActive={false} />
        </LineChart>
      </Card>

      <Card title={`Average use by hour, last 30 days (peaks: ${peaks.peak_hours.map((h) => `${h}:00`).join(", ")})`}>
        <BarChart data={peaks.by_hour}>
          <CartesianGrid stroke="#e8e7e1" vertical={false} />
          <XAxis dataKey="hour" />
          <YAxis width={45} />
          <Tooltip />
          <Bar dataKey="kwh" name="Average kWh" fill={BLUE} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </Card>

      <Agent building={building} />
    </>
  );
}

function Stat({ name, value, note }) {
  return (
    <div className="card stat">
      <span>{name}</span>
      <b>{value}</b>
      <small>{note}</small>
    </div>
  );
}

function Card({ title, children }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      <ResponsiveContainer width="100%" height={260}>{children}</ResponsiveContainer>
    </section>
  );
}

function Agent({ building }) {
  const [date, setDate] = useState("");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api(`/${building}/dates`).then((d) => setDate(d.latest)).catch((e) => setError(e.message));
  }, [building]);

  async function ask(e) {
    e.preventDefault();
    setBusy(true); setError(""); setResult(null);
    try {
      setResult(await api(`/${building}/explain`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ date, question }),
      }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const report = (period) => `/api/${building}/report?period=${period}&date=${date}&format=html`;

  return (
    <section className="card">
      <h2>Ask the energy agent</h2>
      <form onSubmit={ask}>
        <input type="date" aria-label="Date" value={date} onChange={(e) => setDate(e.target.value)} required />
        <input className="grow" aria-label="Question" maxLength={500} value={question}
          placeholder="Why did consumption increase?" onChange={(e) => setQuestion(e.target.value)} />
        <button disabled={busy || !date}>{busy ? "Analysing…" : "Explain"}</button>
      </form>
      {error && <p className="error">{error}</p>}
      {result && (
        <>
          <p className="answer">{result.answer}</p>
          <small>Source: {result.source === "gemini" ? "Gemini, from computed facts" : "built-in rules"}. {result.note}</small>
          <details>
            <summary>Facts used</summary>
            <pre>{JSON.stringify(result.facts, null, 2)}</pre>
          </details>
        </>
      )}
      {date && (
        <p>
          Reports: <a href={report("daily")} target="_blank" rel="noreferrer">Daily</a>{" · "}
          <a href={report("monthly")} target="_blank" rel="noreferrer">Monthly</a>
          <small> (open, then press Ctrl+P to save as PDF)</small>
        </p>
      )}
    </section>
  );
}
