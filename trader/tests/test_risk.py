from datetime import datetime, timedelta

from app.strategy.defaults import DEFAULT_PARAMS, validate_params
from app.strategy import risk


def test_size_position_respects_all_caps():
    params = {**DEFAULT_PARAMS, "position_dollars": 1000.0, "max_risk_per_trade": 50.0}
    # $1000 cap binds: 10 shares of $100
    assert risk.size_position(100.0, 98.0, params, 4000.0) == 10
    # risk cap binds: $10/share risk -> 5 shares
    assert risk.size_position(100.0, 90.0, params, 4000.0) == 5
    # cash cap binds
    assert risk.size_position(100.0, 98.0, params, 250.0) == 2
    # nonsense stop -> no trade
    assert risk.size_position(100.0, 100.0, params, 4000.0) == 0
    assert risk.size_position(100.0, 105.0, params, 4000.0) == 0


def test_pdt_guard(fresh_db):
    params = dict(DEFAULT_PARAMS)
    assert not risk.pdt_blocked(params)
    risk.record_day_trade("AAPL")
    risk.record_day_trade("MSFT")
    assert not risk.pdt_blocked(params)
    risk.record_day_trade("NVDA")
    assert risk.pdt_blocked(params)
    assert not risk.pdt_blocked({**params, "pdt_guard": False})


def test_daily_loss_halt(fresh_db):
    from app import db
    params = dict(DEFAULT_PARAMS)  # halt at -3%
    yesterday = (datetime.now().date() - timedelta(days=1)).isoformat()
    with db.tx() as c:
        c.execute("INSERT INTO equity_snapshots(snap_date, equity, cash) VALUES(?, 4000, 4000)",
                  (yesterday,))
    assert not risk.daily_loss_halted(params, 3950.0)   # -1.25%
    assert risk.daily_loss_halted(params, 3800.0)       # -5%


def test_default_params_are_valid():
    assert validate_params(DEFAULT_PARAMS) == []


def test_validation_catches_bad_values():
    bad = {**DEFAULT_PARAMS, "rsi_min": 80.0, "rsi_max": 60.0}
    assert any("RSI" in e for e in validate_params(bad))
    bad = {**DEFAULT_PARAMS, "target_pct": -1}
    assert any("target_pct" in e for e in validate_params(bad))
