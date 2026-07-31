import numpy as np
import pandas as pd

from app.screener.scan import score_symbol
from app.strategy.defaults import DEFAULT_PARAMS


def make_frame(start=80.0, end=100.0, days=120, volume=1_000_000, last_volume=None,
               last_jump_pct=0.0):
    closes = np.linspace(start, end, days)
    if last_jump_pct:
        closes[-1] = closes[-2] * (1 + last_jump_pct / 100)
    vols = np.full(days, float(volume))
    if last_volume:
        vols[-1] = last_volume
    return pd.DataFrame({
        "Open": closes * 0.995, "High": closes * 1.01, "Low": closes * 0.99,
        "Close": closes, "Volume": vols,
    })


def relaxed_params(**overrides):
    p = {**DEFAULT_PARAMS, "rsi_max": 100.0}  # steady synthetic uptrends have RSI ~100
    p.update(overrides)
    return p


def test_uptrend_scores_with_sane_levels():
    df = make_frame(last_volume=2_500_000)
    params = relaxed_params()
    result = score_symbol(df, params)
    assert result is not None
    entry, stop, target = result["entry_price"], result["stop_price"], result["target_price"]
    assert stop < entry < target
    assert abs(target - entry * 1.03) < 0.02  # +3% default target
    stop_pct = (entry - stop) / entry * 100
    assert params["stop_pct_min"] - 0.01 <= stop_pct <= params["stop_pct_max"] + 0.01
    assert result["score"] > 0
    assert result["breakdown"]["rel_volume"] > 2.0


def test_rsi_filter_rejects_overbought_by_default():
    # Same steady uptrend, default rsi_max=75 -> filtered out (RSI ~100).
    assert score_symbol(make_frame(), DEFAULT_PARAMS) is None


def test_downtrend_rejected():
    df = make_frame(start=100.0, end=80.0)
    assert score_symbol(df, relaxed_params(rsi_min=0.0)) is None


def test_penny_stock_rejected():
    df = make_frame(start=4.0, end=5.0)
    assert score_symbol(df, relaxed_params()) is None


def test_excessive_gap_rejected():
    df = make_frame(last_jump_pct=8.0)  # +8% > gap_max 6%
    assert score_symbol(df, relaxed_params()) is None


def test_low_liquidity_rejected():
    df = make_frame(volume=1_000)  # ~$100k/day << $20M minimum
    assert score_symbol(df, relaxed_params()) is None
