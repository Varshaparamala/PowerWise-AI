# PowerWise AI

Live energy monitoring: forecasting, unusual-usage detection, explanations, recommendations and reports.

## Run it (needs Python 3.11+ and Node 22.12+)

No database or broker needed: it uses SQLite by default.

```bash
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Mac/Linux: cp .env.example .env
python -m scripts.train         # trains the models
python -m scripts.seed          # loads history, holds back 30 days for the live demo
uvicorn backend.app.main:app --port 8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. API docs: http://127.0.0.1:8000/docs

## Live demo with MQTT and PostgreSQL (needs Docker)

1. `docker compose up -d`
2. In `.env`, uncomment `DATABASE_URL` and set `MQTT_ENABLED=1`.
3. Run `python -m scripts.seed`, then restart the API.
4. In a third terminal (venv active): `python -m scripts.simulator --interval 2 --spike-every 30`

The simulator replays real held-back readings as smart meter messages.
`--spike-every 30` **artificially** raises every 30th hour to show the alerts, so say so in your demo.
Run `python -m scripts.seed` again to reset.

## Gemini (optional)

Create a key in Google AI Studio and set `GEMINI_API_KEY` in `.env`. Without it, built-in rules
write the explanations. If the model name has been retired, change `GEMINI_MODEL`.
Never commit `.env`.

## How it works

    meter/simulator -> MQTT -> FastAPI -> PostgreSQL/SQLite
                                  |-> XGBoost: day-ahead forecast and expected use
                                  |-> anomalies: actual far from expected
                                  |-> facts + rules -> Gemini wording
                                  '-> React dashboard and reports

## Model results (last 90 days, unseen; error = WAPE, lower is better)

| Building | XGBoost | Same hour last week |
|---|---|---|
| Education | 2.96% | 4.36% |
| Office | 7.79% | 11.40% |
| Public services | 7.82% | 9.34% |

The test uses measured temperature; with a real weather forecast, expect somewhat higher error.

## Limitations

- Meter data cannot prove *why* use changed. The agent reports patterns and what to check.
- Public holidays are not a model input, so they may show as unusual.
- Cost uses a flat rate (`TARIFF_PER_KWH`); the buildings are not in India, so rupee figures are illustrative.
- The next-day forecast assumes temperature like the previous day.
- There is no login. Keep it on your own computer.

## UCI dataset (optional)

`python -m scripts.prepare_uci household_power_consumption.txt data/uci.csv`, set
`DATA_CSV=data/uci.csv` in `.env`, then train and seed again. It is a single household.

## Tests

`python -m pytest`
