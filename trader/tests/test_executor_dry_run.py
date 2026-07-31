"""End-to-end order lifecycle against the simulated broker: approve -> buy ->
protective stop/target -> exit, with prices we control."""
import pytest

from app.broker.base import Quote
from app.broker.dry_run import DryRunBroker


@pytest.fixture
def env(fresh_db, monkeypatch):
    from app import db
    from app.engine import executor

    prices = {"TEST": 100.0}
    broker = DryRunBroker(quote_fn=lambda s: Quote(symbol=s, price=prices[s], prev_close=None))
    broker.reset()
    monkeypatch.setattr(executor, "get_broker", lambda: broker)
    return db, executor, broker, prices


def seed_pick(db, executor):
    with db.tx() as c:
        c.execute(
            "INSERT INTO picks(scan_date, symbol, score, entry_price, stop_price, target_price,"
            " shares, status, created_at) VALUES(?, 'TEST', 0.9, 100.0, 98.0, 103.0, 9,"
            " 'pending', ?)", (executor._today(), db.utcnow()))
    return db.get_conn().execute("SELECT id FROM picks WHERE symbol='TEST'").fetchone()["id"]


def open_position(db, executor):
    """Drive a pick through approval, buy fill, and protection. Returns position row."""
    pick_id = seed_pick(db, executor)
    executor.set_pick_status(pick_id, "approved")
    assert executor.place_approved_buys() == 1
    assert executor.poll_buy_fills() == 1
    pos = db.get_conn().execute("SELECT * FROM positions WHERE symbol='TEST'").fetchone()
    assert pos is not None and pos["status"] == "open"
    assert pos["stop_order_id"] and pos["target_order_id"]
    return pos


def test_buy_fill_and_protection(env):
    db, executor, broker, prices = env
    pos = open_position(db, executor)
    assert pos["shares"] == 9
    assert broker.get_positions()[0].symbol == "TEST"
    # Cash reduced by ~9 * $100
    assert broker.get_account().cash == pytest.approx(4000 - 9 * 100.0, abs=5)


def test_target_exit_cancels_stop(env):
    db, executor, broker, prices = env
    pos = open_position(db, executor)
    prices["TEST"] = 103.5  # above the $103 target -> limit sell fills
    assert executor.manage_exits() == 1
    closed = db.get_conn().execute("SELECT * FROM positions WHERE id=?", (pos["id"],)).fetchone()
    assert closed["status"] == "closed"
    assert closed["exit_reason"] == "target"
    assert closed["exit_price"] == pytest.approx(103.0)
    # Sibling stop order cancelled, position gone from the broker
    assert broker.get_order_status(pos["stop_order_id"]).status == "cancelled"
    assert broker.get_positions() == []
    # Profitable round trip: cash > starting cash
    assert broker.get_account().cash > 4000


def test_stop_exit_cancels_target_and_counts_day_trade(env):
    db, executor, broker, prices = env
    pos = open_position(db, executor)
    prices["TEST"] = 97.0  # below the $98 stop -> stop sell triggers
    assert executor.manage_exits() == 1
    closed = db.get_conn().execute("SELECT * FROM positions WHERE id=?", (pos["id"],)).fetchone()
    assert closed["status"] == "closed"
    assert closed["exit_reason"] == "stop-loss"
    assert broker.get_order_status(pos["target_order_id"]).status == "cancelled"
    # Same-day round trip recorded for the PDT guard
    n = db.get_conn().execute("SELECT COUNT(*) AS n FROM day_trades").fetchone()["n"]
    assert n == 1


def test_time_stop_closes_old_position(env):
    db, executor, broker, prices = env
    pos = open_position(db, executor)
    with db.tx() as c:  # age the position past max_hold_days
        c.execute("UPDATE positions SET entry_date='2026-07-20' WHERE id=?", (pos["id"],))
    assert executor.time_stop() == 1
    closed = db.get_conn().execute("SELECT * FROM positions WHERE id=?", (pos["id"],)).fetchone()
    assert closed["status"] == "closed"
    assert closed["exit_reason"].startswith("time-stop")
    assert broker.get_positions() == []


def test_manual_close(env):
    db, executor, broker, prices = env
    pos = open_position(db, executor)
    prices["TEST"] = 101.0
    assert executor.manual_close(pos["id"])
    closed = db.get_conn().execute("SELECT * FROM positions WHERE id=?", (pos["id"],)).fetchone()
    assert closed["status"] == "closed" and closed["exit_reason"] == "manual"
    assert closed["exit_price"] == pytest.approx(101.0)
