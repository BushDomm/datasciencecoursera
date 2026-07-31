"""Order lifecycle: scan -> pending picks -> (approval) -> buys -> protective exits -> close.

Every step is idempotent so scheduler retries and restarts are safe. All broker
errors downgrade to logged events — the app never crashes on a broker hiccup.
"""
import json
import logging
from datetime import datetime

from .. import db
from ..broker import dry_run_active, get_broker
from ..config import ET
from ..strategy import risk
from ..strategy.model import active_params

log = logging.getLogger(__name__)


def _today() -> str:
    return datetime.now(ET).date().isoformat()


def _record_order(result, position_id=None) -> None:
    now = db.utcnow()
    with db.tx() as c:
        c.execute(
            "INSERT INTO orders(broker_order_id, position_id, symbol, side, order_type, qty,"
            " limit_price, stop_price, status, filled_price, dry_run, created_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (result.order_id, position_id, result.symbol, result.side, result.order_type,
             result.qty, result.raw.get("limit_price"), result.raw.get("stop_price"),
             result.status, result.filled_price, int(dry_run_active()), now, now))


# ---- 1. Morning scan --------------------------------------------------------

def morning_scan() -> list[dict]:
    """Run the screener, size the picks, persist them as pending approvals."""
    from ..screener.scan import run_scan

    params = active_params()
    broker = get_broker()
    try:
        account = broker.get_account()
        cash = account.buying_power
        equity = account.equity
        risk.snapshot_equity(equity, account.cash)
    except Exception as exc:
        log.warning("account unavailable, sizing against defaults: %s", exc)
        cash = params["position_dollars"] * params["top_n"]
        equity = cash

    if risk.daily_loss_halted(params, equity):
        db.log_event("Daily loss circuit breaker active — no picks generated today.", "warn")
        return []

    slots = max(0, params["max_open_positions"] - risk.open_position_count())
    if slots == 0:
        db.log_event("All position slots in use — scan skipped.")
        return []

    candidates = run_scan(params)[:slots]
    picks = []
    for cand in candidates:
        shares = risk.size_position(cand["entry_price"], cand["stop_price"], params, cash)
        if shares == 0:
            continue
        cash -= shares * cand["entry_price"]
        with db.tx() as c:
            c.execute(
                "INSERT INTO picks(scan_date, symbol, score, breakdown_json, entry_price,"
                " stop_price, target_price, shares, status, created_at) VALUES(?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(scan_date, symbol) DO NOTHING",
                (_today(), cand["symbol"], cand["score"], json.dumps(cand["breakdown"]),
                 cand["entry_price"], cand["stop_price"], cand["target_price"], shares,
                 "pending", db.utcnow()))
        picks.append({**cand, "shares": shares})
    db.log_event(f"Morning scan: {len(picks)} pick(s) pending approval.")
    return picks


# ---- 2. Approval ------------------------------------------------------------

def set_pick_status(pick_id: int, status: str) -> None:
    with db.tx() as c:
        c.execute("UPDATE picks SET status=? WHERE id=? AND status IN ('pending','approved','rejected')",
                  (status, pick_id))


def todays_picks() -> list[dict]:
    rows = db.get_conn().execute(
        "SELECT * FROM picks WHERE scan_date=? ORDER BY score DESC", (_today(),)).fetchall()
    return [dict(r) for r in rows]


# ---- 3. Place approved buys -------------------------------------------------

def place_approved_buys() -> int:
    params = active_params()
    broker = get_broker()
    rows = db.get_conn().execute(
        "SELECT * FROM picks WHERE scan_date=? AND status='approved'", (_today(),)).fetchall()
    placed = 0
    for pick in rows:
        if risk.open_position_count() >= params["max_open_positions"]:
            break
        # Small buffer over the scanned entry so a normal open doesn't miss the fill,
        # while still capping slippage.
        limit_price = round(pick["entry_price"] * 1.005, 2)
        try:
            result = broker.place_limit_buy(pick["symbol"], pick["shares"], limit_price)
        except Exception as exc:
            db.log_event(f"Buy failed for {pick['symbol']}: {exc}", "error")
            continue
        _record_order(result)
        with db.tx() as c:
            c.execute("UPDATE picks SET status='ordered' WHERE id=?", (pick["id"],))
        placed += 1
    if placed:
        db.log_event(f"Placed {placed} buy order(s).")
    return placed


# ---- 4. Fills -> protective stop + limit ------------------------------------

def poll_buy_fills() -> int:
    """Turn filled buy orders into protected positions. Orders are 'done' once they
    are linked to a position, so instant fills and later fills take the same path."""
    broker = get_broker()
    rows = db.get_conn().execute(
        "SELECT * FROM orders WHERE side='buy' AND position_id IS NULL"
        " AND status NOT IN ('cancelled','rejected','expired')").fetchall()
    protected = 0
    for order in rows:
        if order["status"] == "filled":
            fill_price = order["filled_price"] or order["limit_price"]
        else:
            try:
                status = broker.get_order_status(order["broker_order_id"])
            except Exception as exc:
                log.warning("order status failed for %s: %s", order["broker_order_id"], exc)
                continue
            if status.status not in ("filled", "cancelled", "rejected"):
                continue
            with db.tx() as c:
                c.execute("UPDATE orders SET status=?, filled_price=?, updated_at=? WHERE id=?",
                          (status.status, status.filled_price, db.utcnow(), order["id"]))
            if status.status != "filled":
                with db.tx() as c:  # free the pick so it shows as expired, not stuck
                    c.execute("UPDATE picks SET status='expired' WHERE scan_date=? AND symbol=?"
                              " AND status='ordered'", (_today(), order["symbol"]))
                continue
            fill_price = status.filled_price or order["limit_price"]
        pick = db.get_conn().execute(
            "SELECT * FROM picks WHERE symbol=? AND status='ordered' ORDER BY id DESC LIMIT 1",
            (order["symbol"],)).fetchone()
        stop_price = pick["stop_price"] if pick else round(fill_price * 0.98, 2)
        target_price = pick["target_price"] if pick else round(fill_price * 1.03, 2)
        with db.tx() as c:
            cur = c.execute(
                "INSERT INTO positions(pick_id, symbol, shares, entry_price, entry_date,"
                " stop_price, target_price, status, dry_run) VALUES(?,?,?,?,?,?,?,'open',?)",
                (pick["id"] if pick else None, order["symbol"], order["qty"], fill_price,
                 _today(), stop_price, target_price, int(dry_run_active())))
            position_id = cur.lastrowid
            c.execute("UPDATE orders SET position_id=?, updated_at=? WHERE id=?",
                      (position_id, db.utcnow(), order["id"]))
            if pick:
                c.execute("UPDATE picks SET status='filled' WHERE id=?", (pick["id"],))
        _protect_position(position_id)
        protected += 1
    return protected


def _protect_position(position_id: int) -> None:
    """Place the stop-loss and limit-sell pair for a filled position (OCO emulated)."""
    broker = get_broker()
    pos = db.get_conn().execute("SELECT * FROM positions WHERE id=?", (position_id,)).fetchone()
    if not pos or pos["status"] != "open":
        return
    stop_id, target_id = pos["stop_order_id"], pos["target_order_id"]
    try:
        if not stop_id:
            r = broker.place_stop_sell(pos["symbol"], pos["shares"], pos["stop_price"])
            _record_order(r, position_id)
            stop_id = r.order_id
        if not target_id:
            r = broker.place_limit_sell(pos["symbol"], pos["shares"], pos["target_price"])
            _record_order(r, position_id)
            target_id = r.order_id
    except Exception as exc:
        db.log_event(f"Protective orders incomplete for {pos['symbol']}: {exc}", "error")
    with db.tx() as c:
        c.execute("UPDATE positions SET stop_order_id=?, target_order_id=? WHERE id=?",
                  (stop_id, target_id, position_id))
    db.log_event(f"{pos['symbol']}: stop @{pos['stop_price']} and target @{pos['target_price']} placed.")


# ---- 5. Exit management (OCO emulation) -------------------------------------

def manage_exits() -> int:
    broker = get_broker()
    rows = db.get_conn().execute("SELECT * FROM positions WHERE status='open'").fetchall()
    closed = 0
    for pos in rows:
        if not pos["stop_order_id"] and not pos["target_order_id"]:
            _protect_position(pos["id"])  # retry protection if it failed earlier
            continue
        for order_id, reason, sibling in (
                (pos["stop_order_id"], "stop-loss", pos["target_order_id"]),
                (pos["target_order_id"], "target", pos["stop_order_id"])):
            if not order_id:
                continue
            try:
                status = broker.get_order_status(order_id)
            except Exception as exc:
                log.warning("exit status failed for %s: %s", order_id, exc)
                continue
            if status.status == "filled":
                exit_price = status.filled_price or (
                    pos["stop_price"] if reason == "stop-loss" else pos["target_price"])
                if sibling:
                    try:
                        broker.cancel_order(sibling)
                    except Exception:
                        pass
                _close_position(pos, exit_price, reason)
                closed += 1
                break
    return closed


def _close_position(pos, exit_price: float, reason: str) -> None:
    with db.tx() as c:
        c.execute("UPDATE positions SET status='closed', exit_price=?, exit_date=?,"
                  " exit_reason=? WHERE id=?", (exit_price, _today(), reason, pos["id"]))
        c.execute("UPDATE orders SET status='filled', updated_at=? WHERE broker_order_id IN (?, ?)"
                  " AND status='submitted'",
                  (db.utcnow(), pos["stop_order_id"] or "", pos["target_order_id"] or ""))
    if pos["entry_date"] == _today():
        risk.record_day_trade(pos["symbol"])
    pnl = (exit_price - pos["entry_price"]) * pos["shares"]
    db.log_event(f"{pos['symbol']} closed via {reason} @ {exit_price:.2f} (P&L ${pnl:+.2f}).")


# ---- 6. Time stop -----------------------------------------------------------

def time_stop() -> int:
    params = active_params()
    broker = get_broker()
    rows = db.get_conn().execute("SELECT * FROM positions WHERE status='open'").fetchall()
    closed = 0
    for pos in rows:
        held = _business_days_between(pos["entry_date"], _today())
        if held < params["max_hold_days"]:
            continue
        for oid in (pos["stop_order_id"], pos["target_order_id"]):
            if oid:
                try:
                    broker.cancel_order(oid)
                except Exception:
                    pass
        try:
            result = broker.place_market_sell(pos["symbol"], pos["shares"])
            _record_order(result, pos["id"])
            exit_price = result.filled_price or broker.get_quote(pos["symbol"]).price
            _close_position(pos, exit_price, f"time-stop ({held}d)")
            closed += 1
        except Exception as exc:
            db.log_event(f"Time-stop sell failed for {pos['symbol']}: {exc}", "error")
    return closed


def manual_close(position_id: int) -> bool:
    broker = get_broker()
    pos = db.get_conn().execute(
        "SELECT * FROM positions WHERE id=? AND status='open'", (position_id,)).fetchone()
    if not pos:
        return False
    for oid in (pos["stop_order_id"], pos["target_order_id"]):
        if oid:
            try:
                broker.cancel_order(oid)
            except Exception:
                pass
    result = broker.place_market_sell(pos["symbol"], pos["shares"])
    _record_order(result, pos["id"])
    exit_price = result.filled_price or broker.get_quote(pos["symbol"]).price
    _close_position(pos, exit_price, "manual")
    return True


def _business_days_between(start_iso: str, end_iso: str) -> int:
    import numpy as np
    try:
        return int(np.busday_count(start_iso, end_iso))
    except ValueError:
        return 0
