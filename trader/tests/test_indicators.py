import numpy as np
import pandas as pd

from app.screener import indicators as ta


def test_sma_and_ema_track_price():
    s = pd.Series(np.arange(1, 61, dtype=float))
    assert ta.sma(s, 20).iloc[-1] == np.mean(np.arange(41, 61))
    # EMA of a rising series lags the last price but exceeds the SMA
    assert ta.sma(s, 20).iloc[-1] < ta.ema(s, 20).iloc[-1] < s.iloc[-1]


def test_rsi_bounds_and_direction():
    up = pd.Series(np.linspace(10, 50, 60))
    down = pd.Series(np.linspace(50, 10, 60))
    flat_noise = pd.Series(20 + np.sin(np.arange(60)))
    assert ta.rsi(up).iloc[-1] > 95
    assert ta.rsi(down).iloc[-1] < 5
    assert 25 < ta.rsi(flat_noise).iloc[-1] < 75
    assert ta.rsi(up).between(0, 100).all()


def test_macd_histogram_positive_in_uptrend():
    up = pd.Series(np.linspace(10, 100, 120))
    _, _, hist = ta.macd(up)
    assert hist.iloc[-1] > 0


def test_atr_positive_and_scales_with_range():
    n = 60
    close = pd.Series(np.full(n, 100.0))
    tight = ta.atr(close + 0.5, close - 0.5, close).iloc[-1]
    wide = ta.atr(close + 3.0, close - 3.0, close).iloc[-1]
    assert 0 < tight < wide


def test_relative_volume():
    vol = pd.Series([1_000_000.0] * 30 + [3_000_000.0])
    assert abs(ta.relative_volume(vol) - 3.0) < 0.01
    assert ta.relative_volume(pd.Series([1.0] * 5)) == 1.0  # not enough data -> neutral


def test_gap_and_returns():
    assert ta.gap_pct(102.0, 100.0) == 2.0
    assert ta.gap_pct(100.0, 0.0) == 0.0
    closes = pd.Series([100.0] * 55 + [100, 101, 102, 103, 104, 105.0])
    assert abs(ta.pct_return(closes, 5) - 5.0) < 0.01
