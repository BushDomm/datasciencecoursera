"""Risk controls: position sizing, PDT guard, daily-loss circuit breaker."""
from datetime import datetime, timedelta

from .. import db
from ..config import ET


def size_position(entry_price: float, stop_price: float, params: dict,
                  available_cash: float) -> int:
    """Whole shares such that dollars <= position_dollars, risk <= max_risk_per_trade,
    and cost fits available cash. Returns 0 if no sensible size exists."""
    if entry_price <= 0 or stop_price >= entry_price:
        return 0
    per_share_risk = entry_price - stop_price
    by_dollars = int(params["position_dollars"] // entry_price)
    by_risk = int(params["max_risk_per_trade"] // per_share_risk)
    by_cash = int(available_cash // entry_price)
    return max(0, min(by_dollars, by_risk, by_cash))


def open_position_count() -> int:
    row = db.get_conn().execute(
        "SELECT COUNT(*) AS n FROM positions WHERE status='open'").fetchone()
    return row["n"]


def record_day_trade(symbol: str) -> None:
    today = datetime.now(ET).date().isoformat()
    with db.tx() as c:
        c.execute("INSERT INTO day_trades(trade_date, symbol) VALUES(?, ?)", (today, symbol))


def day_trades_last_5_days() -> int:
    cutoff = (datetime.now(ET).date() - timedelta(days=7)).isoformat()  # 7 cal days covers 5 biz days
    row = db.get_conn().execute(
        "SELECT COUNT(*) AS n FROM day_trades WHERE trade_date >= ?", (cutoff,)).fetchone()
    return row["n"]


def pdt_blocked(params: dict) -> bool:
    """True when one more same-day round trip could trip the PDT rule (4 in 5 days)."""
    return bool(params.get("pdt_guard", True)) and day_trades_last_5_days() >= 3


def daily_loss_halted(params: dict, equity_now: float) -> bool:
    """True when today's drawdown from the last snapshot exceeds the halt threshold."""
    today = datetime.now(ET).date().isoformat()
    row = db.get_conn().execute(
        "SELECT equity FROM equity_snapshots WHERE snap_date < ? ORDER BY snap_date DESC LIMIT 1",
        (today,)).fetchone()
    if not row or row["equity"] <= 0:
        return False
    drawdown_pct = (row["equity"] - equity_now) / row["equity"] * 100
    return drawdown_pct >= params["daily_loss_halt_pct"]


def snapshot_equity(equity: float, cash: float) -> None:
    today = datetime.now(ET).date().isoformat()
    with db.tx() as c:
        c.execute(
            "INSERT INTO equity_snapshots(snap_date, equity, cash) VALUES(?, ?, ?) "
            "ON CONFLICT(snap_date) DO UPDATE SET equity=excluded.equity, cash=excluded.cash",
            (today, equity, cash))
