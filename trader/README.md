# Trading Assistant — Robinhood Agentic Trading

A self-hosted assistant that screens the US stock market every weekday morning
with an editable momentum strategy, shows you the picks with entry / stop-loss /
target prices, and — only after your one-tap approval — places the buys and then
manages the exits automatically with stop-loss and limit-sell orders.

Built for **Robinhood's official Agentic Trading MCP server** (OAuth; your
password is never stored) trading a dedicated agentic account, e.g. funded with
$4,000.

> **This is not financial advice.** Short-term momentum trading frequently loses
> money, especially in choppy markets. The app ships with `DRY_RUN=true` —
> every order is simulated until you explicitly switch to live mode, and even
> live buys only happen after you approve each day's picks.

## How a trading day works (all times US/Eastern, weekdays)

| Time | What happens |
|------|--------------|
| 8:00 | Scan ~200 liquid stocks: momentum, gap, volume, RSI, trend, MACD, news sentiment. Top picks (default 4) are sized and saved as **pending**, and emailed to you. |
| you  | Open the dashboard, review each pick's score breakdown, tap **Approve** or **Reject**. Anytime before 9:35. |
| 9:35 | Approved picks are bought with limit orders (small slippage cap). |
| 9:40+ | As buys fill, a **stop-loss** and a **limit sell at target** are placed for each position. Every 5 minutes the app checks fills; when one exit fills, the sibling order is cancelled. |
| 15:50 | Positions held longer than `max_hold_days` (default 3) are closed at market. |
| 16:10 | End-of-day equity snapshot (drives the equity curve + daily-loss circuit breaker). |

## The strategy is yours to edit

**Strategy** page → the whole strategy is one editable JSON document, versioned
on every save; changes apply from the next scan. Defaults (v1): $10–200 price,
>$20M avg daily dollar volume, RSI 55–75, +1–6% constructive gap, price >
EMA20 > SMA50, positive 5-day return, earnings within 5 days excluded, max 1
pick per sector; +3% profit target, 1.5–2.5% ATR-adjusted stop, 3-day time
stop; ~$1,000 per position, max 4 positions, ≤$50 risk per trade.

Risk guards: daily-loss circuit breaker (no new buys when the account is down
3% on the day), PDT guard (blocks a 4th same-day round trip in 5 business
days — relevant under $25k equity), buys only with your approval.

## Layout

```
app/
  broker/      BrokerAdapter interface; Robinhood MCP client (OAuth, runtime
               tool discovery); dry-run simulator
  screener/    indicators, yfinance data, curated universe, news sentiment, scan
  strategy/    editable strategy params + validation; sizing & risk guards
  engine/      APScheduler jobs; order lifecycle state machine; email
  web/         Jinja2 templates (dashboard, strategy, history, settings)
  main.py      FastAPI app (password login, approvals, OAuth callback)
tests/         pytest suite — indicators, scoring, sizing, guards, full
               dry-run order lifecycle
deploy/        step-by-step Hostinger VPS guide
```

## Quick start (local, simulated)

```bash
cd trader
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
DATA_DIR=./data APP_PASSWORD=test SECRET_KEY=dev BASE_URL=http://localhost:8000 \
  .venv/bin/uvicorn app.main:app
# open http://localhost:8000 — password "test"
```

Run the tests: `.venv/bin/pip install pytest && .venv/bin/python -m pytest`

## Deploy

See [deploy/DEPLOY.md](deploy/DEPLOY.md) — Hostinger VPS + Docker Compose +
Caddy (automatic HTTPS), then a one-time Robinhood OAuth approval from the
Settings page.

## Robinhood notes

- Prerequisite: enable **Agentic Trading (beta)** in the Robinhood app and fund
  the dedicated agentic account. The beta is equities-only.
- The MCP client discovers the server's tool names/schemas at runtime and adapts,
  since the beta's API surface may evolve. If the connection is unavailable, the
  app degrades to *suggest-only*: you still get scored picks each morning and
  can place the orders manually in Robinhood.
